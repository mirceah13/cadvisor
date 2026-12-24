import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    description: 'Generate and download compliance analysis reports',
    analyze: 'Analyze a Submission',
    emptyTitle: 'No reports yet',
    emptyHint: 'A report appears here for every submission whose analysis has completed',
    project: (name: string) => `Project: ${name}`,
    generated: (ago: string) => `Generated ${ago}`,
    preparing: 'Preparing…',
    downloadPdf: 'Download PDF',
    status: { completed: 'Completed', generating: 'Generating', failed: 'Failed' } as Record<string, string>,
    type: { compliance: 'Compliance' } as Record<string, string>,
  },
  ro: {
    description: 'Generează și descarcă rapoartele analizelor de conformitate',
    analyze: 'Analizează o documentație',
    emptyTitle: 'Niciun raport încă',
    emptyHint: 'Aici apare câte un raport pentru fiecare documentație a cărei analiză s-a încheiat',
    project: (name: string) => `Proiect: ${name}`,
    generated: (ago: string) => `Generat ${ago}`,
    preparing: 'Se pregătește…',
    downloadPdf: 'Descarcă PDF',
    status: { completed: 'Finalizat', generating: 'Se generează', failed: 'Eșuat' } as Record<string, string>,
    type: { compliance: 'Conformitate' } as Record<string, string>,
  },
})
