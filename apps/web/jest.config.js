const nextJest = require('next/jest')

// Next's own Jest setup: the same compiler and path aliases as the app.
const createJestConfig = nextJest({ dir: './' })

module.exports = createJestConfig({
  // Tests here cover logic, not rendering, so no browser is simulated.
  testEnvironment: 'node',
  testMatch: ['<rootDir>/src/**/*.test.ts', '<rootDir>/src/**/*.test.tsx'],
  moduleNameMapper: { '^@/(.*)$': '<rootDir>/src/$1' },
})
