import type { ReactNode } from 'react'
import { defineMessages } from '@/lib/i18n/core'

// The privacy notice and the terms of use. The privacy notice states what the
// product does with data today (docs/account-lifecycle.md lists where each
// statement comes from); keep the two in step. Both are drafts until a lawyer
// has read them and the operator's name and contact are filled in.

type Section = { title: string; body: ReactNode[] }

const en = {
  privacyTitle: 'Privacy notice',
  termsTitle: 'Terms of use',
  helpTitle: 'Help',
  signIn: 'Sign in',
  updated: 'Last updated: 26 December 2026',
  draft:
    'Draft. This text describes how CADVisor works today. It has not yet been reviewed by a lawyer, and the name and contact details of the company operating the service are still to be added.',
  privacyIntro:
    'CADVisor checks building drawings against regulations. This notice says what the service stores, what it sends to other companies in order to work, how long things are kept, and what you can do about your data.',
  privacy: [
    {
      title: 'What is stored',
      body: [
        [
          'Your account: name, email address and a password that is stored only as a one-way hash.',
          'Your organization: its name, members and their roles, its plan.',
          'What you upload: drawings (DXF, DWG, PDF) and documents, and the regulations your organization adds.',
          'What the service produces: what was read from each drawing, analysis runs, findings, review decisions and comments, reports.',
          'A record of activity: who did what and when, with the network address and browser it came from. Organization owners and admins can read it.',
          'Your sign-ins: one entry per browser or device, with when it was last active, so that you can end any of them from your profile.',
        ],
      ],
    },
    {
      title: 'What is sent to other companies',
      body: [
        'The service uses other companies for specific steps. Only what each step needs is sent.',
        [
          'OpenAI: the facts read from a drawing (rooms, doors, dimensions, texts) together with excerpts of the regulations, to assess them; and the text of a regulation when it is indexed for search. Drawing files themselves are not sent.',
          'Autodesk: a DWG file, only when someone asks for it to be read again through Autodesk’s conversion service.',
          'Jina AI: figures from regulations, when figure search is switched on for the installation.',
          'Stripe: the organization’s name, and the billing details you enter on Stripe’s own payment page. Card numbers never reach CADVisor.',
          'An email delivery service: your address and the content of the emails sent to you.',
        ],
        'Your name and email address are not sent to OpenAI, Autodesk or Jina AI.',
      ],
    },
    {
      title: 'How long things are kept',
      body: [
        [
          'A deleted submission or file is hidden at once; its stored copy is removed after the number of days the organization chose (90 unless changed).',
          'A deleted organization can be restored by an owner for 30 days, and is then removed with everything in it.',
          'A deleted account loses its name, email address and password at once. What the person did stays in the organization’s records without their name.',
          'Findings, decisions and the record of activity are kept for as long as the organization exists.',
        ],
      ],
    },
    {
      title: 'What you can do',
      body: [
        [
          'See and end your sign-ins, and choose which notification emails you receive, on your profile.',
          'Delete your account, on your profile.',
          'Owners and admins can download everything the organization holds as one archive, and owners can delete the organization, under Organization and data.',
          'For anything else about your data, including correcting it, write to the support contact of the service.',
        ],
      ],
    },
    {
      title: 'Cookies',
      body: [
        'The service uses a cookie to keep you signed in and remembers your language and light or dark theme in the browser. It uses no advertising or tracking cookies.',
      ],
    },
  ] as Section[],
  termsIntro:
    'These terms describe what the service is, what it is not, and what is expected of the people who use it.',
  terms: [
    {
      title: 'What the service does',
      body: [
        'CADVisor reads building drawings, compares what it finds with regulations, and reports findings for a person to review. It is a tool that helps a qualified reviewer; it does not replace one.',
        'A finding is a suggestion with its evidence. Whether a design complies is decided by the people responsible for it and by the authorities, not by the service. A design with no findings is not thereby compliant.',
      ],
    },
    {
      title: 'Your account',
      body: [
        [
          'Keep your password to yourself, and tell us if you believe someone else has used your account.',
          'An organization’s owners decide who its members are and what each may do.',
          'You may delete your account at any time; an organization’s owner may delete the organization.',
        ],
      ],
    },
    {
      title: 'What you upload',
      body: [
        'Your drawings, documents and regulations remain yours. You confirm that you have the right to upload them and to have them processed as the privacy notice describes, including by the other companies named there.',
        'Do not upload anything unlawful, or anything you are not allowed to share with a service of this kind.',
      ],
    },
    {
      title: 'Plans and payment',
      body: [
        'A trial is free for its period. Paid plans are billed monthly through Stripe until cancelled; cancelling stops the renewal and the plan stays until the end of the paid period. Each plan has limits, shown on the subscription page.',
      ],
    },
    {
      title: 'Availability and changes',
      body: [
        'We work to keep the service available and its results useful, but it is provided as it is, without a promise that it is free of errors or always available. These terms may change; a change that matters will be announced in the service before it applies.',
      ],
    },
  ] as Section[],
}

export const legal = defineMessages({
  en,
  ro: {
    privacyTitle: 'Notă de confidențialitate',
    termsTitle: 'Termeni de utilizare',
    helpTitle: 'Ajutor',
    signIn: 'Autentificare',
    updated: 'Ultima actualizare: 26 decembrie 2026',
    draft:
      'Proiect. Textul descrie cum funcționează CADVisor în prezent. Nu a fost încă revizuit de un jurist, iar numele și datele de contact ale societății care operează serviciul urmează să fie adăugate.',
    privacyIntro:
      'CADVisor verifică planșe de construcții în raport cu normativele. Această notă arată ce stochează serviciul, ce trimite altor societăți pentru a funcționa, cât timp păstrează datele și ce poți face în privința datelor tale.',
    privacy: [
      {
        title: 'Ce se stochează',
        body: [
          [
            'Contul tău: numele, adresa de e-mail și parola, păstrată doar sub formă de amprentă ireversibilă.',
            'Organizația ta: numele, membrii și rolurile lor, planul.',
            'Ce încarci: planșe (DXF, DWG, PDF) și documente, precum și normativele adăugate de organizația ta.',
            'Ce produce serviciul: ce a fost citit din fiecare planșă, analizele, constatările, deciziile de verificare și comentariile, rapoartele.',
            'Un jurnal de activitate: cine ce a făcut și când, cu adresa de rețea și browserul de pe care a venit acțiunea. Proprietarii și administratorii organizației îl pot citi.',
            'Autentificările tale: câte o intrare pentru fiecare browser sau dispozitiv, cu momentul ultimei activități, pentru a le putea încheia din profil.',
          ],
        ],
      },
      {
        title: 'Ce se trimite altor societăți',
        body: [
          'Serviciul folosește alte societăți pentru anumiți pași. Se trimite doar ce este necesar fiecărui pas.',
          [
            'OpenAI: datele citite dintr-o planșă (încăperi, uși, dimensiuni, texte) împreună cu fragmente din normative, pentru evaluare; și textul unui normativ, când este indexat pentru căutare. Fișierele planșelor nu se trimit.',
            'Autodesk: un fișier DWG, doar când cineva cere recitirea lui prin serviciul de conversie Autodesk.',
            'Jina AI: figuri din normative, când căutarea în figuri este activată pentru instalare.',
            'Stripe: numele organizației și datele de facturare pe care le introduci pe pagina de plată Stripe. Numerele de card nu ajung niciodată la CADVisor.',
            'Un serviciu de livrare a e-mailurilor: adresa ta și conținutul e-mailurilor care îți sunt trimise.',
          ],
          'Numele și adresa ta de e-mail nu se trimit către OpenAI, Autodesk sau Jina AI.',
        ],
      },
      {
        title: 'Cât timp se păstrează datele',
        body: [
          [
            'O documentație sau un fișier șters este ascuns imediat; copia stocată este eliminată după numărul de zile ales de organizație (90, dacă nu a fost schimbat).',
            'O organizație ștearsă poate fi restaurată de un proprietar timp de 30 de zile, apoi este eliminată cu tot ce conține.',
            'Un cont șters își pierde imediat numele, adresa de e-mail și parola. Ce a lucrat persoana rămâne în evidențele organizației, fără numele ei.',
            'Constatările, deciziile și jurnalul de activitate se păstrează cât timp există organizația.',
          ],
        ],
      },
      {
        title: 'Ce poți face',
        body: [
          [
            'Să vezi și să închei autentificările tale și să alegi ce e-mailuri de notificare primești, din profil.',
            'Să îți ștergi contul, din profil.',
            'Proprietarii și administratorii pot descărca tot ce deține organizația într-o singură arhivă, iar proprietarii pot șterge organizația, din „Organizație și date”.',
            'Pentru orice altceva legat de datele tale, inclusiv corectarea lor, scrie la adresa de suport a serviciului.',
          ],
        ],
      },
      {
        title: 'Cookie-uri',
        body: [
          'Serviciul folosește un cookie pentru a te menține autentificat și reține în browser limba și tema deschisă sau închisă. Nu folosește cookie-uri de publicitate sau de urmărire.',
        ],
      },
    ] as Section[],
    termsIntro:
      'Acești termeni descriu ce este serviciul, ce nu este și ce se așteaptă de la cei care îl folosesc.',
    terms: [
      {
        title: 'Ce face serviciul',
        body: [
          'CADVisor citește planșe de construcții, compară ce găsește cu normativele și semnalează constatări pe care le verifică o persoană. Este un instrument care ajută un verificator calificat; nu îl înlocuiește.',
          'O constatare este o sugestie însoțită de dovezi. Conformitatea unui proiect este stabilită de cei care răspund de el și de autorități, nu de serviciu. Un proiect fără constatări nu este, prin aceasta, conform.',
        ],
      },
      {
        title: 'Contul tău',
        body: [
          [
            'Păstrează parola doar pentru tine și anunță-ne dacă bănuiești că altcineva ți-a folosit contul.',
            'Proprietarii unei organizații decid cine sunt membrii ei și ce poate face fiecare.',
            'Îți poți șterge contul oricând; proprietarul unei organizații poate șterge organizația.',
          ],
        ],
      },
      {
        title: 'Ce încarci',
        body: [
          'Planșele, documentele și normativele tale rămân ale tale. Confirmi că ai dreptul să le încarci și să fie prelucrate așa cum descrie nota de confidențialitate, inclusiv de societățile numite acolo.',
          'Nu încărca nimic ilegal și nimic ce nu ai voie să transmiți unui serviciu de acest fel.',
        ],
      },
      {
        title: 'Planuri și plată',
        body: [
          'Perioada de probă este gratuită pe durata ei. Planurile plătite se facturează lunar prin Stripe până la anulare; anularea oprește reînnoirea, iar planul rămâne până la sfârșitul perioadei plătite. Fiecare plan are limite, afișate pe pagina de abonament.',
        ],
      },
      {
        title: 'Disponibilitate și modificări',
        body: [
          'Lucrăm pentru ca serviciul să fie disponibil și rezultatele lui utile, dar el este oferit ca atare, fără promisiunea că este lipsit de erori sau mereu disponibil. Acești termeni se pot schimba; o modificare importantă va fi anunțată în serviciu înainte de a se aplica.',
        ],
      },
    ] as Section[],
  } satisfies typeof en,
})
