import { describe, expect, it } from '@jest/globals'
import fs from 'fs'
import path from 'path'

// Pages anyone may open without signing in. A new one is added here on purpose.
// The privacy notice, the terms and the help page are read before signing up
const PUBLIC = ['auth', 'privacy', 'terms', 'help']

const source = fs.readFileSync(path.join(__dirname, '..', 'proxy.ts'), 'utf8')
const guarded = Array.from(source.matchAll(/'\/([\w-]+)\/:path\*'/g)).map((m) => m[1])
const appDir = path.join(__dirname, '..', 'app')
const sections = fs
  .readdirSync(appDir, { withFileTypes: true })
  .filter((entry) => entry.isDirectory() && !entry.name.startsWith('(') && !entry.name.startsWith('_'))
  .map((entry) => entry.name)
  .filter((name) => name !== 'fonts')

describe('pages that need a sign-in', () => {
  it('finds the sign-in guard', () => {
    expect(source).toContain("from 'next-auth/middleware'")
    expect(guarded).toContain('dashboard')
  })

  it.each(sections)('/%s is behind the sign-in, or public on purpose', (section) => {
    expect([...guarded, ...PUBLIC]).toContain(section)
  })

  it('does not guard a public page by mistake', () => {
    expect(guarded.filter((name) => PUBLIC.includes(name))).toEqual([])
  })
})
