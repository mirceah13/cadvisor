import 'next-auth'
import { DefaultSession } from 'next-auth'

declare module 'next-auth' {
  interface Session {
    user: {
      id: string
      accessToken: string
      role: string
      organizationId: string
    } & DefaultSession['user']
  }

  interface User {
    id: string
    accessToken?: string
    role?: string
    organizationId?: string
  }
}

declare module 'next-auth/jwt' {
  interface JWT {
    id: string
    accessToken: string
    role: string
    organizationId: string
  }
}
