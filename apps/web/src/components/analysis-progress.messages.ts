import { defineMessages } from '@/lib/i18n/core'

// Names of the checks the server reports as the current step; an unknown one is shown as sent
const checksEn: Record<string, string> = {
  fire_safety: 'Fire Safety',
  accessibility: 'Accessibility',
  structural: 'Structural',
  general_compliance: 'General Compliance',
  commercial_code: 'Commercial Code',
  energy_efficiency: 'Energy Efficiency',
  hvac: 'HVAC',
  plumbing: 'Plumbing',
  electrical: 'Electrical',
  building_envelope: 'Building Envelope',
}

const checksRo: Record<string, string> = {
  fire_safety: 'Securitate la incendiu',
  accessibility: 'Accesibilitate',
  structural: 'Structură',
  general_compliance: 'Conformitate generală',
  commercial_code: 'Clădiri comerciale',
  energy_efficiency: 'Eficiență energetică',
  hvac: 'Încălzire, ventilare și climatizare',
  plumbing: 'Instalații sanitare',
  electrical: 'Instalații electrice',
  building_envelope: 'Anvelopa clădirii',
}

export const messages = defineMessages({
  en: {
    checks: checksEn,
    errors: { failed: 'Analysis failed', fetch: 'Failed to fetch progress' },
    loading: 'Loading progress...',
    initializing: 'Initializing...',
    title: 'Analysis in Progress',
    running: 'Running',
    complete: 'Complete',
    runningDescription: (done: number, total: number) =>
      `Running compliance checks - ${done} of ${total} completed`,
    completedDescription: 'Analysis completed successfully',
    statusDescription: (status: string) => `Analysis status: ${status}`,
    currentCheck: 'Current check:',
    status: 'Status:',
    progress: 'Progress',
    analyzing: 'Analyzing building compliance requirements...',
  },
  ro: {
    checks: checksRo,
    errors: { failed: 'Analiza a eșuat', fetch: 'Progresul nu a putut fi încărcat' },
    loading: 'Se încarcă progresul…',
    initializing: 'Se inițializează…',
    title: 'Analiză în curs',
    running: 'În curs',
    complete: 'Finalizată',
    runningDescription: (done: number, total: number) =>
      `Se rulează verificările de conformitate – ${done} din ${total} finalizate`,
    completedDescription: 'Analiza s-a încheiat cu succes',
    statusDescription: (status: string) => `Starea analizei: ${status}`,
    currentCheck: 'Verificarea curentă:',
    status: 'Stare:',
    progress: 'Progres',
    analyzing: 'Se analizează cerințele de conformitate ale clădirii…',
  },
})
