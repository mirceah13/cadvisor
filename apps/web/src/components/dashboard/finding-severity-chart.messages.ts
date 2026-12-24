import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'Finding Distribution',
    none: 'No findings detected',
    critical: 'Critical',
    high: 'High',
    medium: 'Medium',
    low: 'Low',
    segmentTitle: (label: string, value: number) => `${label}: ${value} — click to filter`,
    total: 'Total findings',
  },
  ro: {
    title: 'Distribuția constatărilor',
    none: 'Nicio constatare',
    critical: 'Critic',
    high: 'Ridicat',
    medium: 'Mediu',
    low: 'Scăzut',
    segmentTitle: (label: string, value: number) => `${label}: ${value} — clic pentru filtrare`,
    total: 'Total constatări',
  },
})
