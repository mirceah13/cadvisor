import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    outdatedTitle: 'These results are out of date',
    outdatedAction: 'Run the analysis again to check the submission as it is now.',
    usedTitle: 'What this run used',
    startedBy: (name: string) => `Started by ${name}`,
  },
  ro: {
    outdatedTitle: 'Aceste rezultate nu mai sunt de actualitate',
    outdatedAction: 'Rulează din nou analiza pentru a verifica documentația așa cum este acum.',
    usedTitle: 'Ce a folosit această rulare',
    startedBy: (name: string) => `Pornită de ${name}`,
  },
})
