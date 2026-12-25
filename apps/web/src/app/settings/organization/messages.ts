import { defineMessages, pluralRo } from '@/lib/i18n/core'

const en = {
  title: 'Organization and data',
  description: (name: string) => `How long ${name} keeps things, and how to take its data out or close it`,
  adminsOnly: 'Only owners and admins of the organization can see these settings.',
  failed: 'That did not work. Please try again.',
  days: (n: number) => `${n} days`,
  retention: 'How long things are kept',
  retentionHint:
    'Deleting a submission or a file hides it at once. Its stored copy is removed for good after the number of days chosen here.',
  retentionLabel: 'Keep deleted items for',
  retentionSaved: 'Saved',
  keptDeleted: (n: number) => `Deleted submissions and files: ${n} days, then the stored copy is removed.`,
  keptOrganization: (n: number) => `A deleted organization: ${n} days, during which an owner can restore it.`,
  keptAudit: 'The audit trail and the findings of past analyses: for as long as the organization exists.',
  export: 'Export everything',
  exportHint:
    'One zip archive with the projects, submissions, findings, review decisions and the audit trail as files a spreadsheet or another program can read, together with the drawings and documents themselves.',
  exportButton: 'Download the export',
  exporting: 'Preparing the export…',
  exportFailed: 'The export could not be prepared',
  transfer: 'Hand over ownership',
  transferHint: 'Make another member the owner. You become an admin and lose billing and deletion rights.',
  transferNobody: 'There is nobody else in the organization yet. Invite someone first.',
  transferButton: 'Hand over ownership',
  transferTitle: 'Hand over ownership?',
  transferBody:
    'The person you choose becomes the owner, with billing and deletion rights. You become an admin and are signed out, to sign in again with the new role.',
  transferred: 'Ownership handed over',
  newOwner: 'New owner',
  choose: 'Choose a member',
  delete: 'Delete the organization',
  deleteHint: (n: number) =>
    `Everyone loses access at once. Projects, drawings and findings are kept for ${n} days, during which an owner can restore the organization by signing in, and are then removed for good.`,
  deleteButton: 'Delete the organization',
  deleteTitle: (name: string) => `Delete ${name}?`,
  deleteBody: (date: string) =>
    `Every member loses access now and is told by email. Until ${date} an owner can restore it by signing in; after that everything in it is removed for good. A paid plan stops renewing.`,
  typeName: (name: string) => `Type the organization's name (${name}) to confirm`,
  password: 'Your password',
}

export const messages = defineMessages({
  en,
  ro: {
    title: 'Organizație și date',
    description: (name: string) => `Cât timp păstrează ${name} datele și cum le poți scoate sau închide organizația`,
    adminsOnly: 'Doar proprietarii și administratorii organizației pot vedea aceste setări.',
    failed: 'Nu a reușit. Încearcă din nou.',
    days: (n: number) => pluralRo(n, 'zi', 'zile'),
    retention: 'Cât timp se păstrează datele',
    retentionHint:
      'Ștergerea unei documentații sau a unui fișier îl ascunde imediat. Copia stocată este eliminată definitiv după numărul de zile ales aici.',
    retentionLabel: 'Păstrează elementele șterse timp de',
    retentionSaved: 'Salvat',
    keptDeleted: (n: number) =>
      `Documentații și fișiere șterse: ${pluralRo(n, 'zi', 'zile')}, apoi copia stocată este eliminată.`,
    keptOrganization: (n: number) =>
      `O organizație ștearsă: ${pluralRo(n, 'zi', 'zile')}, timp în care un proprietar o poate restaura.`,
    keptAudit: 'Jurnalul de activitate și constatările analizelor trecute: cât timp există organizația.',
    export: 'Exportă tot',
    exportHint:
      'O singură arhivă zip cu proiectele, documentațiile, constatările, deciziile de verificare și jurnalul de activitate, ca fișiere care pot fi citite într-un program de calcul tabelar sau în alt program, împreună cu planșele și documentele.',
    exportButton: 'Descarcă exportul',
    exporting: 'Se pregătește exportul…',
    exportFailed: 'Exportul nu a putut fi pregătit',
    transfer: 'Predă calitatea de proprietar',
    transferHint:
      'Numește un alt membru proprietar. Tu devii administrator și pierzi drepturile de plată și de ștergere.',
    transferNobody: 'Nu mai este nimeni în organizație deocamdată. Invită mai întâi pe cineva.',
    transferButton: 'Predă calitatea de proprietar',
    transferTitle: 'Predai calitatea de proprietar?',
    transferBody:
      'Persoana aleasă devine proprietar, cu drepturi de plată și de ștergere. Tu devii administrator și ești deconectat, pentru a te autentifica din nou cu noul rol.',
    transferred: 'Calitatea de proprietar a fost predată',
    newOwner: 'Noul proprietar',
    choose: 'Alege un membru',
    delete: 'Șterge organizația',
    deleteHint: (n: number) =>
      `Toți membrii pierd accesul imediat. Proiectele, planșele și constatările se păstrează ${pluralRo(n, 'zi', 'zile')}, timp în care un proprietar poate restaura organizația autentificându-se, apoi sunt eliminate definitiv.`,
    deleteButton: 'Șterge organizația',
    deleteTitle: (name: string) => `Ștergi ${name}?`,
    deleteBody: (date: string) =>
      `Toți membrii pierd accesul acum și sunt anunțați prin e-mail. Până la ${date} un proprietar o poate restaura autentificându-se; după aceea, tot ce conține este eliminat definitiv. Un plan plătit nu se mai reînnoiește.`,
    typeName: (name: string) => `Scrie numele organizației (${name}) pentru confirmare`,
    password: 'Parola ta',
  } satisfies typeof en,
})
