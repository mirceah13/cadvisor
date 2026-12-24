import { defineMessages, plural, pluralRo } from '@/lib/i18n/core'

/**
 * In these texts **words** are shown bold and [words] become the link to the
 * ODA File Converter: the component renders both (see `rich` there).
 *
 * Counts that are shown with digit grouping take the number (for the plural)
 * and the same number already formatted (for display).
 */
const roCount = (n: number, shown: string, one: string, many: string) =>
  pluralRo(n, one, many).replace(String(n), shown)

export const messages = defineMessages({
  en: {
    // Raw JSON viewer
    rawJsonTitle: 'Raw JSON metadata',
    rawJsonHint:
      'Not pre-loaded to avoid blocking the browser. Click below to parse and display the data incrementally as you scroll.',
    loadRawData: 'Load Raw Data',
    parsingJson: 'Parsing JSON…',
    showingLines: (shown: string, total: string) => `Showing **${shown}** / ${total} lines`,
    copiedAll: 'Copied!',
    copyAll: 'Copy all',
    moreLines: (n: number, shown: string) => `↓ ${shown} more ${n === 1 ? 'line' : 'lines'} — scroll to load`,

    // Layer colours (AutoCAD colour index)
    colors: {
      1: 'Red',
      2: 'Yellow',
      3: 'Green',
      4: 'Cyan',
      5: 'Blue',
      6: 'Magenta',
      7: 'White',
      8: 'Dark Gray',
      9: 'Gray',
    } as Record<number, string>,
    colorByLayer: 'ByLayer',

    // Empty states
    noFilesTitle: 'No files uploaded yet.',
    noFilesHint: 'Upload a CAD file to see extracted metadata.',
    noMetadataTitle: 'No CAD metadata extracted yet.',
    noMetadataProcessing: 'Files are being processed or no parseable CAD files were found.',
    noMetadataUpload: 'Upload CAD files (DXF, DWG, IFC) to see extracted details.',

    // Toolbar and search
    chooseFile: 'Choose a file…',
    searchPlaceholder: 'Search metadata…',
    fieldsMatch: (n: number, query: string) =>
      `${plural(n, 'field', 'fields')} ${n === 1 ? 'matches' : 'match'} “${query}”`,
    searchResults: 'Search Results',
    showingMatching: (query: string) => `Showing all fields matching "${query}"`,
    noResults: (query: string) => `No results found for "${query}"`,

    tabs: {
      overview: 'Overview',
      building: 'Building',
      geometry: 'Geometry',
      parsing: 'Parsing Report',
      raw: 'Raw Data',
      apsRaw: 'APS Raw',
    },

    // Overview
    processingComplete: 'Processing complete',
    completedIn: (seconds: string) => `Completed in ${seconds}s`,
    partialParse: 'Partial parse',
    partialParseNote: 'Some content was extracted; analysis can proceed',
    processingFailed: 'Processing failed',
    fileSize: 'File Size',
    format: 'Format',
    entities: 'Entities',
    rooms: 'Rooms',
    fireSpecs: 'Fire Specs',
    layers: 'Layers',
    storeys: 'Storeys',
    entityBreakdown: 'Entity breakdown',
    blocks: 'Blocks',
    textObjects: 'Text Objects',
    spaces: 'Spaces',
    buildingName: 'Building Name',
    processingError: 'Processing Error',

    // Building
    buildingInformation: 'Building Information',
    buildingElements: 'Building Elements',
    buildingSystems: 'Building Systems',
    drawingLayers: 'Drawing Layers',
    moreLayers: (n: number) => `+${n} more ${n === 1 ? 'layer' : 'layers'} — see Raw Data tab for full list`,
    roomsAndSpaces: 'Rooms & Spaces',
    fireSafetySpecs: 'Fire Safety Specifications',
    fireElementTypes: {
      wall: 'Wall',
      floor_slab: 'Floor slab',
      stair: 'Stair',
      door: 'Door',
      smoke_ventilation: 'Smoke ventilation',
      insulation: 'Insulation',
      general: 'General',
    } as Record<string, string>,
    fireLegend:
      'REI = Resistance / Insulation / Integrity (min). EI = Integrity / Insulation. Grouped by drawing layer / zone.',
    evacuationData: 'Evacuation Data',
    evacuationTypes: { travel_distance: 'Travel Distance' } as Record<string, string>,
    noBuildingInfo: 'No building information available in this file',

    // Geometry
    geometryIntroTitle: 'Understanding Geometry Data',
    geometryIntro:
      'This tab shows the geometric elements in your CAD file. **Entities** are drawing objects like lines, arcs, and text. **Dimensions** show measurements. **Quantities** provide counts of building elements.',
    entityCount: 'Entity Count',
    entitiesExplained: '**Entities** are the basic geometric objects in the drawing. Common types include:',
    entityTypes: [
      '**LINE:** Straight segments connecting two points',
      '**TEXT:** Text labels and annotations',
      '**HATCH:** Filled areas with patterns',
      '**INSERT:** Block references (repeated elements)',
      '**LWPOLYLINE:** Connected line segments forming shapes',
    ],
    dimensions: 'Dimensions',
    dimensionsExplained:
      '**Dimensions** indicate measurements in the drawing, showing distances, angles, and sizes of building elements.',
    quantities: 'Quantities',
    quantitiesExplained:
      '**Quantities** provide counts and measurements of building components (walls, doors, windows, etc.) extracted from the model.',
    storeysFloors: 'Storeys/Floors',
    storeysExplained:
      '**Storeys** represent building levels/floors in the model, helping organize elements by vertical location.',
    structuralElements: 'Structural Elements',
    beams: 'Beams',
    slabs: 'Slabs',
    structuralLayers: 'Structural Layers',
    structuralLayersHeading: 'STRUCTURAL LAYERS',
    textAnnotations: 'Text Annotations',
    textAnnotationsExplained:
      'Decoded MTEXT and TEXT content from the drawing — includes notes, labels, and specifications.',
    noGeometryInfo: 'No geometry information available in this file',

    // Parsing report
    parsingReport: 'Parsing Report',
    parsingReportDescription: (filename: string) =>
      `Detailed information about the file parsing process for ${filename}`,
    status: 'Status',
    processingStatus: {
      pending: 'Pending',
      processing: 'Processing',
      completed: 'Completed',
      partial: 'Partial',
      failed: 'Failed',
    } as Record<string, string>,
    textExtracted: 'Text Extracted',
    processingDetails: 'Processing Details',
    startedAt: 'Started At',
    completedAt: 'Completed At',
    extractionMethod: 'Extraction Method',
    dxfVersion: 'DXF Version',
    messagesHeading: 'Messages',
    information: 'Information',
    parsingError: 'Parsing Error',
    recoveryFailed: 'Recovery Attempt Failed',
    extractedText: 'Extracted Text Content',
    parsingLog: 'Detailed Parsing Log',
    parsingLogNote:
      'This log shows the step-by-step parsing process including conversion, parsing attempts, and recovery operations.',
    mtextTitle: 'Understanding MTEXT Parsing Errors',
    mtextBody:
      "The MTEXT errors you're seeing are a **known limitation of LibreDWG**, the open-source DWG converter we use. While your file is perfectly valid and opens fine in AutoCAD/Autodesk viewers, LibreDWG struggles with complex MTEXT formatting codes.",
    solutions: 'Solutions:',
    partialSolutions: [
      'The system successfully extracted some content and analysis can proceed',
      'For better results, export your DWG as DXF directly from AutoCAD (File → Save As → DXF format)',
      'Alternatively, use [ODA File Converter] (free) to convert DWG to DXF before uploading',
    ],
    failedSolutions: [
      'Convert to DXF format using AutoCAD or [ODA File Converter]',
      'Open the DWG in AutoCAD and use AUDIT command to repair any issues',
      'Simplify complex MTEXT formatting before exporting',
      'Save as an older DXF version (R2000 or R2004) for better compatibility',
    ],
    technicalNote:
      '**Technical note:** LibreDWG generates malformed formatting codes like "|i0|c0|p34;\\fArial" that ezdxf cannot parse. This is a LibreDWG bug, not an issue with your file.',

    // Raw data
    rawCadMetadata: 'Raw CAD Metadata',
    rawCadDescription: (filename: string) =>
      `Complete JSON representation of extracted file metadata from ${filename}`,

    // APS raw responses
    apsTitle: 'APS Raw API Responses',
    apsDescription:
      'Complete unfiltered responses from Autodesk Platform Services APIs - ALL data preserved without truncation',
    apsAvailableTitle: 'Complete Unfiltered Data Available',
    apsAvailableBody: (count: number) =>
      `Complete APS API responses with ALL objects and properties (unfiltered and untruncated). Contains ${plural(count, 'complete API response', 'complete API responses')}.`,
    totalObjects: (total: string) => `**Total objects:** ${total}`,
    downloadApsTitle: 'Download Raw APS Data',
    downloadApsBody:
      'The complete unfiltered APS responses are too large to display in the browser. Download the JSON file to view all data.',
    downloadApsButton: 'Download APS Raw Data (JSON)',
    apsUnavailableTitle: 'APS raw responses not available for this file.',
    apsUnavailableHint: 'Upload a new CAD file to process it with the enhanced APS extraction.',
  },
  ro: {
    // Raw JSON viewer
    rawJsonTitle: 'Metadate JSON brute',
    rawJsonHint:
      'Nu sunt încărcate dinainte, ca să nu blocheze browserul. Apasă mai jos pentru a le citi și a le afișa treptat, pe măsură ce derulezi.',
    loadRawData: 'Încarcă datele brute',
    parsingJson: 'Se citește JSON-ul…',
    showingLines: (shown: string, total: string) => `Se afișează **${shown}** / ${total} linii`,
    copiedAll: 'Copiat!',
    copyAll: 'Copiază tot',
    moreLines: (n: number, shown: string) =>
      `↓ încă ${roCount(n, shown, 'linie', 'linii')} — derulează pentru a le încărca`,

    // Layer colours (AutoCAD colour index)
    colors: {
      1: 'Roșu',
      2: 'Galben',
      3: 'Verde',
      4: 'Cyan',
      5: 'Albastru',
      6: 'Magenta',
      7: 'Alb',
      8: 'Gri închis',
      9: 'Gri',
    } as Record<number, string>,
    colorByLayer: 'ByLayer',

    // Empty states
    noFilesTitle: 'Încă nu a fost încărcat niciun fișier.',
    noFilesHint: 'Încarcă un fișier CAD pentru a vedea metadatele extrase.',
    noMetadataTitle: 'Încă nu au fost extrase metadate CAD.',
    noMetadataProcessing: 'Fișierele sunt în prelucrare sau nu s-a găsit niciun fișier CAD care poate fi citit.',
    noMetadataUpload: 'Încarcă fișiere CAD (DXF, DWG, IFC) pentru a vedea detaliile extrase.',

    // Toolbar and search
    chooseFile: 'Alege un fișier…',
    searchPlaceholder: 'Caută în metadate…',
    fieldsMatch: (n: number, query: string) =>
      `${pluralRo(n, 'câmp', 'câmpuri')} ${n === 1 ? 'se potrivește' : 'se potrivesc'} cu „${query}”`,
    searchResults: 'Rezultatele căutării',
    showingMatching: (query: string) => `Toate câmpurile care se potrivesc cu „${query}”`,
    noResults: (query: string) => `Niciun rezultat pentru „${query}”`,

    tabs: {
      overview: 'Prezentare generală',
      building: 'Clădire',
      geometry: 'Geometrie',
      parsing: 'Raport de citire',
      raw: 'Date brute',
      apsRaw: 'APS brut',
    },

    // Overview
    processingComplete: 'Prelucrare finalizată',
    completedIn: (seconds: string) => `Finalizată în ${seconds} s`,
    partialParse: 'Citire parțială',
    partialParseNote: 'O parte din conținut a fost extrasă; analiza poate continua',
    processingFailed: 'Prelucrare eșuată',
    fileSize: 'Dimensiune fișier',
    format: 'Format',
    entities: 'Entități',
    rooms: 'Încăperi',
    fireSpecs: 'Specificații incendiu',
    layers: 'Straturi',
    storeys: 'Niveluri',
    entityBreakdown: 'Entități pe tipuri',
    blocks: 'Blocuri',
    textObjects: 'Obiecte text',
    spaces: 'Spații',
    buildingName: 'Numele clădirii',
    processingError: 'Eroare de prelucrare',

    // Building
    buildingInformation: 'Informații despre clădire',
    buildingElements: 'Elemente de construcție',
    buildingSystems: 'Instalațiile clădirii',
    drawingLayers: 'Straturile planșei',
    moreLayers: (n: number) =>
      `încă ${pluralRo(n, 'strat', 'straturi')} — lista completă este în fila „Date brute”`,
    roomsAndSpaces: 'Încăperi și spații',
    fireSafetySpecs: 'Specificații de securitate la incendiu',
    fireElementTypes: {
      wall: 'Perete',
      floor_slab: 'Planșeu',
      stair: 'Scară',
      door: 'Ușă',
      smoke_ventilation: 'Desfumare',
      insulation: 'Izolație',
      general: 'General',
    } as Record<string, string>,
    fireLegend:
      'REI = capacitate portantă / etanșeitate / izolare termică (min). EI = etanșeitate / izolare termică. Grupate după stratul planșei / zonă.',
    evacuationData: 'Date de evacuare',
    evacuationTypes: { travel_distance: 'Lungime de evacuare' } as Record<string, string>,
    noBuildingInfo: 'Acest fișier nu conține informații despre clădire',

    // Geometry
    geometryIntroTitle: 'Cum se citesc datele de geometrie',
    geometryIntro:
      'Această filă arată elementele geometrice din fișierul CAD. **Entitățile** sunt obiecte desenate, precum linii, arce și texte. **Cotele** arată măsurători. **Cantitățile** dau numărul elementelor de construcție.',
    entityCount: 'Număr de entități',
    entitiesExplained: '**Entitățile** sunt obiectele geometrice de bază ale planșei. Tipuri frecvente:',
    entityTypes: [
      '**LINE:** segmente drepte între două puncte',
      '**TEXT:** etichete și adnotări text',
      '**HATCH:** suprafețe umplute cu hașuri',
      '**INSERT:** referințe la blocuri (elemente repetate)',
      '**LWPOLYLINE:** segmente de linie legate, care formează contururi',
    ],
    dimensions: 'Cote',
    dimensionsExplained:
      '**Cotele** indică măsurătorile din planșă: distanțe, unghiuri și dimensiuni ale elementelor de construcție.',
    quantities: 'Cantități',
    quantitiesExplained:
      '**Cantitățile** dau numărul și măsurătorile componentelor clădirii (pereți, uși, ferestre etc.), extrase din model.',
    storeysFloors: 'Niveluri',
    storeysExplained:
      '**Nivelurile** sunt etajele clădirii din model și ajută la gruparea elementelor după poziția pe verticală.',
    structuralElements: 'Elemente structurale',
    beams: 'Grinzi',
    slabs: 'Planșee',
    structuralLayers: 'Straturi structurale',
    structuralLayersHeading: 'STRATURI STRUCTURALE',
    textAnnotations: 'Adnotări text',
    textAnnotationsExplained: 'Conținutul MTEXT și TEXT decodat din planșă — note, etichete și specificații.',
    noGeometryInfo: 'Acest fișier nu conține informații de geometrie',

    // Parsing report
    parsingReport: 'Raport de citire',
    parsingReportDescription: (filename: string) => `Informații detaliate despre citirea fișierului ${filename}`,
    status: 'Stare',
    processingStatus: {
      pending: 'În așteptare',
      processing: 'În prelucrare',
      completed: 'Finalizat',
      partial: 'Parțial',
      failed: 'Eșuat',
    } as Record<string, string>,
    textExtracted: 'Text extras',
    processingDetails: 'Detalii de prelucrare',
    startedAt: 'Început la',
    completedAt: 'Finalizat la',
    extractionMethod: 'Metodă de extragere',
    dxfVersion: 'Versiune DXF',
    messagesHeading: 'Mesaje',
    information: 'Informație',
    parsingError: 'Eroare de citire',
    recoveryFailed: 'Încercarea de recuperare a eșuat',
    extractedText: 'Text extras din fișier',
    parsingLog: 'Jurnal detaliat de citire',
    parsingLogNote:
      'Jurnalul arată pas cu pas citirea fișierului: conversia, încercările de citire și operațiunile de recuperare.',
    mtextTitle: 'Despre erorile de citire MTEXT',
    mtextBody:
      'Erorile MTEXT pe care le vezi sunt o **limitare cunoscută a LibreDWG**, convertorul DWG cu sursă deschisă pe care îl folosim. Deși fișierul este perfect valid și se deschide fără probleme în AutoCAD sau în vizualizatoarele Autodesk, LibreDWG nu se descurcă bine cu codurile complexe de formatare MTEXT.',
    solutions: 'Soluții:',
    partialSolutions: [
      'Sistemul a extras o parte din conținut, iar analiza poate continua',
      'Pentru rezultate mai bune, exportă fișierul DWG ca DXF direct din AutoCAD (File → Save As → format DXF)',
      'Ca alternativă, folosește [ODA File Converter] (gratuit) pentru a converti DWG în DXF înainte de încărcare',
    ],
    failedSolutions: [
      'Convertește în format DXF cu AutoCAD sau cu [ODA File Converter]',
      'Deschide fișierul DWG în AutoCAD și folosește comanda AUDIT pentru a repara eventualele probleme',
      'Simplifică formatarea MTEXT complexă înainte de export',
      'Salvează într-o versiune DXF mai veche (R2000 sau R2004), pentru o compatibilitate mai bună',
    ],
    technicalNote:
      '**Notă tehnică:** LibreDWG generează coduri de formatare greșite, precum „|i0|c0|p34;\\fArial”, pe care ezdxf nu le poate citi. Este o eroare a LibreDWG, nu o problemă a fișierului tău.',

    // Raw data
    rawCadMetadata: 'Metadate CAD brute',
    rawCadDescription: (filename: string) => `Reprezentarea JSON completă a metadatelor extrase din ${filename}`,

    // APS raw responses
    apsTitle: 'Răspunsuri brute de la API-ul APS',
    apsDescription:
      'Răspunsurile complete, nefiltrate, ale API-urilor Autodesk Platform Services — toate datele sunt păstrate, fără trunchiere',
    apsAvailableTitle: 'Sunt disponibile datele complete, nefiltrate',
    apsAvailableBody: (count: number) =>
      `Răspunsurile complete ale API-ului APS, cu toate obiectele și proprietățile (nefiltrate și netrunchiate). Conține ${pluralRo(count, 'răspuns complet', 'răspunsuri complete')} de la API.`,
    totalObjects: (total: string) => `**Total obiecte:** ${total}`,
    downloadApsTitle: 'Descarcă datele APS brute',
    downloadApsBody:
      'Răspunsurile APS complete, nefiltrate, sunt prea mari pentru a fi afișate în browser. Descarcă fișierul JSON pentru a vedea toate datele.',
    downloadApsButton: 'Descarcă datele APS brute (JSON)',
    apsUnavailableTitle: 'Răspunsurile APS brute nu sunt disponibile pentru acest fișier.',
    apsUnavailableHint: 'Încarcă un fișier CAD nou pentru a-l prelucra cu extragerea APS îmbunătățită.',
  },
})
