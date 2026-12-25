import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    description: 'Read and download the report of each completed analysis',
    title: (submission: string) => `Compliance report: ${submission}`,
    view: 'View',
    outcome: { approved: 'Approved', changes_requested: 'Changes needed', draft: 'Draft' },
    draftHint: 'The review of this analysis is not complete, so its report is marked as a draft',
    analyze: 'Analyze a Submission',
    emptyTitle: 'No reports yet',
    emptyHint: 'A report appears here for every submission whose analysis has completed',
    project: (name: string) => `Project: ${name}`,
    generated: (ago: string) => `Generated ${ago}`,
    preparing: 'Preparing…',
    downloadPdf: 'Download PDF',
  },
  ro: {
    description: 'Citește și descarcă raportul fiecărei analize încheiate',
    title: (submission: string) => `Raport de conformitate: ${submission}`,
    view: 'Vezi',
    outcome: { approved: 'Aprobat', changes_requested: 'Sunt necesare modificări', draft: 'Ciornă' },
    draftHint: 'Verificarea acestei analize nu este încheiată, așa că raportul ei este marcat drept ciornă',
    analyze: 'Analizează o documentație',
    emptyTitle: 'Niciun raport încă',
    emptyHint: 'Aici apare câte un raport pentru fiecare documentație a cărei analiză s-a încheiat',
    project: (name: string) => `Proiect: ${name}`,
    generated: (ago: string) => `Generat ${ago}`,
    preparing: 'Se pregătește…',
    downloadPdf: 'Descarcă PDF',
  },
})
