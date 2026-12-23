import type { Metadata } from 'next'
import localFont from 'next/font/local'
import './globals.css'
import './brick3d.css'
import { Toaster } from '@/components/ui/toaster'
import { ThemeProvider } from '@/components/theme-provider'
import { AuthProvider } from '@/components/providers/auth-provider'
import { LoadingBar } from '@/components/loading-bar'
import { GlobalLoadingSpinner } from '@/components/global-loading-spinner'
import { IdleWarningDialog } from '@/components/idle-warning-dialog'

// The fonts are bundled in ./fonts, not fetched from Google at build time: a
// build must not fail because a font server answered differently. Both files
// are variable fonts (Latin subset), so one file covers every weight used.
const dmSans = localFont({
  src: './fonts/dm-sans-latin.woff2',
  weight: '400 700',
  display: 'swap',
  variable: '--font-sans',
})

// Display face for headings: chunky and slightly quirky, like moulded lettering
const bricolage = localFont({
  src: './fonts/bricolage-grotesque-latin.woff2',
  weight: '600 800',
  display: 'swap',
  variable: '--font-display',
})

export const metadata: Metadata = {
  title: 'CADVisor',
  description: 'Building submission validation and compliance checking platform',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className={`${dmSans.className} ${dmSans.variable} ${bricolage.variable} antialiased`}>
        <AuthProvider>
          <ThemeProvider
            attribute="class"
            defaultTheme="system"
            enableSystem
            disableTransitionOnChange
          >
            <LoadingBar />
            <GlobalLoadingSpinner />
            <IdleWarningDialog />
            {children}
            <Toaster />
          </ThemeProvider>
        </AuthProvider>
      </body>
    </html>
  )
}
