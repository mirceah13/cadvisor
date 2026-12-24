"""
The view of a drawing: built once from the DXF, then kept next to the file in storage.
"""
import gzip
import io
import json
import logging
import os
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from app.grounding import dxf_view
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

MAX_DXF_BYTES = 80 * 1024 * 1024


def is_dxf(filename: str) -> bool:
    return str(filename or "").lower().endswith(".dxf")


def pick_drawings(files: List[Any]) -> List[Any]:
    """One DXF per drawing, in upload order. Only DXF can be drawn; a DWG is shown through its DXF twin."""
    seen, out = set(), []
    for f in files:
        name = dxf_view.drawing_name(f.filename)
        if is_dxf(f.filename) and name not in seen:
            seen.add(name)
            out.append(f)
    return out


class DrawingViews:
    def __init__(self, storage: Optional[StorageService] = None):
        self.storage = storage or StorageService()

    def _keys(self, file) -> Tuple[str, str]:
        base = f"{file.storage_key}.view-v{dxf_view.VIEW_VERSION}"
        return base + ".svg.gz", base + ".json"

    def _get(self, key: str) -> Optional[bytes]:
        try:
            response = self.storage.client.get_object(self.storage.bucket_name, key)
        except Exception:
            return None
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def _put(self, key: str, data: bytes, content_type: str) -> None:
        self.storage.client.put_object(self.storage.bucket_name, key, io.BytesIO(data), len(data),
                                       content_type=content_type)

    def _build(self, file) -> Optional[Dict[str, Any]]:
        import ezdxf

        if (file.size_bytes or 0) > MAX_DXF_BYTES:
            return None
        path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
                path = tmp.name
            self.storage.download_file_to_path(file.storage_key, path)
            view = dxf_view.build_view(ezdxf.readfile(path))
        except Exception as e:
            logger.warning("Could not draw %s: %s", file.filename, e)
            return None
        finally:
            if path and os.path.exists(path):
                os.unlink(path)
        if view is None:
            return None
        svg_key, meta_key = self._keys(file)
        meta = {"version": view["version"], "aspect": view["aspect"], "index": view["index"]}
        self._put(svg_key, gzip.compress(view["svg"].encode("utf-8")), "image/svg+xml")
        self._put(meta_key, json.dumps(meta).encode("utf-8"), "application/json")
        return meta

    def meta(self, file) -> Optional[Dict[str, Any]]:
        """Aspect ratio and the index of what is where; builds the view on first use."""
        raw = self._get(self._keys(file)[1])
        if raw:
            try:
                return json.loads(raw)
            except ValueError:
                pass
        return self._build(file)

    def image(self, file) -> Optional[bytes]:
        """The plan as gzip-compressed SVG."""
        data = self._get(self._keys(file)[0])
        if data is None and self._build(file) is not None:
            data = self._get(self._keys(file)[0])
        return data


def pins_for(findings: List[Any], drawing_file_name: str, known: List[str], index: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Where each finding sits on one drawing; findings with no place are left out."""
    drawing = dxf_view.drawing_name(drawing_file_name)
    pins = []
    for finding in findings:
        points, more = dxf_view.place(dxf_view.marks_of(finding.evidence, drawing, known), index)
        if points:
            pins.append({"finding_id": str(finding.id), "points": points, "more": more})
    return pins
