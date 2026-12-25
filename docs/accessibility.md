# Accessibility (NP 051-2012)

The accessibility check holds the drawings against NP 051-2012, "Normativ
privind adaptarea clădirilor civile și spațiului urban la nevoile individuale
ale persoanelor cu handicap", the revision of NP 051/2000 approved by MDRAP
Order 189/2013. Like the fire check it runs twice over the same drawings:
fixed rules first, then the model against the regulation, told what the rules
already reported.

## The regulation

NP 051-2012 is in the shared regulation pack (category `accessibility`,
132 excerpts, none longer than 1,500 characters), so every organization can
search and quote it. The file is not
in the repository: it is 22.5 MB. It was taken from the ministry's site,

    https://www.mdlpa.ro/userfiles/reglementari/Domeniul_XVII/17_23_NP_051_2012.pdf

and loaded with `scripts/regulation_pack.py load ... --category accessibility
--code "NP 051-2012"` (see [regulation-pack.md](regulation-pack.md)).

The PDF's fonts do not say which characters ă, ș and ț are, so a plain text
extraction gives "cl?dirilor". The PDF reader now works the letters out from
the words they appear in and puts them back
(`services/api/app/grounding/pdf_letters.py`); this applies to every PDF
regulation that is uploaded. Without it no quote from this file would match.

## The rules

Rulebook `ro-access-np051`, version 1.0.0, eight rules. Each quotes a clause,
and each quote is found word for word in the indexed text.

| Rule | Reports | Clause | Read from |
| --- | --- | --- | --- |
| RO-ACC-100 | Doors narrower than 0.80 m | V.4.1. (1) | Door tags and blocks |
| RO-ACC-101 | Doors lower than 2.00 m | V.4.1. (2) | Door tags and blocks |
| RO-ACC-120 | No stair 1.20 m wide between handrails (1.00 m in a dwelling) | V.2.2.2. (4) | Stair geometry |
| RO-ACC-121 | Treads deeper than 34 cm | V.2.2.1. (1) | Stair geometry |
| RO-ACC-130 | Corridors narrower than 1.20 m | V.1.2. (1) | Room outlines |
| RO-ACC-140 | Access ramp steeper than 8% | V.5.2. (3) | Notes on the plan |
| RO-ACC-141 | Access ramp steeper than 15% (critical) | V.5.2. (4) | Notes on the plan |
| RO-ACC-150 | Toilets shown, none marked as adapted | V.6.1. (2) | Room names and labels |

How they decide:

- **Dwelling or not.** The building is a dwelling when the declared use or
  the "Destinația" row of the building data table says so (locuință,
  apartament, bloc, casă). A dwelling may have a 1.00 m stair, and the
  corridor and toilet rules do not apply to it. Any other building, and one
  whose use is unknown, is treated as a building of public interest.
- **Stairs.** One stair that is wide enough is enough: the rule speaks only
  when the widest flight is under the limit.
- **Corridors.** Only a room named "coridor" or "culoar" and drawn as a plain
  rectangle is measured; its short side is the width.
- **Ramps.** Only a note that names a ramp and gives a slope in percent is
  read ("Rampa acces p = 12%"). Ramps for cars and roof slopes are left out.
- **Toilets.** The rule speaks when the drawings label toilets (grup sanitar,
  GS, WC) and none of the labels says it is adapted (dizabilități, handicap,
  PMR, accesibil).

## What was added to the reading

- Rooms drawn as plain rectangles carry their two sides (`size_m`).
- Ramp slopes noted on the plan (`ramps`).

A drawing read before this change has neither on record until it is read
again.

## Limits

- Door sizes are those of the tag or block, the size of the leaf. The clear
  opening is a little less, so a door tagged 0.80 m passes although its
  opening may be under 80 cm.
- No rule on the entrance door (1.00 m, V.5.5. (4)): the reader cannot yet
  tell which door is the entrance with enough certainty.
- No rule on the size of the adapted toilet, the lift cabin or the turning
  space: NP 051 gives most of these in figures, and the reader does not
  measure them.
- A corridor that is L-shaped, or drawn in parts, or not named, is not
  measured.
- The toilet rule reads labels. An adapted toilet drawn without a label, or on
  a floor that was not uploaded, is reported as missing; the finding says so.
- Riser heights, handrails, thresholds, signage and everything else that is
  not on a plan is left to the model and the reviewer.
- The 172 figures of NP 051 are stored, but only 19 have an embedding: the
  image embedding service answered "402 Payment Required" for the rest. Run
  `scripts/regulation_pack.py images <regulation id>` once the account has
  credit. Until then the other 153 cannot be found by an image search.
- No check gives figures to the model. The fire check attaches related
  figures to its rule findings, and no screen shows them; the accessibility
  check does not search figures at all. Of the text read in a figure, only
  lines that are mostly words are in the text index, so the dimensions drawn
  in a figure are not.
- The evaluation set checks the accessibility rules on four built cases and
  on the earlier cases; it does not yet run the model against NP 051.
