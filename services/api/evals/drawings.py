"""
Small drawings with known content, built from a case's description.

They use the conventions the reader understands (ArchiCAD-style door and window
markers, a stair block, a building data table), so a case exercises the same
reading code as an uploaded plan.
"""

from typing import Any, Dict

import ezdxf


def _size(value: float) -> str:
    return f"{value:.2f}"


def build(spec: Dict[str, Any], path: str) -> str:
    """Write the DXF a case describes to `path`."""
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # millimetres
    msp = doc.modelspace()

    for name in spec.get("layers") or []:
        doc.layers.add(name)

    # Outline of the floor, so the drawing has a plan to locate things on
    width, depth = 20000, 12000
    msp.add_lwpolyline([(0, 0), (width, 0), (width, depth), (0, depth)], close=True)

    # Doors: one marker block per door type, placed `count` times along a wall
    x = 1000
    for i, door in enumerate(spec.get("doors") or [], 1):
        block = doc.blocks.new(f"D Marker 25_{i}")
        block.add_mtext(door["tag"])
        block.add_mtext(f"{_size(door['width'])} x {_size(door['height'])}")
        for _ in range(int(door.get("count", 1))):
            msp.add_blockref(block.name, (x, 0))
            x += 1500

    x = 1000
    for i, window in enumerate(spec.get("windows") or [], 1):
        block = doc.blocks.new(f"W Marker 25_{i}")
        block.add_mtext(window["tag"])
        block.add_mtext(_size(window["width"]))
        block.add_mtext(_size(window["height"]))
        if window.get("sill") is not None:
            block.add_mtext(f"hp {_size(window['sill'])}")
        for _ in range(int(window.get("count", 1))):
            msp.add_blockref(block.name, (x, depth))
            x += 2500

    for i, stair in enumerate(spec.get("stairs") or [], 1):
        flight = int(round(stair["width"] * 1000))
        going = int(round(stair.get("tread", 0.28) * 1000))
        treads = int(stair.get("treads", 10))
        block = doc.blocks.new(f"Stair_{i}_1")
        for t in range(treads):
            block.add_line((t * going, 0), (t * going, flight))
            block.add_line((t * going, 0), ((t + 1) * going, 0))
        msp.add_blockref(block.name, (14000, 2000 + (i - 1) * 3000))

    # Rooms: outlines on an area layer with the name inside, and door swings on a door layer.
    # {"name", "x", "y", "w", "d"} and doors [x, y], all in metres.
    for room in spec.get("rooms") or []:
        x0, y0 = room["x"] * 1000, room["y"] * 1000
        x1, y1 = x0 + room["w"] * 1000, y0 + room["d"] * 1000
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "A-AREA"})
        msp.add_mtext(room["name"], dxfattribs={"insert": ((x0 + x1) / 2, (y0 + y1) / 2), "char_height": 200})
    for x, y in spec.get("room_doors") or []:
        cx, cy = x * 1000, y * 1000
        msp.add_lwpolyline([(cx - 450, cy), (cx + 450, cy), (cx + 450, cy + 100)], dxfattribs={"layer": "A-DOOR"})

    # Room names and other notes, spread over the plan
    y = depth - 1500
    for text in spec.get("texts") or []:
        msp.add_mtext(text, dxfattribs={"insert": (3000, y), "char_height": 200})
        y -= 600

    # Building data table, off to the side like a title block: label left, value right
    y = 0
    for label, value in (spec.get("table") or {}).items():
        msp.add_mtext(label, dxfattribs={"insert": (40000, y), "char_height": 250})
        msp.add_mtext(str(value), dxfattribs={"insert": (55000, y + 50), "char_height": 250})
        y += 1200

    doc.saveas(path)
    return path
