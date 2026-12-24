import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'Billing & Subscription',
    description: 'Manage your subscription and monitor usage',
    currentPlan: 'Current Plan',
    plans: { trial: 'Trial', pro: 'Pro', enterprise: 'Enterprise' } as Record<string, string>,
    trialEnds: (date: string) => `Trial ends on ${date}`,
    trialEnded: (date: string) => `Trial ended on ${date}`,
    trialOver:
      'Your trial has ended. You can still view everything, but creating projects, submissions and analyses needs a paid plan.',
    changeFailed: 'Could not change the plan. Please try again.',
    renews: (date: string) => `Renews on ${date}`,
    upgrading: 'Upgrading…',
    upgradeTo: (plan: string) => `Upgrade to ${plan}`,
    usage: 'Usage This Month',
    storage: 'Storage',
    history: 'Billing History',
    noHistory: 'No billing history available yet',
  },
  ro: {
    title: 'Abonament',
    description: 'Gestionează abonamentul și urmărește consumul',
    currentPlan: 'Planul actual',
    plans: { trial: 'Perioadă de probă', pro: 'Pro', enterprise: 'Enterprise' } as Record<string, string>,
    trialEnds: (date: string) => `Perioada de probă se încheie pe ${date}`,
    trialEnded: (date: string) => `Perioada de probă s-a încheiat pe ${date}`,
    trialOver:
      'Perioada de probă s-a încheiat. Poți vedea în continuare tot, dar pentru a crea proiecte, documentații și analize ai nevoie de un plan plătit.',
    changeFailed: 'Planul nu a putut fi schimbat. Încearcă din nou.',
    renews: (date: string) => `Se reînnoiește pe ${date}`,
    upgrading: 'Se schimbă planul…',
    upgradeTo: (plan: string) => `Treci la planul ${plan}`,
    usage: 'Consumul din această lună',
    storage: 'Spațiu de stocare',
    history: 'Istoricul plăților',
    noHistory: 'Încă nu există plăți',
  },
})
