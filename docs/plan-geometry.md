# Measuring the plan

CADVisor measures three things on a plan's own geometry: the area of each
room, where the ways out are, and how far it is to walk from each room to the
nearest way out. The code is `services/api/app/grounding/dxf_geometry.py`.

## What it reads

A plan is measured only where it says what its shapes are. Nothing is traced
from wall lines.

| What | Read from |
| --- | --- |
| Rooms | Closed outlines on a layer whose name says room, zone or area (`A-AREA`, `zone.arh`, `Incaperi`, `AREA-ASSIGN`). Site zones such as green space are left out. |
| Room names | The zone stamp of the room (ArchiCAD), else the text standing in it. |
| Doors | Door swings on a door layer (`A-DOOR`, `ARCHICAD Doors`, `Usi`) and door tags. Two leaves that touch are one door. |
| Open connections | Two room outlines that run together with no gap, for 0.6 m or more: a hall drawn in parts is one hall. |
| Building outline | The closed outline on a gross-area layer (`AREA-GROSS`, `contur`). It gives the built area. |
| Stairs | A room named as a stair ("Casa scarii", "Stair") or holding a stair block. |

Lengths are converted with the drawing's units. A drawing whose units are not
set is not measured.

## Ways out

A walk ends at a door that leads outside or at the door of a stair:

- A door joins the rooms whose outlines it touches. A door touching one room
  leads outside when it lies on the building outline. Without an outline it
  leads outside when no other room follows within 3 m beyond it, so a door
  onto a shaft or a gap between rooms is not a way out.
- Every door of a stair room is a way out for the room on its other side.
- Two leaves of one entrance (within 3 m, from the same room) count as one
  way out.

## The walk

The walk is the shortest one through empty rooms: straight across a room where
its shape allows, around its corners where it does not, through doors and open
connections. It starts at the room's farthest corner. Furniture and anything
that is not a room outline is not in the way.

So the real route is never shorter than the measured one, **as long as no way
out was missed**. A way out that is not drawn as a door on a door layer is not
seen, and makes the measured walk longer than the real one. This is why the
rule on the length to an exit (below) only speaks when the plan shows at least
as many ways out as the submitter declares.

For each room the reading keeps the full length (`escape_m`) and the part
inside the room (`inside_m`), and for the 25 longest the walk itself, point by
point.

## Where the measurements go

- **Rules.** RO-FIRE-125 reports a measured escape length over the limit of
  the travel distance table for the building's use and stability level.
  Following Art. 2.5.14.1, the length is counted from the room's door when the
  walk inside the room is within the one-direction limit, and from the corner
  otherwise. It needs the declared number of exits, and stays silent when
  fewer ways out were found than declared. RO-FIRE-126 reports a room with one
  way out whose walk to the door is longer than the dead-end length; it does
  not depend on the exits.
- **The model.** The number of rooms and their area, the built area, the
  longest walk and how far apart the ways out are, as facts it can cite.
- **The drawing view.** Under the plan: rooms, area, ways out and the longest
  walk, which is drawn dashed with the ways out as green squares. A finding
  from RO-FIRE-125 draws its own walk when selected.

## Checked against real plans

- A campus floor plan in AutoCAD layers (71 rooms): the measured areas add up
  to 1,663.5 m² against 1,663.3 m² printed on the plan, and each room is
  within about 2% of its printed area.
- An ArchiCAD export (14 zones with stamps): every room is named from its
  stamp, and the stair is recognised as the way out.

## Limits

- Rooms need outlines. A plan with walls only, or with rooms as hatches, is
  not measured; the app then shows nothing under the plan.
- A space with no outline (an unzoned hall) is "outside" to the measurement:
  a door into it ends the walk.
- A door tag must stand within 0.45 m of a room outline, a door swing within
  1 m, to belong to the room.
- Rooms inside blocks are not read; outlines must be in model space.
- Exit separation is measured and shown to the model, but no rule judges it:
  P 118 sets no figure for it.
- A drawing read before this change has no measurements on record until it is
  read again. The drawing view measures on its own, so it shows them at once.
