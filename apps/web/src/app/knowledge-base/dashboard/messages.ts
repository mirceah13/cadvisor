import { defineMessages } from '@/lib/i18n/core'

/** "de" before the noun from 20 up, unless the last two digits are 01 to 19. */
const de = (n: number) => {
  const tail = Math.abs(n) % 100
  return n === 0 || (tail >= 1 && tail <= 19) ? '' : 'de '
}

export const messages = defineMessages({
  en: {
    title: 'Knowledge Base Dashboard',
    description: 'Overview of your AI training data and vector embeddings',
    totalDocuments: 'Total Documents',
    documentsUploaded: 'Compliance documents uploaded',
    textEmbeddings: 'Text Embeddings',
    totalChunks: (n: number, shown: string) => `${shown} total chunks in pgvector`,
    visualEmbeddings: 'Visual Embeddings',
    totalImages: (n: number, shown: string) => `${shown} total images extracted`,
    readyForSearch: 'Ready for Search',
    fullyProcessed: 'Fully processed documents',
    currentlyProcessing: 'Currently Processing',
    waitingInQueue: 'Waiting in Queue',
    processingFailed: 'Processing Failed',
    systemPerformance: 'System Performance',
    systemPerformanceHint: 'Overall embedding generation success rates',
    combinedSuccessRate: 'Combined Success Rate',
    itemsEmbedded: (done: string, total: string) => `${done} of ${total} items successfully embedded`,
    byCategory: 'Documents by Category',
    byCategoryHint: 'Distribution across compliance areas',
    noDocuments: 'No documents uploaded yet',
    aiModel: 'AI Model Information',
    aiModelHint: 'Language model and embeddings',
    embeddingModel: 'Embedding Model',
    embeddingModelHint: '768-dimensional embeddings via Ollama',
    vectorDatabase: 'Vector Database',
    vectorDatabaseHint: 'Cosine similarity search enabled',
    processing: 'Processing',
    processingHint: 'Async document ingestion pipeline',
  },
  ro: {
    title: 'Statistici normative',
    description: 'Privire de ansamblu asupra documentelor încărcate și a indexării lor',
    totalDocuments: 'Total documente',
    documentsUploaded: 'Normative încărcate',
    textEmbeddings: 'Fragmente de text indexate',
    totalChunks: (n: number, shown: string) =>
      n === 1 ? `${shown} fragment în total, în pgvector` : `${shown} ${de(n)}fragmente în total, în pgvector`,
    visualEmbeddings: 'Imagini indexate',
    totalImages: (n: number, shown: string) =>
      n === 1 ? `${shown} imagine extrasă în total` : `${shown} ${de(n)}imagini extrase în total`,
    readyForSearch: 'Pregătite pentru căutare',
    fullyProcessed: 'Documente prelucrate complet',
    currentlyProcessing: 'În prelucrare acum',
    waitingInQueue: 'La rând',
    processingFailed: 'Prelucrare eșuată',
    systemPerformance: 'Performanța sistemului',
    systemPerformanceHint: 'Cât din conținut a fost indexat, pe ansamblu',
    combinedSuccessRate: 'Rata de reușită totală',
    itemsEmbedded: (done: string, total: string) => `${done} din ${total} elemente indexate cu succes`,
    byCategory: 'Documente pe categorii',
    byCategoryHint: 'Distribuția pe domenii de reglementare',
    noDocuments: 'Niciun document încărcat încă',
    aiModel: 'Informații despre model',
    aiModelHint: 'Modelul de limbaj și reprezentările vectoriale',
    embeddingModel: 'Model de reprezentare vectorială',
    embeddingModelHint: 'Reprezentări vectoriale cu 768 de dimensiuni, prin Ollama',
    vectorDatabase: 'Bază de date vectorială',
    vectorDatabaseHint: 'Căutare după similaritatea cosinus activată',
    processing: 'Prelucrare',
    processingHint: 'Prelucrare asincronă a documentelor',
  },
})
