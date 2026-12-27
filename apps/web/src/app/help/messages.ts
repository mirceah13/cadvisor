import type { ReactNode } from 'react'
import { defineMessages } from '@/lib/i18n/core'

// The help page: how the product is used, start to finish, in the words the
// screens use. When a screen or a label changes, change it here too.

type Section = { title: string; body: ReactNode[] }

const en = {
  title: 'Help',
  intro:
    'CADVisor reads building drawings, compares what it finds with regulations, and lists findings for a person to review. This page walks through the work from the first upload to the report.',
  sections: [
    {
      title: 'Getting started',
      body: [
        [
          'Create a project for the building, then a submission inside it for the set of drawings you want checked (for example the permit-stage documentation).',
          'Upload the drawings to the submission. DXF and DWG plans are read in full; PDF, DOCX and images are kept with the submission as documents.',
          'Fill in the building details the drawings do not say: use, number of storeys, fire resistance, number of occupants. The checks rely on them.',
          'Start the analysis. It takes from under a minute to a few minutes; you can leave the page.',
          'New here? The dashboard offers a sample project with a plan already analysed, to look around without uploading anything.',
        ],
      ],
    },
    {
      title: 'Reading the findings',
      body: [
        'Each finding says what was checked, what the drawing shows, what the regulation asks, and quotes the clause. Findings with a location are pinned on the drawing.',
        [
          'Severity (critical, high, medium, low, information) says how much the issue matters if it is real.',
          'A finding from a rule is a measurement compared with a number in a regulation. A finding from the model is a reading of the drawing against the text; treat it as a lead to verify.',
          'When the same submission is analysed again, the page shows what changed from the run before, and why.',
        ],
        'A submission with no findings is not thereby compliant: the checks cover fire safety and accessibility rules that can be read from a plan, not everything a regulation asks.',
      ],
    },
    {
      title: 'Review',
      body: [
        [
          'Assign a reviewer to the submission. They are told by email and find it in their queue on the dashboard.',
          'The reviewer decides each finding: confirm, dismiss, or ask for information. Anyone on the team can comment on a finding.',
          'When every finding is decided, the reviewer completes the review: approved, or changes requested.',
          'After changes are requested, upload the revised drawing as a new version of the file and analyse again. The page shows which confirmed findings the revision resolved.',
        ],
      ],
    },
    {
      title: 'Reports',
      body: [
        'A report is a PDF of the submission: the building, the files read, each finding with its clause and the reviewer’s decision. Generate it from the submission or the Reports page; it opens in the app and can be downloaded.',
      ],
    },
    {
      title: 'Regulations and rules',
      body: [
        [
          'Regulations lists the texts findings quote: the shared pack that comes with the product and the ones your organization adds. A regulation you add is indexed for search before it can be quoted.',
          'Rules lists the checks that run as measurements, each with the clause it applies and the values it uses.',
        ],
      ],
    },
    {
      title: 'Team and roles',
      body: [
        'Invite people from Team. Each person has one role:',
        [
          'Viewer: reads everything and downloads reports.',
          'Contributor: also creates submissions, uploads files and starts analyses.',
          'Reviewer: also edits projects and decides findings.',
          'Admin: also deletes, and manages regulations, the team and the organization’s data.',
          'Owner: everything, including the subscription and deleting the organization.',
        ],
        'Activity, linked from Team, records who did what and when.',
      ],
    },
    {
      title: 'Plans and limits',
      body: [
        'Subscription shows the plan, how much of it is used this month (analyses, storage, team members) and the invoices. When a limit is reached the action is refused with a message naming the limit; nothing is lost. Owners can move to a larger or smaller plan at any time.',
      ],
    },
    {
      title: 'Your account and your data',
      body: [
        [
          'Profile: where you are signed in, which notification emails you receive, changing your password, deleting your account.',
          'Organization and data (from Team): how long deleted items are kept, downloading everything as one archive, handing over ownership, deleting the organization. A deleted organization can be restored by an owner for 30 days.',
          'The privacy notice says what is stored and what is sent to other companies.',
        ],
      ],
    },
    {
      title: 'When something goes wrong',
      body: [
        [
          'A file is refused on upload: its content does not match its type, it is larger than the plan allows, or it is of a kind the product does not read.',
          'A drawing shows as not read: open the file’s details for the reason. A DWG that cannot be converted can be tried again from there.',
          'An analysis fails or stops: start it again. If it stopped because the plan’s monthly limit was reached, the message says so.',
          '“Too many requests”: wait a minute. Uploads, analyses and exports are limited per person per minute.',
          'An error page shows a reference. Quote it when you write to support; it finds the exact failure.',
        ],
      ],
    },
  ] as Section[],
}

export const messages = defineMessages({
  en,
  ro: {
    title: 'Ajutor',
    intro:
      'CADVisor citește planșe de construcții, compară ce găsește cu normativele și listează constatări pe care le verifică o persoană. Pagina aceasta parcurge lucrul de la prima încărcare până la raport.',
    sections: [
      {
        title: 'Primii pași',
        body: [
          [
            'Creează un proiect pentru clădire, apoi, în el, o documentație pentru setul de planșe pe care vrei să îl verifici (de exemplu documentația pentru autorizare).',
            'Încarcă planșele în documentație. Planurile DXF și DWG sunt citite integral; fișierele PDF, DOCX și imaginile se păstrează în documentație ca documente.',
            'Completează datele clădirii pe care planșele nu le spun: destinația, numărul de niveluri, rezistența la foc, numărul de utilizatori. Verificările se bazează pe ele.',
            'Pornește analiza. Durează de la mai puțin de un minut la câteva minute; poți părăsi pagina.',
            'Ești la început? Panoul oferă un proiect exemplu cu un plan deja analizat, ca să te uiți în jur fără să încarci nimic.',
          ],
        ],
      },
      {
        title: 'Cum citești constatările',
        body: [
          'Fiecare constatare spune ce s-a verificat, ce arată planșa, ce cere normativul și citează articolul. Constatările care au o poziție sunt marcate pe planșă.',
          [
            'Severitatea (critică, ridicată, medie, scăzută, informativă) arată cât de mult contează problema, dacă este reală.',
            'O constatare dintr-o regulă este o măsurătoare comparată cu o valoare din normativ. O constatare a modelului este o lectură a planșei în raport cu textul; trateaz-o ca pe o pistă de verificat.',
            'Când aceeași documentație este analizată din nou, pagina arată ce s-a schimbat față de analiza anterioară și de ce.',
          ],
          'O documentație fără constatări nu este, prin aceasta, conformă: verificările acoperă reguli de securitate la incendiu și de accesibilitate care se pot citi dintr-un plan, nu tot ce cere un normativ.',
        ],
      },
      {
        title: 'Verificare',
        body: [
          [
            'Numește un verificator pentru documentație. Este anunțat prin e-mail și o găsește în lista lui de pe panou.',
            'Verificatorul decide fiecare constatare: confirmă, respinge sau cere informații. Oricine din echipă poate comenta la o constatare.',
            'Când toate constatările au o decizie, verificatorul încheie verificarea: aprobată sau cu modificări cerute.',
            'După ce s-au cerut modificări, încarcă planșa revizuită ca versiune nouă a fișierului și analizează din nou. Pagina arată ce constatări confirmate a rezolvat revizia.',
          ],
        ],
      },
      {
        title: 'Rapoarte',
        body: [
          'Raportul este un PDF al documentației: clădirea, fișierele citite, fiecare constatare cu articolul ei și decizia verificatorului. Generează-l din documentație sau din pagina Rapoarte; se deschide în aplicație și poate fi descărcat.',
        ],
      },
      {
        title: 'Normative și reguli',
        body: [
          [
            'Normative listează textele pe care le citează constatările: pachetul comun, livrat cu produsul, și cele adăugate de organizația ta. Un normativ adăugat este indexat pentru căutare înainte de a putea fi citat.',
            'Reguli listează verificările care rulează ca măsurători, fiecare cu articolul pe care îl aplică și valorile pe care le folosește.',
          ],
        ],
      },
      {
        title: 'Echipă și roluri',
        body: [
          'Invită oameni din Echipă. Fiecare persoană are un rol:',
          [
            'Cititor: vede tot și descarcă rapoarte.',
            'Proiectant: în plus, creează documentații, încarcă fișiere și pornește analize.',
            'Verificator: în plus, modifică proiecte și decide constatări.',
            'Administrator: în plus, șterge și administrează normativele, echipa și datele organizației.',
            'Proprietar: tot, inclusiv abonamentul și ștergerea organizației.',
          ],
          'Activitate, la care ajungi din Echipă, consemnează cine ce a făcut și când.',
        ],
      },
      {
        title: 'Planuri și limite',
        body: [
          'Abonament arată planul, cât s-a folosit din el luna aceasta (analize, spațiu de stocare, membri) și facturile. Când se atinge o limită, acțiunea este refuzată cu un mesaj care numește limita; nu se pierde nimic. Proprietarii pot trece oricând la un plan mai mare sau mai mic.',
        ],
      },
      {
        title: 'Contul tău și datele tale',
        body: [
          [
            'Profil: unde ești autentificat, ce e-mailuri de notificare primești, schimbarea parolei, ștergerea contului.',
            'Organizație și date (din Echipă): cât timp se păstrează elementele șterse, descărcarea tuturor datelor într-o singură arhivă, predarea calității de proprietar, ștergerea organizației. O organizație ștearsă poate fi restaurată de un proprietar timp de 30 de zile.',
            'Nota de confidențialitate arată ce se stochează și ce se trimite altor societăți.',
          ],
        ],
      },
      {
        title: 'Când ceva nu merge',
        body: [
          [
            'Un fișier este refuzat la încărcare: conținutul nu corespunde tipului său, este mai mare decât permite planul sau este de un tip pe care produsul nu îl citește.',
            'O planșă apare ca necitită: deschide detaliile fișierului pentru motiv. Un DWG care nu a putut fi convertit poate fi reîncercat de acolo.',
            'O analiză eșuează sau se oprește: pornește-o din nou. Dacă s-a oprit pentru că s-a atins limita lunară a planului, mesajul spune asta.',
            '„Prea multe cereri”: așteaptă un minut. Încărcările, analizele și exporturile sunt limitate pe persoană, pe minut.',
            'O pagină de eroare arată o referință. Citeaz-o când scrii echipei de suport; cu ea se găsește exact eroarea.',
          ],
        ],
      },
    ] as Section[],
  } satisfies typeof en,
})
