import { defineMessages, plural, pluralRo } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    checks: {
      fire_safety: 'Fire safety',
      accessibility: 'Accessibility',
      general_compliance: 'General building code',
      residential_code: 'Residential code',
      commercial_code: 'Commercial code',
      electrical_code: 'Electrical',
      plumbing_code: 'Plumbing',
      mechanical_code: 'Heating and ventilation',
    } as Record<string, string>,

    // usageLabel: the numbers arrive already formatted
    usageTokens: (input: string, output: string) => `${input} tokens in, ${output} out`,
    usageCost: (usd: number) => (usd < 0.01 ? 'under $0.01' : `$${usd.toFixed(2)}`),
    usageSeconds: (seconds: number) => `${seconds} s`,

    title: 'What was checked',
    assessedOf: (assessed: number, total: number) => `${assessed} of ${total} checks assessed`,
    statusAssessed: 'Assessed',
    statusFailed: 'Did not complete',
    statusNotAssessed: 'Not assessed',
    methodRules: 'Rule checks',
    methodRulesAndModel: 'Rules + model, citations verified',
    methodModel: 'Model, citations verified',
    findings: (n: number) => plural(n, 'finding', 'findings'),
    openKnowledgeBase: 'Open the knowledge base',
    factsRead: (n: number) => `${plural(n, 'fact', 'facts')} read from the drawings`,
    filesRead: (n: number) => `${plural(n, 'drawing file', 'drawing files')} read`,
    excerpts: (n: number) => plural(n, 'regulation excerpt', 'regulation excerpts'),
    sourcesFrom: (sources: string) => `from ${sources}`,
    model: (name: string, local: boolean, effort?: string) =>
      `model: ${name}${local ? ' (local)' : effort ? `, ${effort} effort` : ''}`,
    split: (rules: number, model: number) => `${rules} from rules, ${model} from the model`,
    rulebooks: (list: string) => `rulebook ${list}`,
    truncated: 'The answer was cut short, so some items may be missing.',
    modelDidNotRun: 'Model review did not run.',
    couldNotBeJudged: (n: number) => `${plural(n, 'requirement', 'requirements')} could not be judged`,
    leftOut: (n: number) => `${plural(n, 'unverified finding', 'unverified findings')} left out`,
    leftOutWhy: 'Left out because the cited regulation text or drawing fact could not be confirmed:',

    ruleId: (id: string) => `Rule ${id}`,
    ruleVersion: (version: number, rulebookVersion: string) => `version ${version} · rulebook ${rulebookVersion}`,
    basisRegulation: 'Based on the regulation',
    basisPractice: 'House rule',
    quoted: (text: string) => `“${text}”`,
    foundIn: (source?: string) => `found in ${source ?? 'your knowledge base'}`,
    notFoundInKb: 'not found in your knowledge base, so check it against your copy of the regulation',
    practiceNote: 'A rule of good practice, not a clause of the regulation. Treat it as a prompt to check.',

    numbersChecked: 'Numbers checked:',
    limitKind: { minimum: 'minimum', maximum: 'maximum' } as Record<string, string>,
    /** `kind` is already a word of this language, from `limitKind` */
    numbersCompared: (measured: string, kind: string, limit: string) =>
      `${measured} m on the drawing against a ${kind} of ${limit} m.`,
    citationChecked: 'Citation checked.',
    citationCheckedNote:
      "The drawing fact and the quoted words are confirmed; the comparison between them is the model's and needs your review.",
    onTheDrawing: 'On the drawing',
    layer: (name: string) => `layer ${name}`,
    regulation: 'Regulation',
  },
  ro: {
    checks: {
      fire_safety: 'Securitate la incendiu',
      accessibility: 'Accesibilitate',
      general_compliance: 'Cerințe generale de construire',
      residential_code: 'Clădiri de locuit',
      commercial_code: 'Clădiri comerciale',
      electrical_code: 'Instalații electrice',
      plumbing_code: 'Instalații sanitare',
      mechanical_code: 'Încălzire și ventilare',
    } as Record<string, string>,

    usageTokens: (input: string, output: string) => `${input} tokeni la intrare, ${output} la ieșire`,
    usageCost: (usd: number) => (usd < 0.01 ? 'sub 0,01 USD' : `${usd.toFixed(2).replace('.', ',')} USD`),
    usageSeconds: (seconds: number) => `${seconds} s`,

    title: 'Ce s-a verificat',
    assessedOf: (assessed: number, total: number) => `${assessed} din ${total} verificări evaluate`,
    statusAssessed: 'Evaluat',
    statusFailed: 'Nu s-a încheiat',
    statusNotAssessed: 'Neevaluat',
    methodRules: 'Verificări pe reguli',
    methodRulesAndModel: 'Reguli + model, citate verificate',
    methodModel: 'Model, citate verificate',
    findings: (n: number) => pluralRo(n, 'constatare', 'constatări'),
    openKnowledgeBase: 'Deschide baza de normative',
    factsRead: (n: number) => pluralRo(n, 'fapt citit din planșe', 'fapte citite din planșe'),
    filesRead: (n: number) => pluralRo(n, 'fișier de planșă citit', 'fișiere de planșă citite'),
    excerpts: (n: number) => pluralRo(n, 'fragment de normativ', 'fragmente de normativ'),
    sourcesFrom: (sources: string) => `din ${sources}`,
    model: (name: string, local: boolean, effort?: string) =>
      `model: ${name}${local ? ' (local)' : effort ? `, efort ${effort}` : ''}`,
    split: (rules: number, model: number) => `${rules} din reguli, ${model} de la model`,
    rulebooks: (list: string) => `set de reguli ${list}`,
    truncated: 'Răspunsul a fost trunchiat, așa că pot lipsi unele elemente.',
    modelDidNotRun: 'Verificarea cu modelul nu a rulat.',
    couldNotBeJudged: (n: number) =>
      n === 1
        ? '1 cerință nu a putut fi evaluată'
        : `${pluralRo(n, 'cerință', 'cerințe')} nu au putut fi evaluate`,
    leftOut: (n: number) =>
      n === 1
        ? '1 constatare neverificată a fost omisă'
        : `${pluralRo(n, 'constatare neverificată', 'constatări neverificate')} au fost omise`,
    leftOutWhy: 'Omise deoarece textul de normativ citat sau faptul citit din planșă nu a putut fi confirmat:',

    ruleId: (id: string) => `Regula ${id}`,
    ruleVersion: (version: number, rulebookVersion: string) =>
      `versiunea ${version} · set de reguli ${rulebookVersion}`,
    basisRegulation: 'Pe baza normativului',
    basisPractice: 'Regulă de bună practică',
    quoted: (text: string) => `„${text}”`,
    foundIn: (source?: string) => `găsit în ${source ?? 'baza ta de normative'}`,
    notFoundInKb: 'negăsit în baza ta de normative, deci verifică-l cu exemplarul tău al normativului',
    practiceNote: 'O regulă de bună practică, nu un articol din normativ. Ia-o ca pe un îndemn de a verifica.',

    numbersChecked: 'Valori verificate:',
    limitKind: { minimum: 'minim', maximum: 'maxim' } as Record<string, string>,
    numbersCompared: (measured: string, kind: string, limit: string) =>
      `${measured} m pe planșă față de un ${kind} de ${limit} m.`,
    citationChecked: 'Citat verificat.',
    citationCheckedNote:
      'Faptul citit din planșă și cuvintele citate sunt confirmate; comparația dintre ele aparține modelului și trebuie verificată de tine.',
    onTheDrawing: 'Pe planșă',
    layer: (name: string) => `strat ${name}`,
    regulation: 'Normativ',
  },
})
