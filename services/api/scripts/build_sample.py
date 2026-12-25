"""
Draw the sample project's plan and write it to app/sample/plan-parter.dxf.

Run after changing app/sample/__init__.py (PLAN), then commit the file:

    docker compose exec api python scripts/build_sample.py
"""
import sys

sys.path.insert(0, "/app")

import ezdxf  # noqa: E402

from app.sample import DRAWING, PLAN  # noqa: E402
from evals.drawings import build  # noqa: E402


def main() -> int:
    build(PLAN, str(DRAWING))
    # Inner walls, so the plan reads as rooms rather than an empty outline
    doc = ezdxf.readfile(str(DRAWING))
    msp = doc.modelspace()
    for start, end in [((0, 7000), (20000, 7000)),        # corridor wall
                       ((6500, 7000), (6500, 12000)), ((13000, 7000), (13000, 12000)),   # offices
                       ((9000, 0), (9000, 7000)), ((16500, 0), (16500, 7000))]:          # meeting room, pantry
        msp.add_line(start, end, dxfattribs={"layer": "A-FOC-EI30"})
    doc.saveas(str(DRAWING))
    print(f"wrote {DRAWING} ({DRAWING.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
