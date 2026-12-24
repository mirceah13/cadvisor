import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'Building details',
    answered: (n: number, total: number) => `${n} of ${total} answered`,
    description:
      'Regulations size exits, doors and stairs by how many people use them, which a plan does not show. Answer what you know; a blank stays unknown and is never assumed. Findings that rely on an answer say so.',
    fields: {
      building_use: 'Building use',
      occupants_floor: 'People on this floor',
      occupants_building: 'People in the building',
      exits_floor: 'Exits from this floor',
      escape_stairs: 'Escape stairs',
      building_height_m: 'Building height (m)',
      escape_doors: 'Doors on the escape route',
      sprinklers: 'Sprinklers',
    },
    usePlaceholder: 'e.g. offices, warehouse, school',
    doorsPlaceholder: 'Door tags from the plan, e.g. Ui4, Ui5',
    notStated: 'Not stated',
    saving: 'Saving...',
    saveDetails: 'Save details',
    savedTitle: 'Saved',
    savedBody: 'The next analysis will use these details.',
    saveFailedTitle: 'Save failed',
    saveFailedBody: 'Check the values and try again.',
  },
  ro: {
    title: 'Date despre clădire',
    answered: (n: number, total: number) => `${n} din ${total} completate`,
    description:
      'Normativele dimensionează ieșirile, ușile și scările după numărul de persoane care le folosesc, lucru care nu se vede într-un plan. Completează ce știi; un câmp gol rămâne necunoscut și nu se presupune nimic. Constatările care se bazează pe un răspuns precizează acest lucru.',
    fields: {
      building_use: 'Destinația clădirii',
      occupants_floor: 'Persoane pe acest nivel',
      occupants_building: 'Persoane în clădire',
      exits_floor: 'Ieșiri de pe acest nivel',
      escape_stairs: 'Scări de evacuare',
      building_height_m: 'Înălțimea clădirii (m)',
      escape_doors: 'Uși pe calea de evacuare',
      sprinklers: 'Sprinklere',
    },
    usePlaceholder: 'de ex. birouri, depozit, școală',
    doorsPlaceholder: 'Etichetele ușilor din plan, de ex. Ui4, Ui5',
    notStated: 'Nedeclarat',
    saving: 'Se salvează…',
    saveDetails: 'Salvează datele',
    savedTitle: 'Salvat',
    savedBody: 'Următoarea analiză va folosi aceste date.',
    saveFailedTitle: 'Salvarea nu a reușit',
    saveFailedBody: 'Verifică valorile și încearcă din nou.',
  },
})
