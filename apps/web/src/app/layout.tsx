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
import { LanguageProvider } from '@/lib/i18n'
import { getLang, getMessages } from '@/lib/i18n/server'
import { common } from '@/lib/i18n/common'

// The fonts are bundled in ./fonts, not fetched from Google at build time: a
// build must not fail because a font server answered differently. Each face
// comes as two variable-font files: Latin, and extended Latin, which holds the
// Romanian ă, ș and ț. globals.css chains each pair into --font-sans and
// --font-display, so a letter missing from the first file is taken from the
// second. No fallback metrics font is generated, because it would sit between
// the two and supply those letters itself.
const sans = localFont({
  src: './fonts/dm-sans-latin.woff2',
  weight: '400 700',
  display: 'swap',
  variable: '--font-sans-latin',
  adjustFontFallback: false,
})
const sansExt = localFont({
  src: './fonts/dm-sans-latin-ext.woff2',
  weight: '400 700',
  display: 'swap',
  variable: '--font-sans-ext',
  adjustFontFallback: false,
  preload: false,
})

// Display face for headings: chunky and slightly quirky, like moulded lettering
const display = localFont({
  src: './fonts/bricolage-grotesque-latin.woff2',
  weight: '600 800',
  display: 'swap',
  variable: '--font-display-latin',
  adjustFontFallback: false,
})
const displayExt = localFont({
  src: './fonts/bricolage-grotesque-latin-ext.woff2',
  weight: '600 800',
  display: 'swap',
  variable: '--font-display-ext',
  adjustFontFallback: false,
  preload: false,
})

export async function generateMetadata(): Promise<Metadata> {
  return { title: 'CADVisor', description: (await getMessages(common)).appTagline }
}

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  // The visitor's chosen language, or the one their browser asks for
  const lang = await getLang()
  return (
    <html lang={lang} suppressHydrationWarning>
      <body className={`${sans.variable} ${sansExt.variable} ${display.variable} ${displayExt.variable} font-sans antialiased`}>
        <AuthProvider>
        <LanguageProvider initial={lang}>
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
        </LanguageProvider>
        </AuthProvider>
      </body>
    </html>
  )
}
