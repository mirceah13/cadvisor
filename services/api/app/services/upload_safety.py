"""
Is an uploaded file what its name says, and is it clean?

Two checks, both before the file is recorded:

- `matches_type`: the first bytes fit the extension. A name is only a claim;
  a program renamed to plan.pdf is refused here, without any scanner.
- `scan`: an antivirus pass through a ClamAV daemon, when one is configured
  (ENABLE_FILE_SCANNING). Speaks clamd's INSTREAM protocol over a socket, so
  it needs no package.
"""
import logging
import socket
import struct
from typing import Iterable, Optional, Tuple, Union

from app.core.config import settings

logger = logging.getLogger(__name__)

HEAD_BYTES = 4096

CLEAN, INFECTED, UNSCANNED, ERROR = "clean", "infected", "not_scanned", "scan_failed"


def _is_text(head: bytes) -> bool:
    if b"\x00" in head:
        # UTF-16 text has NULs, and a byte-order mark to say so
        return head.startswith((b"\xff\xfe", b"\xfe\xff"))
    return True


def matches_type(extension: str, head: bytes) -> bool:
    """Whether a file starting with `head` can be a file of this extension."""
    extension = extension.lower().lstrip(".")
    if not head:
        return False
    if extension == "pdf":
        # The marker may follow a few bytes of junk; readers accept it within the first 1024
        return b"%PDF-" in head[:1024]
    if extension == "dwg":
        return head[:2] == b"AC" and head[2:6].isdigit()
    if extension == "dxf":
        return head.startswith(b"AutoCAD Binary DXF") or (_is_text(head) and b"SECTION" in head.upper())
    if extension == "ifc":
        return head.lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"ISO-10303-21")
    if extension == "png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in ("jpg", "jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if extension == "docx":
        return head.startswith(b"PK\x03\x04")
    if extension == "doc":
        return head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    if extension in ("txt", "md"):
        return _is_text(head) and not head.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04", b"%PDF-"))
    return False


def _chunks(data: Union[bytes, Iterable[bytes]]) -> Iterable[bytes]:
    if isinstance(data, (bytes, bytearray)):
        return (data[start:start + (1 << 20)] for start in range(0, len(data), 1 << 20))
    return data


def scan(data: Union[bytes, Iterable[bytes]]) -> Tuple[str, Optional[str]]:
    """
    (status, detail): `clean`, `infected` with the signature's name,
    `not_scanned` when scanning is off, or `scan_failed` with the reason.
    `data` is the file, whole or as the chunks it is read in.
    """
    if not settings.ENABLE_FILE_SCANNING:
        return UNSCANNED, None
    try:
        with socket.create_connection((settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=10) as connection:
            connection.settimeout(120)
            connection.sendall(b"zINSTREAM\0")
            for chunk in _chunks(data):
                if chunk:
                    connection.sendall(struct.pack(">I", len(chunk)) + chunk)
            connection.sendall(struct.pack(">I", 0))
            answer = b""
            while not answer.endswith(b"\0"):
                part = connection.recv(4096)
                if not part:
                    break
                answer += part
    except OSError as e:
        logger.error(f"Antivirus scan could not run: {e}")
        return ERROR, str(e)
    text = answer.rstrip(b"\0").decode("utf-8", "replace").strip()
    if text.endswith("OK"):
        return CLEAN, None
    if text.endswith("FOUND"):
        return INFECTED, text.removeprefix("stream:").removesuffix("FOUND").strip()
    logger.error(f"Antivirus scan answered unexpectedly: {text}")
    return ERROR, text[:200]


class Refused(Exception):
    """The file may not be kept. `status_code` and `detail` are for the person who uploaded it."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def check(extension: str, head: bytes, data: Union[bytes, Iterable[bytes]]) -> dict:
    """
    What to record about a file that may be kept: {"status", "detail"}.
    Raises Refused otherwise. `head` is the file's first bytes; `data` is
    read only when a scan runs.

    A scan that could not run refuses the file: with scanning switched on, an
    unreachable scanner must not become a way in.
    """
    from app.core.i18n import tr
    if not matches_type(extension, head[:HEAD_BYTES]):
        raise Refused(415, tr("The file's content does not match its type ({type}).", type=extension.upper()))
    state, detail = scan(data)
    if state == INFECTED:
        raise Refused(422, tr("The file was refused: the antivirus scan found {name}.", name=detail or "malware"))
    if state == ERROR:
        raise Refused(503, tr("The file could not be checked for viruses right now. Try again in a few minutes."))
    return {"status": state, "detail": detail}
