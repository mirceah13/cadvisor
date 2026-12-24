"""DWG conversion: used when the converter is installed, harmless when it is not."""
import os
import subprocess
from types import SimpleNamespace

from app.grounding import dwg_convert


def _fake_converter(monkeypatch, writes: bytes, returncode: int = 0):
    """Stand in for dwg2dxf: writes the given bytes to the file named after -o."""
    monkeypatch.setattr(dwg_convert.shutil, "which", lambda name: "/usr/local/bin/dwg2dxf")

    def run(args, **kwargs):
        if writes:
            with open(args[args.index("-o") + 1], "wb") as out:
                out.write(writes)
        return SimpleNamespace(returncode=returncode)

    monkeypatch.setattr(dwg_convert.subprocess, "run", run)


def test_nothing_happens_without_the_converter(monkeypatch):
    monkeypatch.setattr(dwg_convert.shutil, "which", lambda name: None)
    assert dwg_convert.available() is False
    assert dwg_convert.to_dxf("/tmp/plan.dwg") is None
    assert dwg_convert.open_drawing("/tmp/plan.dwg", "plan.dwg") is None


def test_a_converted_file_is_returned(monkeypatch):
    _fake_converter(monkeypatch, b"0\nEOF\n")
    path = dwg_convert.to_dxf("/tmp/plan.dwg")
    try:
        assert path.endswith(".dxf") and os.path.getsize(path) > 0
    finally:
        os.unlink(path)


def test_a_file_written_despite_warnings_is_kept(monkeypatch):
    # dwg2dxf exits non-zero for defects it recovered from.
    _fake_converter(monkeypatch, b"0\nEOF\n", returncode=1)
    path = dwg_convert.to_dxf("/tmp/plan.dwg")
    assert path is not None
    os.unlink(path)


def test_an_empty_result_or_a_timeout_is_a_failure(monkeypatch, tmp_path):
    _fake_converter(monkeypatch, b"")
    before = set(os.listdir(dwg_convert.tempfile.gettempdir()))
    assert dwg_convert.to_dxf("/tmp/plan.dwg") is None

    def too_slow(args, **kwargs):
        raise subprocess.TimeoutExpired(args, 1)

    monkeypatch.setattr(dwg_convert.subprocess, "run", too_slow)
    assert dwg_convert.to_dxf("/tmp/plan.dwg") is None
    # No empty leftovers in the temp folder.
    assert not {f for f in set(os.listdir(dwg_convert.tempfile.gettempdir())) - before if f.endswith(".dxf")}


def test_which_files_are_dwg():
    assert dwg_convert.is_dwg("A.05 PLAN.DWG") and not dwg_convert.is_dwg("A.05 PLAN.dxf")
    assert not dwg_convert.is_dwg(None)
