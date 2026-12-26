import { NextResponse } from 'next/server'
import { withAuth } from 'next-auth/middleware'

// Pages that need a sign-in. Everything else is public on purpose: the landing
// page, sign-in and sign-up, the privacy notice, the terms and the help page.
const GUARDED = [
  '/dashboard/:path*',
  '/projects/:path*',
  '/submissions/:path*',
  '/knowledge-base/:path*',
  '/reports/:path*',
  '/settings/:path*',
  '/billing/:path*',
  '/profile/:path*',
  '/rules/:path*',
  '/api/:path*',
]
const guardedRoots = GUARDED.map((pattern) => pattern.replace('/:path*', ''))

function needsSignIn(pathname: string): boolean {
  return guardedRoots.some((root) => pathname === root || pathname.startsWith(root + '/'))
}

// Headers every page carries. A full Content-Security-Policy needs a nonce on
// each script Next.js writes into the page; until then this one says only who
// may frame the app (nobody else), which is what stops clickjacking.
const HEADERS: Record<string, string> = {
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'SAMEORIGIN',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
  'Content-Security-Policy': "frame-ancestors 'self'",
}

export default withAuth(
  function proxy(request) {
    const response = NextResponse.next()
    for (const [name, value] of Object.entries(HEADERS)) response.headers.set(name, value)
    if (request.nextUrl.protocol === 'https:') {
      response.headers.set('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
    }
    return response
  },
  {
    callbacks: {
      // Runs for every page, so that every page gets the headers; only the guarded ones ask for a session
      authorized: ({ token, req }) => !needsSignIn(req.nextUrl.pathname) || !!token,
    },
  },
)

export const config = {
  // Every page and route, but not the build's own static files
  matcher: ['/((?!_next/static|_next/image|favicon.ico).*)'],
}
