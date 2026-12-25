# Findings on the drawing

The Analysis tab shows the plan with a numbered pin where each finding sits.
A pin selects its finding in the list; "Show on the drawing" on a finding
moves the plan to its pin.

## How a finding gets a place

1. **The view of a drawing** (`app/grounding/dxf_view.py`) is built once from
   the DXF and kept next to the file in storage:
   - the plan as an SVG image, in the drawing's own colours on white;
   - an index of what is where: every text, every door and window tag, every
     stair, each with its position as a fraction of the image.
2. **What a finding refers to** is saved with it as marks:
   - a model finding points at the facts it cites. A door, window, stair or
     room fact carries its mark (`{"door": "Ui4"}`); an annotation is found by
     its text.
   - a rule finding carries its own marks (`evidence.marks`), set where the
     rule reports (`_emit(..., marks=[...])`).
3. **Pins** are the marks looked up in the index when the page asks
   (`GET /api/v1/drawings?submission_id=...`). Nothing about positions is
   stored on the finding, so a better index improves old runs too.

A finding about the whole building (one escape route for 180 people) or about
something missing (no stair found) has no place, and the page says so.

## What is drawn

- Model space only, and of it the part that holds the plan: a legend, key
  plan or leftovers drawn far away are left out so the plan fills the image.
- Solid fills are drawn as a light wash. A fill chosen for a black CAD screen
  would otherwise cover the lines under it on white.
- Short formatting codes some exporters write into text labels are mended
  before drawing.

## Measurements on the plan

When the plan has room outlines, a line under it says how many rooms were
measured, their area, how many ways out were found and the longest walk to
one. The walk is drawn dashed and the ways out are green squares; "Hide the
route" takes them off. See [plan-geometry.md](plan-geometry.md).

## Limits

- A DWG is drawn only where the converter is installed (see below). Without
  it, a submission with DWG files alone shows a note instead of the plan.
- Runs made before this change have no marks on rule findings and on door,
  stair and room facts; their annotation-based findings are still placed.
  Run the analysis again to place the rest.
- A door is pinned at its tag, a stair at the middle of its block. Walls,
  rooms and routes are not outlined.
- A finding shows at most 12 pins.
- The legend and title block of the sheet are not shown.
- The view is built on first use (about 3 seconds for a plan of 8 MB) and
  kept as `<file key>.view-v1.svg.gz` and `.json`. Raise `VIEW_VERSION` when
  the drawing or the index changes, so views are rebuilt.

## DWG files

Everything that reads geometry works on DXF. A DWG is converted with
LibreDWG's `dwg2dxf` (`app/grounding/dwg_convert.py`), which the API image
builds from the official release and checks against its published SHA-256.
LibreDWG is GPL version 3; it runs as a separate program and is not linked
into the application.

- **Drawing view:** a DWG is converted when its view is first built. A
  drawing uploaded in both formats is drawn from its DXF.
- **Sizes:** when a DWG is parsed, door, window and stair sizes are read from
  the converted drawing and stored as `measures`, as for a DXF.
- **Without the Autodesk service:** if it returns nothing, the DWG is parsed
  from the converted drawing instead of failing.
- **Without the converter** (`dwg2dxf` not on the path): nothing changes from
  before; the viewer says the converter is not installed.

A DWG parsed before the converter was installed has no `measures`; use
"Retry" on the file to parse it again.
