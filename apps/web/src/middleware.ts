export { default } from 'next-auth/middleware'

export const config = {
  matcher: [
    '/dashboard/:path*',
    '/projects/:path*',
    '/submissions/:path*',
    '/knowledge-base/:path*',
    '/reports/:path*',
    '/settings/:path*',
    '/billing/:path*',
    '/profile/:path*',
    '/rules/:path*',
    '/api/:path*'
  ]
}
