import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'System Status',
    status: { healthy: 'Operational', degraded: 'Degraded', unavailable: 'Unavailable' },
    checked: (ago: string) => `Checked ${ago}`,
    // Names as the server sends them
    serviceNames: {
      'API Service': 'API Service',
      Database: 'Database',
      'Analysis model': 'Analysis model',
      'AI Analysis': 'AI Analysis',
      'File Storage': 'File Storage',
    } as Record<string, string>,
  },
  ro: {
    title: 'Starea sistemului',
    status: { healthy: 'Funcțional', degraded: 'Cu probleme', unavailable: 'Indisponibil' },
    checked: (ago: string) => `Verificat ${ago}`,
    serviceNames: {
      'API Service': 'Serviciul API',
      Database: 'Baza de date',
      'Analysis model': 'Modelul de analiză',
      'AI Analysis': 'Analiza automată',
      'File Storage': 'Stocarea fișierelor',
    } as Record<string, string>,
  },
})
