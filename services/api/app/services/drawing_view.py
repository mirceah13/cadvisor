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
from app.grounding import dwg_convert
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

MAX_DXF_BYTES = 80 * 1024 * 1024


def is_dxf(filename: str) -> bool:
    return str(filename or "").lower().endswith(".dxf")


def can_draw(filename: str) -> bool:
    """A DXF always; a DWG when the converter is installed."""
    return is_dxf(filename) or (dwg_convert.is_dwg(filename) and dwg_convert.available())


def pick_drawings(files: List[Any]) -> List[Any]:
    """
    One file per drawing, in upload order. Where a drawing was uploaded in
    both formats the DXF is used, since it needs no conversion.
    """
    chosen: Dict[str, Any] = {}
    for f in files:
        if not can_draw(f.filename):
            continue
        name = dxf_view.drawing_name(f.filename)
        if name not in chosen or (is_dxf(f.filename) and not is_dxf(chosen[name].filename)):
            chosen[name] = f
    return list(chosen.values())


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
        if (file.size_bytes or 0) > MAX_DXF_BYTES:
            return None
        path = None
        try:
            suffix = ".dwg" if dwg_convert.is_dwg(file.filename) else ".dxf"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                path = tmp.name
            self.storage.download_file_to_path(file.storage_key, path)
            doc = dwg_convert.open_drawing(path, file.filename)
            view = dxf_view.build_view(doc) if doc is not None else None
        except Exception as e:
            logger.warning("Could not draw %s: %s", file.filename, e)
            return None
        finally:
            if path and os.path.exists(path):
                os.unlink(path)
        if view is None:
            return None
        svg_key, meta_key = self._keys(file)
        meta = {"version": view["version"], "aspect": view["aspect"], "index": view["index"],
                "measured": view.get("measured")}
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
        marks = dxf_view.marks_of(finding.evidence, drawing, known)
        points, more = dxf_view.place(marks, index)
        if points:
            pins.append({"finding_id": str(finding.id), "points": points, "more": more,
                         "routes": dxf_view.routes(marks, index)})
    return pins
