import { defineMessages } from '@/lib/i18n/core'

const en = {
  loading: 'Loading profile...',
  title: 'Profile Settings',
  description: 'Your account, where you are signed in, and which emails you receive',
  failed: 'That did not work. Please try again.',
  personal: 'Personal Information',
  fullName: 'Full Name',
  email: 'Email Address',
  emailHint: 'To change your name or email address, contact support.',
  role: 'Role',
  security: 'Security',
  changePassword: 'Change Password',
  changePasswordHint: 'Changing the password signs you out on every other device.',
  sessions: 'Where you are signed in',
  sessionsHint: 'One line for each browser or device signed in to your account. Sign out any you do not recognise.',
  sessionTimes: (started: string, seen: string) => `Signed in ${started} · last active ${seen}`,
  thisDevice: 'This device',
  unknownDevice: 'Unknown device',
  endSession: 'Sign out',
  endOthers: 'Sign out everywhere else',
  sessionEnded: 'Signed out there',
  othersEnded: 'Signed out everywhere else',
  twoStepNote: 'Two-step verification is not available yet.',
  notifications: 'Email notifications',
  notificationsHint:
    'Choose which emails about work you receive. Emails about your account (password, sign-in, deletion) and about payments are always sent.',
  kinds: {
    reviewer_assigned: { title: 'You are asked to review', hint: 'When someone makes you the reviewer of a submission.' },
    analysis_finished: { title: 'An analysis has finished', hint: 'For analyses you started or submissions you review.' },
    finding_discussed: {
      title: 'Someone wrote on a finding',
      hint: 'Comments and requests for information on findings you are involved in.',
    },
    review_completed: { title: 'A review is complete', hint: 'When a reviewer approves a submission or asks for changes.' },
  },
  deleteAccount: 'Delete my account',
  deleteAccountHint:
    'Your name, email address and password are removed and you are signed out everywhere. What you did in your organizations stays in their records, without your name.',
  deleteTitle: 'Delete your account?',
  deleteBody:
    'This cannot be undone. If you are the only owner of an organization with other members, hand it over or delete it first. An organization only you belong to is deleted with you.',
  yourPassword: 'Your password',
  privacy: 'Privacy notice',
  terms: 'Terms of use',
}

export const messages = defineMessages({
  en,
  ro: {
    loading: 'Se încarcă profilul…',
    title: 'Setări de profil',
    description: 'Contul tău, unde ești autentificat și ce e-mailuri primești',
    failed: 'Nu a reușit. Încearcă din nou.',
    personal: 'Date personale',
    fullName: 'Nume și prenume',
    email: 'Adresă de e-mail',
    emailHint: 'Pentru a schimba numele sau adresa de e-mail, scrie echipei de suport.',
    role: 'Rol',
    security: 'Securitate',
    changePassword: 'Schimbă parola',
    changePasswordHint: 'Schimbarea parolei te deconectează de pe toate celelalte dispozitive.',
    sessions: 'Unde ești autentificat',
    sessionsHint:
      'Câte un rând pentru fiecare browser sau dispozitiv autentificat în contul tău. Deconectează-le pe cele pe care nu le recunoști.',
    sessionTimes: (started: string, seen: string) => `Autentificat ${started} · ultima activitate ${seen}`,
    thisDevice: 'Acest dispozitiv',
    unknownDevice: 'Dispozitiv necunoscut',
    endSession: 'Deconectează',
    endOthers: 'Deconectează de peste tot în rest',
    sessionEnded: 'Deconectat de acolo',
    othersEnded: 'Deconectat de peste tot în rest',
    twoStepNote: 'Autentificarea în doi pași nu este disponibilă încă.',
    notifications: 'Notificări prin e-mail',
    notificationsHint:
      'Alege ce e-mailuri despre lucru primești. E-mailurile despre cont (parolă, autentificare, ștergere) și despre plăți se trimit întotdeauna.',
    kinds: {
      reviewer_assigned: {
        title: 'Ți se cere o verificare',
        hint: 'Când cineva te numește verificator al unei documentații.',
      },
      analysis_finished: {
        title: 'O analiză s-a încheiat',
        hint: 'Pentru analizele pornite de tine sau documentațiile pe care le verifici.',
      },
      finding_discussed: {
        title: 'Cineva a scris la o constatare',
        hint: 'Comentarii și cereri de informații la constatările în care ești implicat.',
      },
      review_completed: {
        title: 'O verificare s-a încheiat',
        hint: 'Când un verificator aprobă o documentație sau cere modificări.',
      },
    },
    deleteAccount: 'Șterge contul meu',
    deleteAccountHint:
      'Numele, adresa de e-mail și parola ta sunt eliminate și ești deconectat de peste tot. Ce ai lucrat în organizațiile tale rămâne în evidențele lor, fără numele tău.',
    deleteTitle: 'Îți ștergi contul?',
    deleteBody:
      'Acțiunea nu poate fi anulată. Dacă ești singurul proprietar al unei organizații cu alți membri, pred-o sau șterge-o mai întâi. O organizație în care ești doar tu se șterge odată cu tine.',
    yourPassword: 'Parola ta',
    privacy: 'Notă de confidențialitate',
    terms: 'Termeni de utilizare',
  } satisfies typeof en,
})
