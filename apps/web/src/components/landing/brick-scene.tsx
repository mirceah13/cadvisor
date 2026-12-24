'use client'

import { CSSProperties, ReactNode, useEffect, useRef } from 'react'
import { useMessages } from '@/lib/i18n'
import { messages } from './brick-scene.messages'

/** One stud pitch, in px. Every footprint below is in studs; heights are in px. */
const U = 30
const BRICK = 36
const PLATE = 12

export const tones = {
  tan: 'hsl(var(--tan))',
  ivory: 'hsl(var(--card))',
  terracotta: 'hsl(var(--primary-deep))',
  brown: 'hsl(var(--brown))',
  orange: 'hsl(var(--plate))',
} as const

type Tone = keyof typeof tones

interface PieceProps {
  /** Position on the plate, in studs, from its far corner */
  x: number
  y: number
  /** Height above the plate, in px */
  z?: number
  /** Footprint in studs */
  w: number
  d: number
  h?: number
  tone: Tone
  /** Seconds before it drops in */
  delay?: number
  label?: ReactNode
  studs?: boolean
  /** Hovers above its seat instead of resting on it */
  float?: boolean
  /** Drops, rests and lifts away again, forever (loaders) */
  loop?: boolean
  className?: string
}

/**
 * A cuboid built from three visible faces (top, front, right) plus studs.
 * The scene is only ever seen from the front-right and above, so the other
 * three faces are never drawn.
 */
export function Piece({ x, y, z = 0, w, d, h = BRICK, tone, delay = 0, label, studs = true, float, loop, className = '' }: PieceProps) {
  const style = {
    left: x * U,
    top: y * U,
    width: w * U,
    height: d * U,
    transform: `translateZ(${z}px)`,
    '--c': tones[tone],
    '--h': `${h}px`,
  } as CSSProperties

  return (
    <div className={`l3d-pos ${className}`} style={style}>
      <div className={float ? 'l3d-float' : 'l3d-still'} style={{ animationDelay: `${delay + 0.9}s` }}>
        <div className={loop ? 'l3d-loop' : 'l3d-drop'} style={{ animationDelay: `${delay}s` }}>
          <div className="l3d-top" />
          <div className={`l3d-front l3d-on-${tone}`}>{label}</div>
          <div className="l3d-right" />
          {studs &&
            Array.from({ length: w * d }, (_, i) => (
              <i
                key={i}
                className="l3d-stud"
                style={{ left: (i % w) * U + U / 2, top: Math.floor(i / w) * U + U / 2 }}
              />
            ))}
        </div>
      </div>
    </div>
  )
}

interface StageProps {
  children: ReactNode
  /** Plate size in studs */
  cols: number
  rows: number
  className?: string
  /** Follow the pointer with a small tilt */
  interactive?: boolean
  label: string
}

/** The camera and the orange plate everything is built on. */
export function Stage({ children, cols, rows, className = '', interactive, label }: StageProps) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = ref.current
    if (!el || !interactive) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return

    let frame = 0
    const onMove = (e: PointerEvent) => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const r = el.getBoundingClientRect()
        const px = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) - 0.5
        const py = Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)) - 0.5
        el.style.setProperty('--tilt-z', `${(-px * 16).toFixed(2)}deg`)
        el.style.setProperty('--tilt-x', `${(-py * 9).toFixed(2)}deg`)
      })
    }
    const onLeave = () => {
      el.style.setProperty('--tilt-z', '0deg')
      el.style.setProperty('--tilt-x', '0deg')
    }
    // Listen on the section so the scene reacts before the pointer reaches it
    const zone = el.closest('section') ?? el
    zone.addEventListener('pointermove', onMove as EventListener)
    zone.addEventListener('pointerleave', onLeave)
    return () => {
      cancelAnimationFrame(frame)
      zone.removeEventListener('pointermove', onMove as EventListener)
      zone.removeEventListener('pointerleave', onLeave)
    }
  }, [interactive])

  return (
    <div
      ref={ref}
      className={`l3d-stage ${className}`}
      {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })}
    >
      <div className="l3d-world">
        <div className="l3d-sway">
          <div
            className="l3d-plate"
            style={{ width: cols * U, height: rows * U, left: (-cols * U) / 2, top: (-rows * U) / 2 }}
          >
            <div className="l3d-shadow" />
            <Piece x={0} y={0} z={-PLATE} w={cols} d={rows} h={PLATE} tone="orange" studs={false} className="l3d-base" />
            {children}
          </div>
        </div>
      </div>
    </div>
  )
}

/** The hero: a small building assembled course by course, then scanned. */
export function HeroScene() {
  const n = (s: string) => <span className="l3d-num">{s}</span>
  const m = useMessages(messages)
  return (
    <Stage cols={14} rows={14} interactive label={m.hero}>
      {/* course 1 */}
      <Piece x={3} y={4} w={4} d={4} tone="tan" delay={0.15} label={n('01')} />
      <Piece x={7} y={4} w={4} d={4} tone="ivory" delay={0.3} />
      {/* course 2 bridges the seam below */}
      <Piece x={4} y={4} z={BRICK} w={6} d={4} tone="terracotta" delay={0.6} label={n('02')} />
      {/* course 3 */}
      <Piece x={3} y={4} z={BRICK * 2} w={4} d={4} tone="brown" delay={0.9} label={n('03')} />
      <Piece x={8} y={4} z={BRICK * 2} w={2} d={4} tone="tan" delay={1.05} />
      {/* course 4 */}
      <Piece x={4} y={5} z={BRICK * 3} w={4} d={2} tone="ivory" delay={1.35} label={n('04')} />
      {/* the last piece hovers, about to be seated */}
      <Piece x={5} y={5} z={BRICK * 4} w={2} d={2} tone="terracotta" delay={1.7} float label={n('05')} />

      {/* loose pieces on the plate */}
      <Piece x={1} y={11} w={2} d={2} tone="tan" delay={1.9} />
      <Piece x={10} y={10} w={2} d={2} h={PLATE} tone="terracotta" delay={2.05} />
      <Piece x={11} y={12} w={2} d={1} tone="brown" delay={2.2} />
      <Piece x={12} y={1} w={1} d={1} tone="ivory" delay={2.3} />

      {/* the compliance pass: a frame that sweeps up and down the building */}
      <div className="l3d-scan" style={{ left: 2.5 * U, top: 3.5 * U, width: 9 * U, height: 5 * U }} />
    </Stage>
  )
}

/** A long plate with one labelled brick per file format. */
export function FormatsScene({ formats }: { formats: string[] }) {
  const palette: Tone[] = ['tan', 'terracotta', 'ivory', 'brown']
  const m = useMessages(messages)
  return (
    <Stage cols={formats.length * 5 + 1} rows={4} className="l3d-stage-strip" label={m.formats(formats.join(', '))}>
      {formats.map((f, i) => (
        <Piece
          key={f}
          x={1 + i * 5}
          y={1}
          w={4}
          d={2}
          h={44}
          tone={palette[i % palette.length]}
          delay={0.12 * i}
          float
          label={<span className="l3d-word">{f}</span>}
        />
      ))}
    </Stage>
  )
}

/* ---- Small scenes for the signed-in app ------------------------------------ */

const miniBuilds: Array<Array<Omit<PieceProps, 'delay'>>> = [
  [
    { x: 1, y: 2, w: 4, d: 2, tone: 'tan' },
    { x: 2, y: 2, z: BRICK, w: 2, d: 2, tone: 'terracotta' },
  ],
  [
    { x: 2, y: 1, w: 2, d: 4, tone: 'ivory' },
    { x: 2, y: 2, z: BRICK, w: 2, d: 2, tone: 'brown' },
  ],
  [
    { x: 1, y: 1, w: 4, d: 4, h: PLATE, tone: 'terracotta' },
    { x: 2, y: 2, z: PLATE, w: 2, d: 2, tone: 'tan' },
  ],
  [
    { x: 1, y: 3, w: 2, d: 2, tone: 'brown' },
    { x: 3, y: 1, w: 2, d: 2, tone: 'tan' },
    { x: 3, y: 1, z: BRICK, w: 2, d: 2, tone: 'ivory' },
  ],
]

/** A tiny build that sits beside a page title. The same title always gets the same build. */
export function MiniScene({ seed = '' }: { seed?: string }) {
  let hash = 0
  for (let i = 0; i < seed.length; i++) hash = (hash * 31 + seed.charCodeAt(i)) >>> 0
  const build = miniBuilds[hash % miniBuilds.length]
  return (
    <Stage cols={6} rows={6} className="l3d-stage-mini" label="">
      {build.map((p, i) => (
        <Piece key={i} {...p} delay={0.1 + i * 0.18} />
      ))}
    </Stage>
  )
}

/** For empty lists: a plate with a couple of loose pieces and one waiting to be placed. */
export function EmptyScene() {
  return (
    <Stage cols={8} rows={6} className="l3d-stage-empty" label="">
      <Piece x={1} y={2} w={2} d={2} tone="tan" delay={0.05} />
      <Piece x={5} y={4} w={2} d={1} tone="brown" delay={0.2} />
      <Piece x={3} y={2} w={2} d={2} tone="terracotta" delay={0.4} float />
    </Stage>
  )
}

/** Three pieces stacking over and over. */
export function LoaderScene({ size = 'md' }: { size?: 'sm' | 'md' | 'lg' }) {
  return (
    <Stage cols={4} rows={4} className={`l3d-stage-loader is-${size}`} label="">
      <Piece x={0} y={1} w={4} d={2} tone="tan" loop />
      <Piece x={1} y={1} z={BRICK} w={2} d={2} tone="terracotta" loop delay={0.22} />
      <Piece x={1} y={1} z={BRICK * 2} w={2} d={2} h={PLATE} tone="ivory" loop delay={0.44} />
    </Stage>
  )
}
