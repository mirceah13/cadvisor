'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Map as MapIcon, Maximize, Minus, Plus } from 'lucide-react'
import { apiClient } from '@/lib/api-client'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useFormat, useMessages } from '@/lib/i18n'
import { messages } from './drawing-view.messages'

interface Pin {
  finding_id: string
  points: [number, number][]
  more: number
  routes?: [number, number][][]
}

interface Measured {
  rooms: number
  floor_area_m2: number | null
  built_area_m2: number | null
  ways_out: number
  exits: [number, number][]
  rooms_unreached: number
  longest: { room: string | null; length_m: number; route: [number, number][] } | null
}

interface DrawingData {
  drawings: { file_id: string; name: string }[]
  file_id: string | null
  aspect: number | null
  pins: Pin[]
  reason: string | null
  measured?: Measured | null
}

export interface DrawingFinding {
  id: string
  severity: string
  title: string
}

const MIN_ZOOM = 1
const MAX_ZOOM = 10
const HEIGHT = 520

const pinColor = (severity: string) =>
  severity === 'critical'
    ? 'bg-destructive text-destructive-foreground'
    : severity === 'warning'
      ? 'bg-chart-5 text-plate-foreground'
      : 'bg-info text-white'

/**
 * The plan with a numbered pin where each finding sits. Pins carry the
 * finding's number in the list below; findings about the whole building, or
 * about something that is missing, have no place and get no pin.
 */
export function DrawingView({
  submissionId,
  runId,
  findings,
  selectedId,
  focusRequest,
  onSelect,
  onPlaced,
}: {
  submissionId: string
  runId?: string
  findings: DrawingFinding[]
  selectedId: string | null
  /** Changes when the list asks to see a finding on the plan. */
  focusRequest: number
  onSelect: (findingId: string) => void
  onPlaced: (findingIds: string[]) => void
}) {
  const m = useMessages(messages)
  const [data, setData] = useState<DrawingData | null>(null)
  const [fileId, setFileId] = useState<string | null>(null)
  const [imageUrl, setImageUrl] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)
  const [showRoute, setShowRoute] = useState(true)
  const fmt = useFormat()
  const [box, setBox] = useState({ width: 0, height: HEIGHT })
  const [view, setView] = useState({ zoom: 1, x: 0, y: 0 })
  const frame = useRef<HTMLDivElement>(null)
  const card = useRef<HTMLDivElement>(null)
  const drag = useRef<{ x: number; y: number; left: number; top: number; moved: boolean } | null>(null)
  const onPlacedRef = useRef(onPlaced)
  onPlacedRef.current = onPlaced

  // Which drawings there are, and the pins of this run on the chosen one.
  useEffect(() => {
    let alive = true
    const qs = new URLSearchParams({ submission_id: submissionId })
    if (runId) qs.set('analysis_run_id', runId)
    if (fileId) qs.set('file_id', fileId)
    setFailed(false)
    apiClient
      .get<DrawingData>(`/drawings?${qs.toString()}`)
      .then((d) => {
        if (!alive) return
        setData(d)
        onPlacedRef.current((d.pins || []).map((p) => p.finding_id))
      })
      .catch(() => alive && setFailed(true))
    return () => {
      alive = false
    }
  }, [submissionId, runId, fileId])

  // The plan itself, fetched with the session like every other file.
  const shownFile = data?.file_id ?? null
  useEffect(() => {
    if (!shownFile) return
    let alive = true
    let url: string | null = null
    setImageUrl(null)
    apiClient
      .get<Blob>(`/drawings/${shownFile}/image`, { responseType: 'blob' })
      .then((blob) => {
        if (!alive) return
        url = URL.createObjectURL(new Blob([blob], { type: 'image/svg+xml' }))
        setImageUrl(url)
      })
      .catch(() => alive && setFailed(true))
    return () => {
      alive = false
      if (url) URL.revokeObjectURL(url)
    }
  }, [shownFile])

  useEffect(() => {
    const el = frame.current
    if (!el) return
    const measure = () => setBox({ width: el.clientWidth, height: el.clientHeight })
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [data?.file_id])

  // Size of the plan at zoom 1: it fits the frame whole.
  const aspect = data?.aspect || 1
  const base = useMemo(() => {
    const width = Math.min(box.width, box.height * aspect)
    return { width, height: width / aspect }
  }, [box, aspect])

  const clamp = useCallback(
    (zoom: number, x: number, y: number) => {
      const w = base.width * zoom
      const h = base.height * zoom
      const fit = (size: number, room: number, at: number) =>
        size <= room ? (room - size) / 2 : Math.min(0, Math.max(room - size, at))
      return { zoom, x: fit(w, box.width, x), y: fit(h, box.height, y) }
    },
    [base, box],
  )

  useEffect(() => {
    setView((v) => clamp(v.zoom, v.x, v.y))
  }, [clamp])

  const zoomAt = useCallback(
    (factor: number, cx?: number, cy?: number) => {
      setView((v) => {
        const zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.zoom * factor))
        const px = cx ?? box.width / 2
        const py = cy ?? box.height / 2
        const k = zoom / v.zoom
        return clamp(zoom, px - (px - v.x) * k, py - (py - v.y) * k)
      })
    },
    [box, clamp],
  )

  // Pinch, or the wheel with Ctrl or Cmd held, zooms; a plain wheel scrolls the page.
  useEffect(() => {
    const el = frame.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return
      e.preventDefault()
      const rect = el.getBoundingClientRect()
      zoomAt(Math.exp(-e.deltaY * 0.01), e.clientX - rect.left, e.clientY - rect.top)
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [zoomAt, data?.file_id])

  const pinsByFinding = useMemo(() => {
    const map = new Map<string, Pin>()
    for (const pin of data?.pins || []) map.set(pin.finding_id, pin)
    return map
  }, [data])

  // The list asked for a finding: bring its first pin to the middle, closer in.
  useEffect(() => {
    if (!focusRequest || !selectedId) return
    const pin = pinsByFinding.get(selectedId)
    if (!pin || !base.width) return
    const [u, v] = pin.points[0]
    setView((current) => {
      const zoom = Math.max(current.zoom, 3)
      return clamp(zoom, box.width / 2 - u * base.width * zoom, box.height / 2 - v * base.height * zoom)
    })
    card.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusRequest])

  if (failed || !data) {
    return failed ? null : <Skeleton className="h-40 w-full" />
  }

  const measured = data.measured ?? null
  const selectedRoutes = (selectedId && pinsByFinding.get(selectedId)?.routes) || []

  const placed = findings.filter((f) => pinsByFinding.has(f.id)).length
  const numbered = findings.map((f, i) => ({ ...f, n: i + 1 })).filter((f) => pinsByFinding.has(f.id))

  return (
    <Card className="border-2" ref={card}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <MapIcon className="h-4 w-4 text-muted-foreground" />
          <CardTitle className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            {m.title}
          </CardTitle>
          {data.file_id && (
            <span className="text-xs text-muted-foreground">
              {m.placed(placed, findings.length)}
            </span>
          )}
          <div className="flex-1" />
          {data.drawings.length > 1 &&
            data.drawings.map((d) => (
              <Button
                key={d.file_id}
                size="sm"
                variant={d.file_id === data.file_id ? 'default' : 'outline'}
                className="h-7 max-w-[14rem] truncate text-xs"
                onClick={() => {
                  setFileId(d.file_id)
                  setView({ zoom: 1, x: 0, y: 0 })
                }}
              >
                {d.name}
              </Button>
            ))}
        </div>
      </CardHeader>
      <CardContent className="pt-0">
        {!data.file_id ? (
          <p className="text-xs text-muted-foreground">{data.reason}</p>
        ) : (
          <>
            <div
              ref={frame}
              className="relative touch-none select-none overflow-hidden rounded-md border bg-white"
              style={{ height: HEIGHT, cursor: drag.current ? 'grabbing' : 'grab' }}
              onPointerDown={(e) => {
                if ((e.target as HTMLElement).closest('button')) return
                e.currentTarget.setPointerCapture(e.pointerId)
                drag.current = { x: e.clientX, y: e.clientY, left: view.x, top: view.y, moved: false }
              }}
              onPointerMove={(e) => {
                const d = drag.current
                if (!d) return
                d.moved = true
                setView((v) => clamp(v.zoom, d.left + e.clientX - d.x, d.top + e.clientY - d.y))
              }}
              onPointerUp={() => (drag.current = null)}
              onPointerCancel={() => (drag.current = null)}
              onDoubleClick={(e) => {
                const rect = e.currentTarget.getBoundingClientRect()
                zoomAt(2, e.clientX - rect.left, e.clientY - rect.top)
              }}
            >
              {!imageUrl && <Skeleton className="absolute inset-0" />}
              <div
                className="absolute"
                style={{ left: view.x, top: view.y, width: base.width * view.zoom, height: base.height * view.zoom }}
              >
                {imageUrl && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={imageUrl} alt={m.planAlt} draggable={false} className="h-full w-full" />
                )}
                {imageUrl && (selectedRoutes.length > 0 || (showRoute && measured)) && (
                  <svg
                    className="pointer-events-none absolute inset-0 h-full w-full"
                    viewBox="0 0 1 1"
                    preserveAspectRatio="none"
                    aria-hidden
                  >
                    {showRoute && measured?.longest && (
                      <polyline
                        points={measured.longest.route.map(([u, v]) => `${u},${v}`).join(' ')}
                        fill="none"
                        stroke="#2563eb"
                        strokeWidth={3}
                        strokeDasharray="8 5"
                        strokeLinejoin="round"
                        vectorEffect="non-scaling-stroke"
                      />
                    )}
                    {selectedRoutes.map((route, i) => (
                      <polyline
                        key={i}
                        points={route.map(([u, v]) => `${u},${v}`).join(' ')}
                        fill="none"
                        stroke="#dc2626"
                        strokeWidth={3}
                        strokeLinejoin="round"
                        vectorEffect="non-scaling-stroke"
                      />
                    ))}
                  </svg>
                )}
                {imageUrl &&
                  showRoute &&
                  measured?.exits.map(([u, v], i) => (
                    <span
                      key={`exit-${i}`}
                      className="pointer-events-none absolute z-[5] h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-sm border-2 border-white bg-emerald-600 shadow"
                      style={{ left: `${u * 100}%`, top: `${v * 100}%` }}
                    />
                  ))}
                {imageUrl &&
                  numbered.map((f) =>
                    pinsByFinding.get(f.id)!.points.map(([u, v], i) => {
                      const selected = f.id === selectedId
                      return (
                        <button
                          key={`${f.id}-${i}`}
                          type="button"
                          title={f.title}
                          aria-label={m.pinLabel(f.n, f.title)}
                          onClick={() => onSelect(f.id)}
                          className={`absolute flex -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-2 border-white font-bold shadow-md transition-transform ${pinColor(f.severity)} ${
                            selected ? 'z-20 h-8 w-8 text-xs ring-4 ring-primary/60' : 'z-10 h-6 w-6 text-[10px] hover:scale-125'
                          }`}
                          style={{ left: `${u * 100}%`, top: `${v * 100}%` }}
                        >
                          {f.n}
                        </button>
                      )
                    }),
                  )}
              </div>
              <div className="absolute right-2 top-2 z-30 flex flex-col gap-1">
                <Button size="icon" variant="secondary" className="h-7 w-7" aria-label={m.zoomIn} onClick={() => zoomAt(1.6)}>
                  <Plus className="h-4 w-4" />
                </Button>
                <Button size="icon" variant="secondary" className="h-7 w-7" aria-label={m.zoomOut} onClick={() => zoomAt(1 / 1.6)}>
                  <Minus className="h-4 w-4" />
                </Button>
                <Button
                  size="icon"
                  variant="secondary"
                  className="h-7 w-7"
                  aria-label={m.showWholePlan}
                  onClick={() => setView(clamp(1, 0, 0))}
                >
                  <Maximize className="h-4 w-4" />
                </Button>
              </div>
            </div>
            {measured && (
              <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md border bg-muted/40 px-3 py-2 text-xs">
                <span className="font-medium">
                  {m.measured(measured.rooms, fmt.number(Math.round(measured.floor_area_m2 ?? 0)), measured.ways_out)}
                </span>
                {measured.longest && (
                  <span className="text-muted-foreground">
                    · {m.longest(fmt.number(measured.longest.length_m), measured.longest.room)}
                  </span>
                )}
                {measured.rooms_unreached > 0 && (
                  <span className="text-muted-foreground">· {m.unreached(measured.rooms_unreached)}</span>
                )}
                <div className="flex-1" />
                {measured.longest && (
                  <Button size="sm" variant="outline" className="h-6 text-[11px]" onClick={() => setShowRoute((v) => !v)}>
                    {showRoute ? m.hideRoute : m.showRoute}
                  </Button>
                )}
                <p className="basis-full text-[11px] leading-relaxed text-muted-foreground">{m.measuredHint}</p>
              </div>
            )}
            <p className="mt-2 text-[11px] leading-relaxed text-muted-foreground">
              {m.hint}
              {placed < findings.length && ` ${m.hintUnplaced}`}
            </p>
          </>
        )}
      </CardContent>
    </Card>
  )
}
