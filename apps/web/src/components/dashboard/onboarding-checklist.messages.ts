import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'Your first review, step by step',
    progress: (done: number, total: number) => `${done} of ${total} done`,
    hide: 'Hide',
    go: 'Do this',
    sample: 'Use a sample project',
    sampleHint: 'No drawing at hand? Start with a made-up office plan that has a few deliberate problems.',
    sampleFailed: 'The sample project could not be created',
    steps: {
      regulation: {
        title: 'Add a regulation',
        text: 'Upload the regulation your drawings are checked against. Without it, the checks that quote the regulation cannot run.',
      },
      project: { title: 'Create a project', text: 'A project holds the submissions of one building.' },
      drawing: {
        title: 'Upload the drawings',
        text: 'Create a submission and add the plans (DWG, DXF, IFC or PDF).',
      },
      analysis: { title: 'Run the analysis', text: 'Rules and the model check the drawings and list what they found.' },
      review: {
        title: 'Decide on a finding',
        text: 'Accept or reject a finding, or ask for information. A finding counts only once a reviewer has decided.',
      },
    } as Record<string, { title: string; text: string }>,
  },
  ro: {
    title: 'Prima verificare, pas cu pas',
    progress: (done: number, total: number) => `${done} din ${total} făcute`,
    hide: 'Ascunde',
    go: 'Fă acest pas',
    sample: 'Folosește un proiect exemplu',
    sampleHint: 'Nu ai o planșă la îndemână? Începe cu un plan de birouri inventat, cu câteva probleme lăsate intenționat.',
    sampleFailed: 'Proiectul exemplu nu a putut fi creat',
    steps: {
      regulation: {
        title: 'Adaugă un normativ',
        text: 'Încarcă normativul față de care sunt verificate planșele. Fără el, verificările care citează normativul nu pot rula.',
      },
      project: { title: 'Creează un proiect', text: 'Un proiect ține documentațiile unei clădiri.' },
      drawing: {
        title: 'Încarcă planșele',
        text: 'Creează o documentație și adaugă planurile (DWG, DXF, IFC sau PDF).',
      },
      analysis: { title: 'Rulează analiza', text: 'Regulile și modelul verifică planșele și listează ce au găsit.' },
      review: {
        title: 'Decide asupra unei constatări',
        text: 'Acceptă sau respinge o constatare, ori cere informații. O constatare contează abia după decizia unui verificator.',
      },
    } as Record<string, { title: string; text: string }>,
  },
})
