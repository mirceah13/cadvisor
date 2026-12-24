'use client'

import { BrickLoader } from '@/components/brick-loader'
import { useState, useMemo, useEffect, useCallback, useRef } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api-client'
import { 
  Search, 
  FileText, 
  Layers, 
  Box, 
  Ruler, 
  Type, 
  Grid, 
  Building2,
  Home,
  Info,
  ChevronDown,
  ChevronRight,
  AlertCircle,
  Calculator,
  CheckCircle2,
  Flame,
  ShieldCheck,
  Navigation,
  DoorOpen,
  Sofa
} from 'lucide-react'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { Button } from '@/components/ui/button'
import { useFormat, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages } from './file-details-tab.messages'

const ODA_CONVERTER_URL = 'https://www.opendesign.com/guestfiles/oda_file_converter'

/**
 * A message with its marks rendered: **words** bold, [words] as the link to
 * the ODA File Converter. Only for text from the message bundle.
 */
function rich(
  text: string,
  bold: (part: string, key: number) => React.ReactNode = (part, key) => <strong key={key}>{part}</strong>,
): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\[[^\]]+\])/).map((part, i) => {
    if (part.length > 4 && part.startsWith('**') && part.endsWith('**')) return bold(part.slice(2, -2), i)
    if (part.length > 2 && part.startsWith('[') && part.endsWith(']')) {
      return (
        <a key={i} href={ODA_CONVERTER_URL} target="_blank" rel="noopener noreferrer" className="underline hover:text-info">
          {part.slice(1, -1)}
        </a>
      )
    }
    return part
  })
}

// ---------------------------------------------------------------------------
// Lazy JSON viewer — defers stringify and renders lines incrementally via
// IntersectionObserver so the browser never blocks on large payloads.
// ---------------------------------------------------------------------------
function LazyJsonViewer({ data }: { data: any }) {
  const [loadState, setLoadState] = useState<'idle' | 'loading' | 'done'>('idle')
  const [lines, setLines] = useState<string[]>([])
  const [visibleEnd, setVisibleEnd] = useState(300)
  const [copied, setCopied] = useState(false)
  const sentinelRef = useRef<HTMLDivElement>(null)
  const m = useMessages(messages)
  const fmt = useFormat()

  const handleLoad = useCallback(() => {
    setLoadState('loading')
    // setTimeout defers off the current paint cycle so the spinner actually
    // renders before the (potentially multi-ms) JSON.stringify runs.
    setTimeout(() => {
      const json = JSON.stringify(data, null, 2)
      setLines(json.split('\n'))
      setLoadState('done')
    }, 0)
  }, [data])

  // When the sentinel div scrolls into view, reveal 300 more lines.
  useEffect(() => {
    if (loadState !== 'done' || visibleEnd >= lines.length) return
    const el = sentinelRef.current
    if (!el) return
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) setVisibleEnd(v => Math.min(v + 300, lines.length))
      },
      { rootMargin: '200px', threshold: 0 }
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [loadState, lines.length, visibleEnd])

  const handleCopy = useCallback(async () => {
    if (!lines.length) return
    await navigator.clipboard.writeText(lines.join('\n'))
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }, [lines])

  if (loadState === 'idle') {
    return (
      <div className="flex flex-col items-center justify-center py-12 gap-4 text-center">
        <FileText className="h-12 w-12 text-muted-foreground" />
        <div className="space-y-1">
          <p className="font-medium">{m.rawJsonTitle}</p>
          <p className="text-sm text-muted-foreground max-w-sm">
            {m.rawJsonHint}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={handleLoad}>
          {m.loadRawData}
        </Button>
      </div>
    )
  }

  if (loadState === 'loading') {
    return (
      <div className="flex items-center justify-center py-12 gap-3">
        <BrickLoader size="sm" />
        <span className="text-sm text-muted-foreground">{m.parsingJson}</span>
      </div>
    )
  }

  const totalLines = lines.length
  const shown = Math.min(visibleEnd, totalLines)
  const remaining = totalLines - shown

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-xs text-muted-foreground">
        <span>
          {rich(m.showingLines(fmt.number(shown), fmt.number(totalLines)), (part, key) => (
            <span key={key} className="font-medium text-foreground">{part}</span>
          ))}
        </span>
        <Button variant="ghost" size="sm" className="h-6 text-xs gap-1" onClick={handleCopy}>
          {copied ? m.copiedAll : m.copyAll}
        </Button>
      </div>
      <div className="overflow-auto max-h-[600px] rounded-lg border bg-muted">
        <pre className="p-4 text-xs font-mono">
          {lines.slice(0, shown).join('\n')}
        </pre>
        {remaining > 0 && (
          <div
            ref={sentinelRef}
            className="px-4 py-3 text-xs text-muted-foreground text-center border-t"
          >
            {m.moreLines(remaining, fmt.number(remaining))}
          </div>
        )}
      </div>
    </div>
  )
}

interface FileDetailsTabProps {
  profile: any
  files: any[]
  initialFileId?: string | null
}

interface CollapsibleSectionProps {
  title: string
  icon: React.ReactNode
  badge?: string | number
  children: React.ReactNode
  defaultOpen?: boolean
}

function CollapsibleSection({ title, icon, badge, children, defaultOpen = false }: CollapsibleSectionProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen)

  return (
    <Collapsible open={isOpen} onOpenChange={setIsOpen} className="border rounded-lg">
      <CollapsibleTrigger asChild>
        <Button
          variant="ghost"
          className="w-full justify-between p-4 hover:bg-muted/50"
        >
          <div className="flex items-center gap-3">
            {icon}
            <span className="font-semibold">{title}</span>
            {badge && (
              <Badge variant="secondary" className="ml-2">
                {badge}
              </Badge>
            )}
          </div>
          {isOpen ? (
            <ChevronDown className="h-4 w-4" />
          ) : (
            <ChevronRight className="h-4 w-4" />
          )}
        </Button>
      </CollapsibleTrigger>
      <CollapsibleContent className="p-4 pt-0">
        {children}
      </CollapsibleContent>
    </Collapsible>
  )
}

function DataRow({ label, value, unit }: { label: string; value: any; unit?: string }) {
  const c = useMessages(common)
  if (value === null || value === undefined || value === '') return null

  return (
    <div className="flex justify-between py-2 border-b last:border-0">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="text-sm font-medium">
        {typeof value === 'boolean' ? (
          <Badge variant={value ? 'default' : 'secondary'}>
            {value ? c.states.yes : c.states.no}
          </Badge>
        ) : typeof value === 'object' ? (
          JSON.stringify(value)
        ) : (
          `${value}${unit ? ` ${unit}` : ''}`
        )}
      </span>
    </div>
  )
}

function DataGrid({ data }: { data: Record<string, any> }) {
  return (
    <div className="space-y-1">
      {Object.entries(data).map(([key, value]) => (
        <DataRow key={key} label={key.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())} value={value} />
      ))}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Color helpers
// layer.rgb  = [r,g,b] list (preferred — set by updated parser)
// layer.color = ACI integer (fallback)
// ---------------------------------------------------------------------------
function rgbToHex(rgb: number[] | null | undefined): string {
  if (!rgb || rgb.length < 3) return '#888888'
  const [r, g, b] = rgb
  return `#${r.toString(16).padStart(2,'0')}${g.toString(16).padStart(2,'0')}${b.toString(16).padStart(2,'0')}`
}

function aciToHex(aci: number | null | undefined): string {
  const fixed: Record<number, string> = {
    1:'#ff0000',2:'#ffff00',3:'#00ff00',4:'#00ffff',
    5:'#0000ff',6:'#ff00ff',7:'#ffffff',8:'#414141',9:'#808080',
  }
  if (aci == null || aci === 256 || aci === 0) return '#888888'
  if (fixed[aci]) return fixed[aci]
  if (aci >= 10 && aci <= 249) {
    const hue = Math.round(((aci - 10) / 240) * 360)
    return `hsl(${hue},80%,55%)`
  }
  return '#888888'
}

/** Resolve the best CSS color string from a layer object (prefers .rgb, falls back to .color ACI) */
function layerColor(layer: any): string {
  if (layer?.rgb && Array.isArray(layer.rgb) && layer.rgb.length === 3) return rgbToHex(layer.rgb)
  return aciToHex(layer?.color)
}

function aciToName(
  aci: number | null | undefined,
  names: { colors: Record<number, string>; colorByLayer: string } = messages.en,
): string {
  if (aci == null || aci === 256) return names.colorByLayer
  return names.colors[aci] ?? `ACI ${aci}`
}

export function FileDetailsTab({ profile, files, initialFileId }: FileDetailsTabProps) {
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedFileId, setSelectedFileId] = useState<string | null>(null)

  // When parent navigates here with a specific file, select it
  useEffect(() => {
    if (initialFileId) setSelectedFileId(initialFileId)
  }, [initialFileId])

  // Get files with metadata
  const filesWithMetadata = useMemo(() => {
    return files.filter(f => f.file_metadata && Object.keys(f.file_metadata).length > 0)
  }, [files])

  // Select first file with metadata by default
  useEffect(() => {
    if (!selectedFileId && filesWithMetadata.length > 0) {
      setSelectedFileId(filesWithMetadata[0].id)
    }
  }, [filesWithMetadata, selectedFileId])

  const selectedFile = useMemo(() => {
    return files.find(f => f.id === selectedFileId)
  }, [files, selectedFileId])

  const metadata = selectedFile?.file_metadata || {}

  // "8.0 MB" in the current language; the number and the unit are shown apart
  const sizeBytes = selectedFile?.size_bytes || selectedFile?.size
  const fileSize = sizeBytes ? fmt.bytes(sizeBytes) : null

  // Flatten metadata for search
  const flattenData = useCallback((obj: any, prefix = ''): Record<string, string> => {
    let result: Record<string, string> = {}
    
    for (const key in obj) {
      const value = obj[key]
      const newKey = prefix ? `${prefix}.${key}` : key
      
      if (value === null || value === undefined) continue
      
      if (typeof value === 'object' && !Array.isArray(value)) {
        result = { ...result, ...flattenData(value, newKey) }
      } else {
        result[newKey] = String(value)
      }
    }
    
    return result
  }, [])

  const flatData = useMemo(() => {
    if (!metadata || Object.keys(metadata).length === 0) return {}
    return flattenData(metadata)
  }, [metadata, flattenData])

  const filteredData = useMemo(() => {
    if (!searchQuery.trim()) return flatData
    
    const query = searchQuery.toLowerCase()
    return Object.entries(flatData).reduce((acc, [key, value]) => {
      if (key.toLowerCase().includes(query) || value.toLowerCase().includes(query)) {
        acc[key] = value
      }
      return acc
    }, {} as Record<string, string>)
  }, [flatData, searchQuery])



  if (files.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12">
          <FileText className="h-12 w-12 text-muted-foreground mb-4" />
          <p className="text-muted-foreground text-center">
            {m.noFilesTitle}<br />
            {m.noFilesHint}
          </p>
        </CardContent>
      </Card>
    )
  }

  if (filesWithMetadata.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12">
          <AlertCircle className="h-12 w-12 text-warning mb-4" />
          <p className="text-muted-foreground text-center">
            {m.noMetadataTitle}<br />
            {files.length > 0 ? m.noMetadataProcessing : m.noMetadataUpload}
          </p>
        </CardContent>
      </Card>
    )
  }

  return (
    <div className="space-y-4">
      {/* File toolbar */}
      <Card>
        <CardContent className="px-5 py-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:gap-6">

            {/* Left: prominent file selector + metadata below */}
            <div className="flex flex-col gap-1.5 min-w-0">
              {filesWithMetadata.length > 1 ? (
                <Select value={selectedFileId ?? undefined} onValueChange={setSelectedFileId}>
                  <SelectTrigger className="h-10 w-full max-w-[510px] sm:w-[510px] bg-muted/60 font-medium text-sm border-border/80 hover:bg-muted transition-colors">
                    <SelectValue placeholder={m.chooseFile} />
                  </SelectTrigger>
                  <SelectContent className="w-[min(510px,calc(100vw-2rem))]">
                    {filesWithMetadata.map((file) => (
                      <SelectItem key={file.id} value={file.id}>
                        <span className="flex items-center gap-2">
                          <FileText className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                          {file.filename}
                        </span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : selectedFile ? (
                <div className="flex items-center gap-2 h-10 px-3 rounded-md bg-muted/60 border border-border/80 w-fit max-w-full sm:max-w-[510px]">
                  <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="text-sm font-medium truncate">{selectedFile.filename}</span>
                </div>
              ) : null}


            </div>

            {/* Push search to the right */}
            <div className="hidden flex-1 sm:block" />

            {/* Search */}
            <div className="flex flex-col gap-1 sm:shrink-0 sm:items-end">
              <div className="relative w-full sm:w-60">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground pointer-events-none" />
                <Input
                  type="text"
                  placeholder={m.searchPlaceholder}
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="pl-9 h-10 text-sm"
                />
              </div>
              {searchQuery && (
                <p className="text-xs text-muted-foreground">
                  {m.fieldsMatch(Object.keys(filteredData).length, searchQuery)}
                </p>
              )}
            </div>

          </div>
        </CardContent>
      </Card>

      {searchQuery ? (
        /* Search Results View */
        <Card>
          <CardHeader>
            <CardTitle>{m.searchResults}</CardTitle>
            <CardDescription>
              {m.showingMatching(searchQuery)}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {Object.keys(filteredData).length > 0 ? (
              <div className="space-y-1">
                {Object.entries(filteredData).map(([key, value]) => (
                  <div key={key} className="flex justify-between py-2 border-b last:border-0">
                    <span className="text-sm text-muted-foreground font-mono">{key}</span>
                    <span className="text-sm font-medium">{value}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-center text-muted-foreground py-8">
                {m.noResults(searchQuery)}
              </p>
            )}
          </CardContent>
        </Card>
      ) : (
        /* Full Details View */
        <Tabs defaultValue="overview" className="w-full">
        <div>
          <TabsList className="w-full">
            <TabsTrigger
              value="overview"
            >
              {m.tabs.overview}
            </TabsTrigger>
            <TabsTrigger
              value="building"
            >
              {m.tabs.building}
            </TabsTrigger>
            <TabsTrigger
              value="geometry"
            >
              {m.tabs.geometry}
            </TabsTrigger>
            <TabsTrigger
              value="parsing"
            >
              {m.tabs.parsing}
            </TabsTrigger>
            <TabsTrigger
              value="raw"
            >
              {m.tabs.raw}
            </TabsTrigger>
            <TabsTrigger
              value="aps-raw"
            >
              {m.tabs.apsRaw}
            </TabsTrigger>
          </TabsList>
        </div>

          {/* Overview Tab */}
          <TabsContent value="overview" className="space-y-4">
            {/* Processing status */}
            {metadata.processing_status === 'completed' ? (
              <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 px-4 py-2.5 rounded-lg border border-success/20 bg-success/5 text-sm">
                <CheckCircle2 className="h-4 w-4 text-success shrink-0" />
                <span className="font-medium text-success ">{m.processingComplete}</span>
                {metadata.processing_started_at && metadata.processing_completed_at && (
                  <span className="text-muted-foreground">
                    · {m.completedIn(fmt.number(
                      (new Date(metadata.processing_completed_at).getTime() - new Date(metadata.processing_started_at).getTime()) / 1000,
                      { minimumFractionDigits: 1, maximumFractionDigits: 1 },
                    ))}
                  </span>
                )}
                {(metadata.source_format || metadata.dxf_version) && (
                  <span className="text-muted-foreground ml-auto font-mono text-xs uppercase">
                    {metadata.source_format || 'DWG'}{metadata.dxf_version ? ` · ${metadata.dxf_version}` : ''}
                  </span>
                )}
              </div>
            ) : metadata.processing_status === 'partial' ? (
              <div className="flex items-center gap-2.5 px-4 py-2.5 rounded-lg border border-warning/20 bg-warning/5 text-sm">
                <AlertCircle className="h-4 w-4 text-warning shrink-0" />
                <span className="font-medium text-warning ">{m.partialParse}</span>
                <span className="text-muted-foreground">· {m.partialParseNote}</span>
              </div>
            ) : metadata.processing_status === 'failed' ? (
              <div className="flex items-center gap-2.5 px-4 py-2.5 rounded-lg border border-destructive/20 bg-destructive/5 text-sm">
                <AlertCircle className="h-4 w-4 text-destructive shrink-0" />
                <span className="font-medium text-destructive">{m.processingFailed}</span>
                {metadata.error && <span className="text-muted-foreground truncate">· {metadata.error}</span>}
              </div>
            ) : null}

            {/* Key metrics */}
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-px bg-card rounded-md overflow-hidden border [&>*]:shadow-[0_0_0_1px_hsl(var(--border))]">
              {/* File Size — always shown */}
              <div className="bg-card px-4 py-4 space-y-1.5">
                <div className="flex items-center gap-1.5 text-muted-foreground">
                  <FileText className="h-3.5 w-3.5" />
                  <span className="text-xs">{m.fileSize}</span>
                </div>
                <p className="text-2xl font-semibold tracking-tight tabular-nums">
                  {fileSize ? fileSize.slice(0, fileSize.lastIndexOf(' ')) : '?'}
                  <span className="text-sm font-normal text-muted-foreground ml-1">
                    {fileSize ? fileSize.slice(fileSize.lastIndexOf(' ') + 1) : 'MB'}
                  </span>
                </p>
              </div>

              {/* Format/Version */}
              {(metadata.dxf_version || metadata.file_schema || metadata.source_format) && (
                <div className="bg-card px-4 py-4 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-muted-foreground">
                    <Calculator className="h-3.5 w-3.5" />
                    <span className="text-xs">{m.format}</span>
                  </div>
                  <p className="text-2xl font-semibold tracking-tight truncate">
                    {metadata.dxf_version || metadata.file_schema || metadata.source_format?.toUpperCase()}
                  </p>
                </div>
              )}

              {/* Entities/Elements */}
              {(metadata.entities?.total || metadata.elements?.total_count) ? (
                <div className="bg-card px-4 py-4 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-muted-foreground">
                    <Box className="h-3.5 w-3.5" />
                    <span className="text-xs">{m.entities}</span>
                  </div>
                  <p className="text-2xl font-semibold tracking-tight tabular-nums">
                    {fmt.number(Number(metadata.entities?.total || metadata.elements?.total_count || 0))}
                  </p>
                </div>
              ) : null}

              {/* Rooms */}
              {metadata.rooms?.count > 0 && (
                <div className="bg-card px-4 py-4 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-muted-foreground">
                    <Sofa className="h-3.5 w-3.5" />
                    <span className="text-xs">{m.rooms}</span>
                  </div>
                  <p className="text-2xl font-semibold tracking-tight tabular-nums">{metadata.rooms.count}</p>
                </div>
              )}

              {/* Fire Elements */}
              {metadata.fire_elements?.count > 0 && (
                <div className="bg-card px-4 py-4 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-muted-foreground">
                    <Flame className="h-3.5 w-3.5" />
                    <span className="text-xs">{m.fireSpecs}</span>
                  </div>
                  <p className="text-2xl font-semibold tracking-tight tabular-nums">{metadata.fire_elements.count}</p>
                </div>
              )}

              {/* Layers/Storeys */}
              {(metadata.layers?.count || metadata.storeys?.count) ? (
                <div className="bg-card px-4 py-4 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-muted-foreground">
                    <Layers className="h-3.5 w-3.5" />
                    <span className="text-xs">{metadata.layers?.count ? m.layers : m.storeys}</span>
                  </div>
                  <p className="text-2xl font-semibold tracking-tight tabular-nums">
                    {metadata.layers?.count || metadata.storeys?.count || 0}
                  </p>
                </div>
              ) : null}
            </div>

            {/* Entity breakdown */}
            {metadata.entities?.by_type && Object.keys(metadata.entities.by_type).length > 0 && (
              <div className="rounded-lg border overflow-hidden">
                <div className="px-4 py-3 border-b bg-muted/30 flex items-center gap-2">
                  <Grid className="h-3.5 w-3.5 text-muted-foreground" />
                  <span className="text-xs font-medium text-muted-foreground uppercase tracking-wide">{m.entityBreakdown}</span>
                </div>
                <div className="grid grid-cols-2 md:grid-cols-3 divide-y md:divide-y-0 divide-border">
                  {Object.entries(metadata.entities.by_type)
                    .sort(([, a]: any, [, b]: any) => b - a)
                    .slice(0, 9)
                    .map(([type, count]: [string, any], i) => (
                      <div
                        key={type}
                        className={`flex items-center justify-between px-4 py-2.5 bg-card hover:bg-muted/40 transition-colors
                          ${i > 0 && i % 3 !== 0 ? 'border-l border-border' : ''}
                          ${i >= 3 ? 'border-t border-border' : ''}`}
                      >
                        <span className="text-sm text-muted-foreground capitalize">
                          {type.replace(/_/g, ' ')}
                        </span>
                        <span className="text-sm font-semibold tabular-nums">{fmt.number(Number(count))}</span>
                      </div>
                    ))}
                </div>
              </div>
            )}

            {/* DXF extra counters (Blocks, Text) */}
            {metadata.dxf_version && (metadata.blocks?.count || metadata.text?.count) && (
              <div className="grid grid-cols-2 gap-3">
                {metadata.blocks?.count ? (
                  <div className="brick rounded-lg bg-card px-4 py-4 space-y-1.5">
                    <p className="text-xs text-muted-foreground">{m.blocks}</p>
                    <p className="text-2xl font-semibold tabular-nums">{metadata.blocks.count}</p>
                  </div>
                ) : null}
                {metadata.text?.count ? (
                  <div className="brick rounded-lg bg-card px-4 py-4 space-y-1.5">
                    <p className="text-xs text-muted-foreground">{m.textObjects}</p>
                    <p className="text-2xl font-semibold tabular-nums">{metadata.text.count}</p>
                  </div>
                ) : null}
              </div>
            )}

            {/* IFC extra info */}
            {metadata.file_schema && (metadata.spaces?.count || metadata.building?.name) && (
              <div className="grid grid-cols-2 gap-3">
                {metadata.spaces?.count ? (
                  <div className="brick rounded-lg bg-card px-4 py-4 space-y-1.5">
                    <p className="text-xs text-muted-foreground">{m.spaces}</p>
                    <p className="text-2xl font-semibold tabular-nums">{metadata.spaces.count}</p>
                  </div>
                ) : null}
                {metadata.building?.name ? (
                  <div className="brick rounded-lg bg-card px-4 py-4 space-y-1.5">
                    <p className="text-xs text-muted-foreground">{m.buildingName}</p>
                    <p className="text-base font-semibold truncate">{metadata.building.name}</p>
                  </div>
                ) : null}
              </div>
            )}

            {/* Error detail */}
            {metadata.error && (
              <div className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3">
                <div className="flex items-center gap-2 mb-1.5">
                  <AlertCircle className="h-4 w-4 text-destructive shrink-0" />
                  <p className="text-sm font-medium">{m.processingError}</p>
                </div>
                <p className="text-sm text-muted-foreground">{metadata.error}</p>
                {metadata.message && (
                  <p className="text-xs text-muted-foreground mt-1">{metadata.message}</p>
                )}
              </div>
            )}
          </TabsContent>

          {/* Building Tab */}
          <TabsContent value="building" className="space-y-4">
            {metadata.building && (
              <div className="space-y-4">
                <CollapsibleSection
                  title={m.buildingInformation}
                  icon={<Building2 className="h-5 w-5" />}
                  defaultOpen={true}
                >
                  <DataGrid data={metadata.building} />
                </CollapsibleSection>

                {metadata.elements && Object.keys(metadata.elements).length > 0 && (
                  <CollapsibleSection
                    title={m.buildingElements}
                    icon={<Box className="h-5 w-5" />}
                    badge={Object.keys(metadata.elements).length}
                    defaultOpen={true}
                  >
                    <DataGrid data={metadata.elements} />
                  </CollapsibleSection>
                )}

                {metadata.systems && Object.keys(metadata.systems).length > 0 && (
                  <CollapsibleSection
                    title={m.buildingSystems}
                    icon={<Layers className="h-5 w-5" />}
                    badge={Object.keys(metadata.systems).length}
                  >
                    <DataGrid data={metadata.systems} />
                  </CollapsibleSection>
                )}
              </div>
            )}

            {/* DXF/DWG Layers */}
            {metadata.layers?.layers && metadata.layers.layers.length > 0 && (
              <CollapsibleSection
                title={m.drawingLayers}
                icon={<Layers className="h-5 w-5" />}
                badge={metadata.layers.count}
                defaultOpen={true}
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                  {metadata.layers.layers.slice(0, 18).map((layer: any, idx: number) => {
                    const hex = layerColor(layer)
                    const colorName = aciToName(layer.color, m)
                    const isDark = layer.color === 7 || layer.color == null
                    return (
                      <div key={idx} className="flex items-center gap-3 px-3 py-2.5 rounded-lg border bg-muted/20 hover:bg-muted/40 transition-colors">
                        {/* Color swatch */}
                        <div
                          className="w-8 h-8 rounded-md border border-white/10 shrink-0 shadow-inner"
                          style={{ backgroundColor: hex, boxShadow: isDark ? '0 0 0 1px rgba(255,255,255,0.15) inset' : undefined }}
                          title={`ACI ${layer.color} — ${colorName}`}
                        />
                        <div className="min-w-0 flex-1">
                          <p className="text-sm font-medium truncate leading-none">{layer.name}</p>
                          <div className="flex items-center gap-1.5 mt-1">
                            <span className="text-[10px] text-muted-foreground">{colorName}</span>
                            {layer.linetype && layer.linetype !== 'Continuous' && layer.linetype !== 'CONTINUOUS' && (
                              <Badge variant="outline" className="text-[10px] px-1 py-0 h-4">{layer.linetype}</Badge>
                            )}
                          </div>
                        </div>
                      </div>
                    )
                  })}
                </div>
                {metadata.layers.layers.length > 18 && (
                  <p className="text-xs text-muted-foreground text-center mt-2 py-2 bg-muted/30 rounded">
                    {m.moreLayers(metadata.layers.layers.length - 18)}
                  </p>
                )}
              </CollapsibleSection>
            )}

            {/* Rooms Section */}
            {metadata.rooms?.rooms && metadata.rooms.rooms.length > 0 && (
              <CollapsibleSection
                title={m.roomsAndSpaces}
                icon={<Sofa className="h-5 w-5" />}
                badge={metadata.rooms.count}
                defaultOpen={true}
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                  {metadata.rooms.rooms.map((room: any, idx: number) => {
                    const layerObj = metadata.layers?.layers?.find((l: any) => l.name === room.layer)
                    const swatchHex = layerObj ? layerColor(layerObj) : null
                    return (
                      <div key={idx} className="flex items-start gap-3 p-3 rounded-lg border bg-muted/20 hover:bg-muted/40 transition-colors">
                        {swatchHex && (
                          <div
                            className="w-2.5 self-stretch rounded-[3px] shrink-0"
                            style={{ backgroundColor: swatchHex }}
                            title={room.layer}
                          />
                        )}
                        <div className="min-w-0 flex-1">
                          <p className="text-sm font-semibold leading-tight truncate">{room.name}</p>
                          <div className="flex flex-wrap gap-1 mt-1.5">
                            {room.floor_covering && (
                              <Badge variant="secondary" className="text-[10px] px-1.5 py-0 h-4">
                                {room.floor_covering}
                              </Badge>
                            )}
                            {room.height_m && (
                              <Badge variant="outline" className="text-[10px] px-1.5 py-0 h-4">
                                h = {room.height_m} m
                              </Badge>
                            )}
                            {room.floor_code && (
                              <span className="text-[10px] text-muted-foreground font-mono">{room.floor_code}</span>
                            )}
                          </div>
                          {room.layer && !swatchHex && (
                            <p className="text-[10px] text-muted-foreground mt-0.5 truncate">{room.layer}</p>
                          )}
                        </div>
                      </div>
                    )
                  })}
                </div>
              </CollapsibleSection>
            )}

            {/* Fire Safety Elements */}
            {metadata.fire_elements?.items && metadata.fire_elements.items.length > 0 && (() => {
              // Group items by simplified layer name (strip pen-number suffix for zone grouping)
              const simplifyLayer = (layer: string) =>
                (layer || '—').replace(/_Pen_No__\d+$/i, '').replace(/_pen_no_\d+$/i, '')
              const items: any[] = [...metadata.fire_elements.items]
              // Sort: by layer-group, then by element_type risk order
              const typeOrder: Record<string, number> = {
                wall: 1, floor_slab: 2, stair: 3, door: 4,
                smoke_ventilation: 5, insulation: 6, general: 7,
              }
              items.sort((a, b) => {
                const la = simplifyLayer(a.layer), lb = simplifyLayer(b.layer)
                if (la !== lb) return la.localeCompare(lb)
                return (typeOrder[a.element_type] ?? 8) - (typeOrder[b.element_type] ?? 8)
              })
              // Build ordered group list
              const groups: { label: string; items: any[] }[] = []
              for (const el of items) {
                const label = simplifyLayer(el.layer)
                const last = groups[groups.length - 1]
                if (last?.label === label) last.items.push(el)
                else groups.push({ label, items: [el] })
              }
              return (
                <CollapsibleSection
                  title={m.fireSafetySpecs}
                  icon={<Flame className="h-5 w-5 text-destructive" />}
                  badge={metadata.fire_elements.count}
                  defaultOpen={true}
                >
                  <div className="space-y-4">
                    {groups.map((group) => {
                      const groupLayerObj = metadata.layers?.layers?.find((l: any) =>
                        simplifyLayer(l.name) === group.label || l.name === group.label
                      )
                      const groupHex = groupLayerObj ? layerColor(groupLayerObj) : '#888888'
                      return (
                        <div key={group.label}>
                          {/* Group header */}
                          <div className="flex items-center gap-2 mb-1.5 pb-1 border-b">
                            <div
                              className="w-2.5 h-2.5 rounded-sm shrink-0"
                              style={{ backgroundColor: groupHex }}
                            />
                            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">{group.label}</span>
                          </div>
                          {/* Compact row list */}
                          <div className="divide-y divide-border/50">
                            {group.items.map((el: any, idx: number) => {
                              const layerObj = metadata.layers?.layers?.find((l: any) => l.name === el.layer)
                              const hex = layerObj ? layerColor(layerObj) : groupHex
                              return (
                                <div key={idx} className="flex items-center gap-2 py-1.5 hover:bg-muted/30 px-1 rounded transition-colors">
                                  {/* swatch */}
                                  <div
                                    className="w-3 h-3 rounded-sm shrink-0 border border-white/10"
                                    style={{ backgroundColor: hex }}
                                    title={el.layer}
                                  />
                                  {/* type */}
                                  <Badge variant="outline" className="capitalize text-[10px] px-1.5 h-4 shrink-0">
                                    {label(m.fireElementTypes, el.element_type || 'general')}
                                  </Badge>
                                  {/* ratings */}
                                  {el.rating && (
                                    <Badge className="bg-destructive/10 text-destructive font-mono text-[10px] px-1.5 h-4 shrink-0">
                                      {el.rating}
                                    </Badge>
                                  )}
                                  {/* text */}
                                  <span className="text-xs text-muted-foreground truncate flex-1" title={el.text}>
                                    {el.text}
                                  </span>
                                </div>
                              )
                            })}
                          </div>
                        </div>
                      )
                    })}
                  </div>
                  <p className="text-[11px] text-muted-foreground mt-3">
                    {m.fireLegend}
                  </p>
                </CollapsibleSection>
              )
            })()}


            {/* Evacuation Data */}
            {metadata.evacuation && metadata.evacuation.length > 0 && (
              <CollapsibleSection
                title={m.evacuationData}
                icon={<Navigation className="h-5 w-5 text-plate-deep dark:text-plate" />}
                badge={metadata.evacuation.length}
                defaultOpen={true}
              >
                <div className="space-y-2">
                  {metadata.evacuation.map((ev: any, idx: number) => (
                    <div key={idx} className="flex items-center justify-between p-3 border rounded-lg bg-plate/10 ">
                      <div>
                        <p className={`text-sm font-medium ${m.evacuationTypes[ev.type] ? '' : 'capitalize'}`}>{m.evacuationTypes[ev.type] ?? ev.type?.replace(/_/g, ' ')}</p>
                        <p className="text-xs text-muted-foreground">{ev.text}</p>
                      </div>
                      <Badge className="bg-plate/10 text-plate-deep dark:text-plate text-base px-3">
                        {ev.value} {ev.unit}
                      </Badge>
                    </div>
                  ))}
                </div>
              </CollapsibleSection>
            )}

            {!metadata.building && !metadata.layers && !metadata.rooms?.count && !metadata.fire_elements?.count && (
              <Card>
                <CardContent className="py-8 text-center text-muted-foreground">
                  {m.noBuildingInfo}
                </CardContent>
              </Card>
            )}
          </TabsContent>

          {/* Geometry Tab */}
          <TabsContent value="geometry" className="space-y-4">
            <Card className="bg-secondary/50 [--lip-color:var(--tan-deep)]">
              <CardContent className="pt-6">
                <div className="flex items-start gap-3">
                  <Info className="h-5 w-5 text-primary flex-shrink-0 mt-0.5" />
                  <div>
                    <h3 className="font-semibold text-sm mb-1">{m.geometryIntroTitle}</h3>
                    <p className="text-sm text-muted-foreground">
                      {rich(m.geometryIntro)}
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>

            {metadata.entities && (
              <CollapsibleSection
                title={m.entityCount}
                icon={<Ruler className="h-5 w-5" />}
                badge={metadata.entities.total}
                defaultOpen={false}
              >
                <div className="mb-3 p-3 bg-muted/50 rounded-lg">
                  <p className="text-xs text-muted-foreground">
                    {rich(m.entitiesExplained)}
                  </p>
                  <ul className="text-xs text-muted-foreground mt-2 space-y-1 ml-4">
                    {m.entityTypes.map((line, i) => (
                      <li key={i}>• {rich(line)}</li>
                    ))}
                  </ul>
                </div>
                <DataGrid data={metadata.entities} />
              </CollapsibleSection>
            )}

            {metadata.dimensions && (
              <CollapsibleSection
                title={m.dimensions}
                icon={<Ruler className="h-5 w-5" />}
                badge={metadata.dimensions.count}
              >
                <div className="mb-3 p-3 bg-muted/50 rounded-lg">
                  <p className="text-xs text-muted-foreground">
                    {rich(m.dimensionsExplained)}
                  </p>
                </div>
                <DataGrid data={metadata.dimensions} />
              </CollapsibleSection>
            )}

            {metadata.quantities && (
              <CollapsibleSection
                title={m.quantities}
                icon={<Calculator className="h-5 w-5" />}
              >
                <div className="mb-3 p-3 bg-muted/50 rounded-lg">
                  <p className="text-xs text-muted-foreground">
                    {rich(m.quantitiesExplained)}
                  </p>
                </div>
                <DataGrid data={metadata.quantities} />
              </CollapsibleSection>
            )}

            {metadata.storeys && (
              <CollapsibleSection
                title={m.storeysFloors}
                icon={<Building2 className="h-5 w-5" />}
                badge={metadata.storeys.count}
              >
                <div className="mb-3 p-3 bg-muted/50 rounded-lg">
                  <p className="text-xs text-muted-foreground">
                    {rich(m.storeysExplained)}
                  </p>
                </div>
                <DataGrid data={metadata.storeys} />
              </CollapsibleSection>
            )}

            {metadata.spaces && (
              <CollapsibleSection
                title={m.spaces}
                icon={<Box className="h-5 w-5" />}
                badge={metadata.spaces.count}
              >
                <DataGrid data={metadata.spaces} />
              </CollapsibleSection>
            )}

            {/* Structural Elements (from APS data) */}
            {metadata.structural_elements && (
              <CollapsibleSection
                title={m.structuralElements}
                icon={<Building2 className="h-5 w-5" />}
                defaultOpen={false}
              >
                <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-4">
                  {metadata.structural_elements.beams > 0 && (
                    <div className="p-4 border rounded-lg bg-card text-center">
                      <p className="text-2xl font-bold">{metadata.structural_elements.beams}</p>
                      <p className="text-xs text-muted-foreground">{m.beams}</p>
                    </div>
                  )}
                  {metadata.structural_elements.slabs > 0 && (
                    <div className="p-4 border rounded-lg bg-card text-center">
                      <p className="text-2xl font-bold">{metadata.structural_elements.slabs}</p>
                      <p className="text-xs text-muted-foreground">{m.slabs}</p>
                    </div>
                  )}
                  {metadata.structural_elements.structural_layers?.length > 0 && (
                    <div className="p-4 border rounded-lg bg-card text-center">
                      <p className="text-2xl font-bold">{metadata.structural_elements.structural_layers.length}</p>
                      <p className="text-xs text-muted-foreground">{m.structuralLayers}</p>
                    </div>
                  )}
                </div>
                {metadata.structural_elements.structural_layers?.length > 0 && (
                  <div>
                    <p className="text-xs font-semibold text-muted-foreground mb-2">{m.structuralLayersHeading}</p>
                    <div className="flex flex-wrap gap-1">
                      {metadata.structural_elements.structural_layers.map((l: string, i: number) => (
                        <code key={i} className="text-xs bg-muted px-2 py-0.5 rounded">{l}</code>
                      ))}
                    </div>
                  </div>
                )}
              </CollapsibleSection>
            )}

            {/* Text Annotations */}
            {metadata.text_annotations?.items && metadata.text_annotations.items.length > 0 && (
              <CollapsibleSection
                title={m.textAnnotations}
                icon={<Type className="h-5 w-5" />}
                badge={metadata.text_annotations.count}
                defaultOpen={false}
              >
                <div className="mb-3 p-3 bg-muted/50 rounded-lg">
                  <p className="text-xs text-muted-foreground">
                    {m.textAnnotationsExplained}
                  </p>
                </div>
                <div className="space-y-2 max-h-[400px] overflow-y-auto">
                  {metadata.text_annotations.items.map((ann: any, idx: number) => (
                    <div key={idx} className="p-3 border rounded-lg hover:bg-muted/50 transition-colors">
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-sm flex-1">{ann.text}</p>
                        <code className="text-xs bg-muted px-1 rounded shrink-0">{ann.layer || '—'}</code>
                      </div>
                      {ann.text_height_mm && (
                        <p className="text-xs text-muted-foreground mt-1">h={ann.text_height_mm}</p>
                      )}
                    </div>
                  ))}
                </div>
              </CollapsibleSection>
            )}

            {!metadata.entities && !metadata.quantities && !metadata.storeys && !metadata.structural_elements && (
              <Card>
                <CardContent className="py-8 text-center text-muted-foreground">
                  {m.noGeometryInfo}
                </CardContent>
              </Card>
            )}
          </TabsContent>

          {/* Parsing Report Tab */}
          <TabsContent value="parsing" className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <FileText className="h-5 w-5" />
                  {m.parsingReport}
                </CardTitle>
                <CardDescription>
                  {m.parsingReportDescription(selectedFile?.filename ?? '')}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                {/* Status Overview */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div className={`p-4 border rounded-lg ${
                    metadata.processing_status === 'completed' ? 'bg-success/10 border-success/40 ' :
                    metadata.processing_status === 'partial' ? 'bg-warning/10 border-warning/40 ' :
                    metadata.processing_status === 'failed' ? 'bg-destructive/10 border-destructive/40 ' :
                    'bg-muted '
                  }`}>
                    <div className="flex items-center gap-2 mb-2">
                      {metadata.processing_status === 'completed' && <CheckCircle2 className="h-5 w-5 text-success " />}
                      {metadata.processing_status === 'partial' && <AlertCircle className="h-5 w-5 text-warning " />}
                      {metadata.processing_status === 'failed' && <AlertCircle className="h-5 w-5 text-destructive " />}
                      <span className="font-semibold text-foreground">{m.status}</span>
                    </div>
                    <Badge 
                      variant={metadata.processing_status === 'completed' ? 'default' : 'secondary'}
                      className="text-base px-3 py-1"
                    >
                      {metadata.processing_status ? label(m.processingStatus, metadata.processing_status) : c.states.unknown}
                    </Badge>
                  </div>

                  <div className="p-4 border rounded-lg bg-card">
                    <div className="flex items-center gap-2 mb-2">
                      <FileText className="h-5 w-5 text-muted-foreground" />
                      <span className="font-semibold text-foreground">{m.format}</span>
                    </div>
                    <p className="text-lg font-bold text-foreground uppercase">
                      {metadata.source_format || metadata.file_type || c.states.unknown}
                    </p>
                  </div>

                  <div className="p-4 border rounded-lg bg-card">
                    <div className="flex items-center gap-2 mb-2">
                      <Type className="h-5 w-5 text-muted-foreground" />
                      <span className="font-semibold text-foreground">{m.textExtracted}</span>
                    </div>
                    <p className="text-lg font-bold text-foreground">
                      {metadata.text_annotations?.count || 
                       metadata.text?.count || 
                       (metadata.raw_text_content ? c.states.yes : c.states.no)}
                    </p>
                  </div>
                </div>

                {/* Processing Details */}
                <div className="space-y-3">
                  <h3 className="font-semibold">{m.processingDetails}</h3>
                  <div className="space-y-2">
                    {metadata.processing_started_at && (
                      <DataRow label={m.startedAt} value={fmt.dateTime(metadata.processing_started_at)} />
                    )}
                    {metadata.processing_completed_at && (
                      <DataRow label={m.completedAt} value={fmt.dateTime(metadata.processing_completed_at)} />
                    )}
                    {metadata.text_extraction_method && (
                      <DataRow label={m.extractionMethod} value={metadata.text_extraction_method} />
                    )}
                    {metadata.dxf_version && (
                      <DataRow label={m.dxfVersion} value={metadata.dxf_version} />
                    )}
                  </div>
                </div>

                {/* Errors and Warnings */}
                {(metadata.error || metadata.recovery_error || metadata.message) && (
                  <div className="space-y-3">
                    <h3 className="font-semibold">{m.messagesHeading}</h3>
                    
                    {metadata.message && (
                      <div className="p-4 bg-info/10 border border-info/40 rounded-lg">
                        <div className="flex items-start gap-2">
                          <Info className="h-5 w-5 text-info flex-shrink-0 mt-0.5" />
                          <div>
                            <p className="font-medium text-info">{m.information}</p>
                            <p className="text-sm text-info mt-1">{metadata.message}</p>
                          </div>
                        </div>
                      </div>
                    )}

                    {metadata.error && (
                      <div className="p-4 bg-destructive/10 border border-destructive/40 rounded-lg">
                        <div className="flex items-start gap-2">
                          <AlertCircle className="h-5 w-5 text-destructive flex-shrink-0 mt-0.5" />
                          <div>
                            <p className="font-medium text-destructive">{m.parsingError}</p>
                            <p className="text-sm text-destructive mt-1 font-mono break-all">{metadata.error}</p>
                          </div>
                        </div>
                      </div>
                    )}

                    {metadata.recovery_error && (
                      <div className="p-4 bg-plate/10 border border-plate/40 rounded-lg">
                        <div className="flex items-start gap-2">
                          <AlertCircle className="h-5 w-5 text-plate-deep dark:text-plate flex-shrink-0 mt-0.5" />
                          <div>
                            <p className="font-medium text-plate-deep dark:text-plate">{m.recoveryFailed}</p>
                            <p className="text-sm text-plate-deep dark:text-plate mt-1 font-mono break-all">{metadata.recovery_error}</p>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Extracted Content Summary */}
                {metadata.raw_text_content && (
                  <div className="space-y-3">
                    <h3 className="font-semibold">{m.extractedText}</h3>
                    <div className="p-4 bg-muted rounded-lg">
                      <pre className="text-xs font-mono overflow-auto max-h-[200px] whitespace-pre-wrap">
                        {metadata.raw_text_content}
                      </pre>
                    </div>
                  </div>
                )}

                {/* Parsing Log */}
                {metadata.parsing_log && metadata.parsing_log.length > 0 && (
                  <div className="space-y-3">
                    <h3 className="font-semibold">{m.parsingLog}</h3>
                    <div className="p-4 bg-brown text-brown-foreground rounded-md overflow-auto max-h-[400px]">
                      <div className="space-y-1 font-mono text-xs">
                        {metadata.parsing_log.map((log: string, index: number) => (
                          <div key={index} className={`${
                            log.includes('ERROR') ? 'text-destructive' :
                            log.includes('failed') && !log.includes('Recovery') ? 'text-plate-deep dark:text-plate' :
                            log.includes('successful') || log.includes('complete') ? 'text-success' :
                            log.includes('Attempting') ? 'text-info' :
                            'text-muted-foreground'
                          }`}>
                            <span className="text-muted-foreground mr-2">[{String(index + 1).padStart(2, '0')}]</span>
                            {log}
                          </div>
                        ))}
                      </div>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {m.parsingLogNote}
                    </p>
                  </div>
                )}

                {/* Recommendations */}
                {metadata.processing_status !== 'completed' && (
                  <div className="p-4 bg-info/10 border border-info/40 rounded-lg">
                    <div className="flex items-start gap-2">
                      <Info className="h-5 w-5 text-info flex-shrink-0 mt-0.5" />
                      <div>
                        <p className="font-medium text-info">{m.mtextTitle}</p>
                        <div className="text-sm text-info mt-2 space-y-2">
                          <p>
                            {rich(m.mtextBody)}
                          </p>
                          <p className="font-medium mt-3">{m.solutions}</p>
                          <ul className="list-disc list-inside space-y-1 ml-2">
                            {metadata.processing_status === 'partial' && (
                              <>
                                {m.partialSolutions.map((line, i) => (
                                  <li key={i}>{rich(line)}</li>
                                ))}
                              </>
                            )}
                            {metadata.processing_status === 'failed' && (
                              <>
                                {m.failedSolutions.map((line, i) => (
                                  <li key={i}>{rich(line)}</li>
                                ))}
                              </>
                            )}
                          </ul>
                          <p className="mt-3 text-xs italic">
                            {rich(m.technicalNote)}
                          </p>
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Raw Data Tab */}
          <TabsContent value="raw" className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle>{m.rawCadMetadata}</CardTitle>
                <CardDescription>
                  {m.rawCadDescription(selectedFile?.filename ?? '')}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <LazyJsonViewer data={metadata} />
              </CardContent>
            </Card>
          </TabsContent>

          {/* APS Raw Response Tab */}
          <TabsContent value="aps-raw" className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle>{m.apsTitle}</CardTitle>
                <CardDescription>
                  {m.apsDescription}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {metadata?.aps_raw_responses?.available ? (
                  <div className="space-y-4">
                    <div className="p-4 bg-info/10 border border-info/40 rounded-lg">
                      <div className="flex items-start gap-3">
                        <Info className="h-5 w-5 text-info mt-0.5" />
                        <div>
                          <p className="font-semibold text-info mb-1">
                            {m.apsAvailableTitle}
                          </p>
                          <p className="text-sm text-info ">
                            {m.apsAvailableBody(metadata.aps_raw_responses.response_count)}
                          </p>
                          {metadata.aps_raw_responses.responses && (
                            <p className="text-sm text-info mt-2">
                              {rich(m.totalObjects(fmt.number(
                                metadata.aps_raw_responses.responses.reduce((sum: number, resp: any) => {
                                  return sum + (resp.object_count || 0)
                                }, 0)
                              )))}
                            </p>
                          )}
                        </div>
                      </div>
                    </div>
                    <div className="flex flex-col items-center justify-center py-12 space-y-4">
                      <FileText className="h-16 w-16 text-primary" />
                      <div className="text-center space-y-2">
                        <p className="font-semibold text-lg">{m.downloadApsTitle}</p>
                        <p className="text-sm text-muted-foreground max-w-md">
                          {m.downloadApsBody}
                        </p>
                      </div>
                      <Button
                        size="lg"
                        onClick={async () => {
                          if (!selectedFile?.id) return
                          try {
                            const filename = `${selectedFile.filename}_aps_raw.json`
                            await api.downloadFile(`/files/${selectedFile.id}/aps-raw-download`, filename)
                          } catch (error) {
                            console.error('Download failed:', error)
                          }
                        }}
                      >
                        <FileText className="h-4 w-4 mr-2" />
                        {m.downloadApsButton}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="flex flex-col items-center justify-center py-12">
                    <AlertCircle className="h-12 w-12 text-warning mb-4" />
                    <p className="text-muted-foreground text-center">
                      {m.apsUnavailableTitle}<br />
                      {m.apsUnavailableHint}
                    </p>
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      )}
    </div>
  )
}
