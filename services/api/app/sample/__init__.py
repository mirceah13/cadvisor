"""
The sample project: a small office floor with a few deliberate problems, so a
new organization can see a whole review before uploading its own drawings.

The drawing is original, made for this purpose by scripts/build_sample.py, and
committed as `plan-parter.dxf` so creating the sample needs no drawing library.
"""
from pathlib import Path

DRAWING = Path(__file__).with_name("plan-parter.dxf")
DRAWING_NAME = "plan-parter-birouri.dxf"
MARKER = "sample"          # submissions.version of the sample submission

# What the drawing shows (read by evals.drawings.build and by the test that checks the committed file)
PLAN = {
    "name": DRAWING_NAME,
    "layers": ["A-FOC-REI60", "A-FOC-EI30"],
    "texts": ["LEGENDA REZISTENTA LA FOC", "Pereti portanti REI 60", "Pereti despartitori EI 30",
              "Birou 1", "Birou 2", "Sala de sedinte", "Hol", "Oficiu"],
    "doors": [{"tag": "U1", "width": 0.9, "height": 2.1, "count": 3},
              {"tag": "U2", "width": 0.7, "height": 2.0}],
    "windows": [{"tag": "F1", "width": 1.2, "height": 1.5, "sill": 0.9, "count": 4}],
    "stairs": [{"width": 1.2, "tread": 0.3}],
    "table": {"Grad de rezistenta la foc": "II", "Risc de incendiu": "mic"},
}

# What the submitter states. Door U2 is on the escape route and is too narrow and too low;
# 60 people with one exit makes the single route depend on its length.
DECLARED = {"building_use": "Birouri", "occupants_floor": 60, "exits_floor": 1, "escape_doors": "U1, U2"}
