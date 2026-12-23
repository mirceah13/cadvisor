# CADVisor design system: Brickwork

An original toy-brick visual language for `apps/web`. Reference photo:
`docs/design-reference-lego.webp` (two tan bricks on an orange plate). No
third-party brick brand names, logos or artwork are used anywhere.

## Principles

- **Surfaces are moulded pieces.** Hard edges, a 5px radius, a 1px seam for a
  border, a darker lip underneath for thickness and a thin gloss line on top.
  No soft drop shadows, gradients or blur.
- **Tan on orange is the signature.** The nav is the orange plate and the
  current page is a tan brick seated on it. Dialogs, the auth card and the
  running-analysis card sit on an orange plate (`.on-plate`).
- **Studs are used sparingly:** logo, active nav item, dashboard stat bricks,
  toasts, the auth card, the landing stack, the loader. The page background is
  a faint embossed baseplate.
- **Motion is physical.** Pieces press down onto their lip on click, snap into
  place on mount, page content assembles in order, progress is a run of bricks.
  Everything is CSS and honours `prefers-reduced-motion`.

## Tokens (`apps/web/src/app/globals.css`, `tailwind.config.js`)

The original palette is kept (cream background, terracotta `--primary`
`#C96442`, warm neutrals, chart colours) and extended:

| Token | Use |
| --- | --- |
| `plate`, `plate-deep`, `plate-foreground` | Orange plate, its lip, text on it |
| `tan`, `tan-deep` | Tan bricks (`secondary`), their lip, studs |
| `brown`, `brown-foreground` | Dark brick, overlays, code blocks |
| `primary-deep`, `primary-lip` | Terracotta for text-bearing faces (AA with white) and its lip |
| `edge` | Lip under ivory pieces |
| `success`, `warning`, `info` | Status text and tints, theme-aware |

`text-primary` resolves to `--primary-text`, a terracotta that passes AA on
the page in each theme; `bg-primary` stays the brand value. Use `bg-chart-5`
(not `bg-warning`) for solid amber fills.

## Building blocks

| Class / component | What it is |
| --- | --- |
| `.brick` (+ `brick-thin`, `brick-thick`, `brick-flat`) | A piece. Face from `bg-*`, lip and border from `--lip-color`, thickness from `--lip` |
| `.brick-press` | Makes a brick pressable (hover lift, click press) |
| `.on-plate` | Seats a piece on the orange plate |
| `.studs` | Front-view studs on a positioned element (`--stud-count`, `--stud-inset`, `--stud-color`) |
| `.baseplate`, `.well` | Embossed stud texture; `.well` is the empty-state patch |
| `.slot`, `.field` | Recessed inputs; `.field` is for raw `<input>` |
| `.course` | The row of small bricks under page headers |
| `.brick-seams` | Seams inside a filled bar (progress, usage) |
| `.animate-snap`, `.assemble`, `.animate-pop`, `.animate-stack`, `.animate-fit` | Mount snap, staggered children, overlay pop, loader, skeleton pulse |
| `BrickLoader`, `AuthShell`, `PageHeader`, `Logo` | Shared components in `src/components` |

`components/ui/*` (button, card, badge, input, select, tabs, dialog, dropdown,
toast, progress, skeleton) are all built from these, so a page made only of
those primitives inherits the system. `Button` gains a `plate` variant and
`Badge` gains `success`, `warning`, `info` and `plate`.

## Conventions for new pages

- Wrap page content in `assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container`.
- Do not add `shadow-*` to cards (it replaces the lip) and avoid raw palette
  utilities such as `bg-blue-500`; use the tokens above.
- Dots and studs are round; everything else uses the small radius.

## 3D bricks (`apps/web/src/app/brick3d.css`, `components/landing/*`)

Real 3D, used on the landing page and in small doses inside the app. It is CSS
transforms on plain elements: no canvas, no library.

| Piece | What it is |
| --- | --- |
| `Stage`, `Piece` (`brick-scene.tsx`) | A camera plus an orange plate, and a cuboid made of three faces and studs. Footprints are in studs (30px), heights in px |
| `HeroScene`, `FormatsScene` | The building that assembles itself, and the row of file-format bricks |
| `Reveal`, `Tilt` (`motion.tsx`) | Entrance on scroll (`.l3d-rise` children, staggered by `--i`), and a piece that leans toward the pointer |
| `MiniScene`, `EmptyScene`, `LoaderScene` | In the app: the small build beside every `PageHeader` title, the scene in empty states (`.well`), and `BrickLoader` |
| `.l3d-slab`, `.l3d-rail` | Step slabs lying back in perspective, the moving stud rail |

Never animate `opacity` (or add `filter`, `overflow`, `clip-path`) on anything
between `.l3d-world` and a face: those properties flatten the 3D children. The
drop-in uses `visibility` for that reason.
