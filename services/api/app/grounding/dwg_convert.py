"""
DWG to DXF, through LibreDWG's dwg2dxf when it is installed.

Everything that reads geometry (the drawing view, door and stair sizes) works
on DXF. Without the converter a DWG is still parsed by the Autodesk service,
but it cannot be drawn and its sizes are not read.
"""
import logging
import os
import shutil
import subprocess
import tempfile
from typing import Any, Optional

logger = logging.getLogger(__name__)

CONVERTER = "dwg2dxf"
TIMEOUT_SECONDS = 180


def is_dwg(filename: Any) -> bool:
    return str(filename or "").lower().endswith(".dwg")


def available() -> bool:
    return shutil.which(CONVERTER) is not None


def to_dxf(dwg_path: str) -> Optional[str]:
    """
    Convert a DWG; returns the path of a new DXF file, or None when the
    converter is missing or fails. The caller deletes the file.
    """
    binary = shutil.which(CONVERTER)
    if binary is None:
        return None
    handle, out_path = tempfile.mkstemp(suffix=".dxf")
    os.close(handle)
    try:
        done = subprocess.run([binary, "-y", "-o", out_path, dwg_path],
                              capture_output=True, timeout=TIMEOUT_SECONDS)
    except (subprocess.TimeoutExpired, OSError) as e:
        logger.warning("DWG conversion did not finish: %s", e)
        done = None
    # dwg2dxf reports recoverable problems with a non-zero exit and still writes the file.
    if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
        if done is not None and done.returncode != 0:
            logger.info("dwg2dxf exited with %s but wrote a DXF", done.returncode)
        return out_path
    if os.path.exists(out_path):
        os.unlink(out_path)
    return None


def read_dxf(path: str):
    """Open a DXF, falling back to ezdxf's recovery reader for files with defects."""
    import ezdxf

    try:
        return ezdxf.readfile(path)
    except Exception:
        from ezdxf import recover

        doc, _ = recover.readfile(path)
        return doc


def open_drawing(path: str, filename: str):
    """An ezdxf document for a DXF or DWG file on disk, or None when it cannot be opened."""
    converted = None
    try:
        if is_dwg(filename):
            converted = to_dxf(path)
            if converted is None:
                return None
            return read_dxf(converted)
        return read_dxf(path)
    except Exception as e:
        logger.warning("Could not open %s: %s", filename, e)
        return None
    finally:
        if converted and os.path.exists(converted):
            os.unlink(converted)
