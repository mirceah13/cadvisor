import { defineMessages } from '@/lib/i18n/core'

/** The landing page. */
export const messages = defineMessages({
  en: {
    login: 'Login',
    signUp: 'Sign Up',
    badge: 'AI-Powered Building Compliance Platform',
    heroLead: 'Validate building submissions,',
    heroMark: 'piece by piece',
    heroBody:
      'CADVisor helps construction companies validate building submission packages against standards, legal norms, and internal guidelines using AI-powered analysis and human-in-the-loop review.',
    startTrial: 'Start Free Trial',
    seeHow: 'See how it works',
    trialTerms: '14-day free trial · No credit card required · Cancel anytime',
    chips: {
      uploaded: 'Package uploaded',
      checked: 'Checked against the codes',
      issued: 'Report issued',
    },
    formatsTitle: 'Reads the files your team already produces',
    howTitle: 'From upload to signed-off report',
    howBody: 'Five steps, each one seated on the last. A reviewer stays in the loop before anything is issued.',
    steps: {
      upload: { title: 'Upload the package', detail: 'IFC, DXF, PDF, DOCX' },
      extract: { title: 'Extract what matters', detail: 'Geometry, rooms, text' },
      check: { title: 'Check against the codes', detail: 'RAG + rules engine' },
      review: { title: 'Review the findings', detail: 'Human in the loop' },
      report: { title: 'Issue the report', detail: 'Citations and evidence' },
    },
    featuresTitle: 'Powerful Features',
    featuresBody: 'Everything you need to streamline building compliance validation',
    features: {
      tenants: { title: 'Multi-Tenant SaaS', body: 'Organizations, Projects, and Submissions with role-based access control' },
      analysis: { title: 'CAD & Document Analysis', body: 'Support for IFC, DXF, PDF, DOCX with intelligent extraction' },
      validation: { title: 'AI-Powered Validation', body: 'A rules engine plus a language model that must quote the regulation for every finding' },
      review: { title: 'Human-in-the-Loop', body: 'Review workflow with feedback learning for continuous improvement' },
      reports: { title: 'Compliance Reports', body: 'PDF reports with citations, evidence, and detailed findings' },
      security: { title: 'Enterprise Security', body: 'RBAC, audit logs, secure file handling, and data isolation' },
    },
    disclaimerTitle: 'Important Disclaimer',
    disclaimerBody:
      'CADVisor provides decision-support suggestions and does not replace certified engineering or legal review. This system is not a legal authority or certified compliance body. Always consult with qualified professionals for final approval.',
    closingTitle: 'Start your first review today',
    rights: 'All rights reserved.',
  },
  ro: {
    login: 'Intră în cont',
    signUp: 'Creează cont',
    badge: 'Verificarea conformității clădirilor, cu ajutorul AI',
    heroLead: 'Verifică documentațiile de construcții,',
    heroMark: 'piesă cu piesă',
    heroBody:
      'CADVisor ajută firmele de construcții să își verifice documentațiile față de normative, standarde și reguli interne: analiza o face AI-ul, iar ultimul cuvânt îl are specialistul.',
    startTrial: 'Începe perioada de probă',
    seeHow: 'Vezi cum funcționează',
    trialTerms: '14 zile gratuit · Fără card bancar · Renunți oricând',
    chips: {
      uploaded: 'Documentație încărcată',
      checked: 'Verificată față de normative',
      issued: 'Raport emis',
    },
    formatsTitle: 'Citește fișierele pe care echipa ta le produce deja',
    howTitle: 'De la încărcare la raportul semnat',
    howBody: 'Cinci pași, fiecare așezat peste cel dinainte. Nimic nu se emite până nu se uită un verificator peste rezultate.',
    steps: {
      upload: { title: 'Încarcă documentația', detail: 'IFC, DXF, PDF, DOCX' },
      extract: { title: 'Extrage ce contează', detail: 'Geometrie, încăperi, text' },
      check: { title: 'Verifică față de normative', detail: 'RAG + motor de reguli' },
      review: { title: 'Analizează constatările', detail: 'Decizia rămâne la specialist' },
      report: { title: 'Emite raportul', detail: 'Cu trimiteri și dovezi' },
    },
    featuresTitle: 'Ce găsești în CADVisor',
    featuresBody: 'Tot ce îți trebuie ca să verifici mai repede conformitatea unei clădiri',
    features: {
      tenants: { title: 'O platformă, mai multe organizații', body: 'Organizații, proiecte și documentații, cu acces în funcție de rol' },
      analysis: { title: 'Analiză de planșe și documente', body: 'Fișiere IFC, DXF, PDF și DOCX, din care datele sunt extrase automat' },
      validation: { title: 'Verificare asistată de AI', body: 'Un motor de reguli și un model de limbaj care trebuie să citeze normativul pentru fiecare constatare' },
      review: { title: 'Specialistul are ultimul cuvânt', body: 'Un flux de verificare în care observațiile tale îmbunătățesc analizele următoare' },
      reports: { title: 'Rapoarte de conformitate', body: 'Rapoarte PDF cu trimiteri la normative, dovezi și constatări detaliate' },
      security: { title: 'Securitate la nivel de companie', body: 'Acces pe roluri, jurnal de activitate, fișiere păstrate în siguranță și date separate între organizații' },
    },
    disclaimerTitle: 'Notă importantă',
    disclaimerBody:
      'CADVisor oferă sugestii în sprijinul deciziei și nu înlocuiește verificarea de către specialiști atestați și nici o opinie juridică. Sistemul nu este o autoritate juridică și nici un organism de certificare a conformității. Pentru aprobarea finală, consultă întotdeauna specialiști calificați.',
    closingTitle: 'Începe prima verificare chiar azi',
    rights: 'Toate drepturile rezervate.',
  },
})
