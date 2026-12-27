"""What stands in front of the endpoints: headers, body cap, upload content, throttles, error reports."""
import socketserver
import struct
import threading

import pytest

from tests.test_api_flow import db_scan


def upload(account, world, name, content):
    return account.post("/api/v1/files/upload", files={"file": (name, content, "application/octet-stream")},
                        data={"submission_id": world.submission_id})


def test_every_answer_carries_the_security_headers(client, world):
    for response in (client.get("/health"), world.owner.get("/api/v1/projects"), client.get("/api/v1/projects")):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        assert response.headers["cache-control"] == "no-store"      # one organization's data is never cached
    assert "strict-transport-security" not in client.get("/health").headers     # only over https, in production


def test_a_json_request_cannot_be_enormous(world, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "MAX_JSON_BODY_BYTES", 2000)
    huge = world.owner.post("/api/v1/projects", json={"name": "x", "description": "y" * 5000})
    assert huge.status_code == 413 and huge.headers["x-content-type-options"] == "nosniff"
    assert world.owner.post("/api/v1/projects", json={"name": "Bloc B"}).status_code in (200, 201)
    # an upload has its own, larger limit
    assert upload(world.owner, world, "plan.dxf", b"0\nSECTION\n" + b" " * 5000).status_code == 200


@pytest.mark.parametrize("name, content, kept", [
    ("plan.pdf", b"%PDF-1.4\n...", True),
    ("plan.pdf", b"MZ\x90\x00 this is a program", False),
    ("plan.dwg", b"AC1032\x00\x00", True),
    ("plan.dwg", b"<html><script>alert(1)</script>", False),
    ("plan.dxf", b"  0\nSECTION\n  2\nHEADER\n", True),
    ("plan.dxf", b"AutoCAD Binary DXF\r\n\x1a\x00", True),
    ("plan.dxf", b"\x7fELF\x02\x01\x01\x00", False),
    ("photo.png", b"\x89PNG\r\n\x1a\n\x00", True),
    ("photo.jpg", b"\x89PNG\r\n\x1a\n\x00", False),
    ("memoriu.docx", b"PK\x03\x04\x14\x00", True),
    ("memoriu.docx", b"plain text", False),
    ("notes.txt", "Notă de calcul".encode(), True),
    ("notes.txt", b"MZ\x90\x00\x03", False),
    ("empty.pdf", b"", False),
])
def test_the_content_of_an_upload_must_fit_its_name(world, outside, name, content, kept):
    stored = len(outside.bucket.objects)
    response = upload(world.owner, world, name, content)
    if kept:
        assert response.status_code == 200, response.text
    else:
        assert response.status_code in (415, 422), response.text    # 422: an empty file
        assert len(outside.bucket.objects) == stored                # nothing refused was kept


def test_a_file_the_browser_stored_itself_is_checked_too(world, outside):
    key = f"orgs/{world.org_id}/uploads/1_plan.pdf"
    outside.bucket.objects[key] = b"MZ\x90 not a pdf"
    body = {"storage_key": key, "filename": "plan.pdf", "mime_type": "application/pdf", "size": 12,
            "sha256": "0" * 64, "submission_id": world.submission_id}
    refused = world.owner.post("/api/v1/files/complete-upload", json=body)
    assert refused.status_code == 415
    assert key not in outside.bucket.objects                        # and it is not left in storage
    outside.bucket.objects[key] = b"%PDF-1.7\n"
    assert world.owner.post("/api/v1/files/complete-upload", json=body).status_code == 200


class FakeClamd(socketserver.BaseRequestHandler):
    """clamd's INSTREAM: chunks of <length><bytes>, a zero length, then the verdict."""

    def handle(self):
        assert self.request.recv(10) == b"zINSTREAM\0"
        data = b""
        while True:
            size = struct.unpack(">I", self._exactly(4))[0]
            if size == 0:
                break
            data += self._exactly(size)
        verdict = b"stream: Eicar-Test-Signature FOUND\0" if b"EICAR" in data else b"stream: OK\0"
        self.request.sendall(verdict)

    def _exactly(self, count):
        data = b""
        while len(data) < count:
            data += self.request.recv(count - len(data))
        return data


@pytest.fixture
def scanner(monkeypatch):
    from app.core.config import settings
    server = socketserver.TCPServer(("127.0.0.1", 0), FakeClamd)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "ENABLE_FILE_SCANNING", True)
    monkeypatch.setattr(settings, "CLAMAV_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "CLAMAV_PORT", server.server_address[1])
    yield server
    server.shutdown()
    server.server_close()


def test_an_infected_upload_is_refused_and_a_clean_one_is_marked(world, outside, scanner):
    clean = upload(world.owner, world, "plan.pdf", b"%PDF-1.4\nclean")
    assert clean.status_code == 200 and db_scan(clean.json()["id"]) == "clean"
    stored = len(outside.bucket.objects)
    infected = upload(world.owner, world, "plan.pdf", b"%PDF-1.4\nEICAR")
    assert infected.status_code == 422 and "Eicar-Test-Signature" in infected.json()["detail"]
    assert len(outside.bucket.objects) == stored


def test_an_upload_is_refused_while_the_scanner_cannot_be_reached(world, outside, scanner, monkeypatch):
    from app.core.config import settings
    scanner.shutdown()
    scanner.server_close()
    monkeypatch.setattr(settings, "CLAMAV_PORT", 1)
    stored = len(outside.bucket.objects)
    assert upload(world.owner, world, "plan.pdf", b"%PDF-1.4\n").status_code == 503
    assert len(outside.bucket.objects) == stored


def test_expensive_work_is_limited_per_person_per_minute(world, member, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "THROTTLE_FACTOR", 0.05)          # uploads: 60 a minute becomes 3
    # the owner has uploaded once already this minute: the plan in the submission
    codes = [upload(world.owner, world, f"p{i}.pdf", b"%PDF-1.4\n").status_code for i in range(4)]
    assert codes == [200, 200, 429, 429]
    blocked = upload(world.owner, world, "again.pdf", b"%PDF-1.4\n")
    assert blocked.headers["retry-after"] == "60"
    # the limit is each person's own
    colleague = member(world.owner, "admin")
    assert upload(colleague, world, "theirs.pdf", b"%PDF-1.4\n").status_code == 200


def test_the_limit_does_not_take_the_product_down_with_redis(world, monkeypatch):
    from app.core import security

    def broken():
        raise ConnectionError("redis is down")

    monkeypatch.setattr(security, "get_redis", broken)
    # signing in already happened; what matters is that the throttle itself lets the request pass
    from app.core.hardening import throttle
    throttle("upload", 1)(current_user=type("U", (), {"id": "u"})())


# --------------------------------------------------------------------------- when something breaks

def test_an_unhandled_error_is_announced_without_its_text(monkeypatch):
    from app.core import errors
    from app.core.config import settings

    sent = []
    monkeypatch.setattr(errors, "_post", lambda url, text: sent.append((url, text)))
    monkeypatch.setattr(errors.threading, "Thread", lambda target, args, daemon: type("T", (), {"start": lambda self: target(*args)})())
    monkeypatch.setattr(errors, "_last_announced", {})
    monkeypatch.setattr(settings, "ERROR_WEBHOOK_URL", "https://hooks.test/abc")

    def fail():
        raise ValueError("plan of ion.popescu@example.com could not be read")

    for _ in range(3):
        try:
            fail()
        except ValueError as e:
            record = errors.report(e, "POST /api/v1/files/upload", "req-1")
    assert record["kind"] == "ValueError" and record["reference"] == "req-1"
    assert len(sent) == 1                                           # the same error, announced once
    url, text = sent[0]
    assert url == "https://hooks.test/abc" and "ValueError" in text and "req-1" in text
    assert "popescu" not in text                                    # the error's own words stay in the log

    monkeypatch.setattr(settings, "ERROR_WEBHOOK_URL", None)
    monkeypatch.setattr(errors, "_last_announced", {})
    try:
        fail()
    except ValueError as e:
        assert "announced" not in errors.report(e, "task x")
    assert len(sent) == 1


def test_a_failed_request_answers_with_a_reference_and_is_reported(world, monkeypatch):
    from fastapi.testclient import TestClient
    from app.core import errors
    from app.main import app

    reported = []
    monkeypatch.setattr(errors, "report", lambda exc, during, reference=None: reported.append((type(exc).__name__, during, reference)))

    def broken(*args, **kwargs):
        raise RuntimeError("database fell over")

    monkeypatch.setattr("app.api.v1.endpoints.organizations._retention", broken)
    quiet = TestClient(app, raise_server_exceptions=False)
    response = quiet.get("/api/v1/organizations", headers=world.owner.headers)
    assert response.status_code == 500
    body = response.json()
    assert body["message"] == "Internal server error" and "fell over" not in response.text
    assert reported == [("RuntimeError", "GET /api/v1/organizations", body["request_id"])]
    assert errors.without_ids("/api/v1/files/0d1bd17a-c672-432b-98e6-e5ddd2f1437e/retry") == "/api/v1/files/{id}/retry"
    assert errors.without_ids("/api/v1/kb/sources/42") == "/api/v1/kb/sources/{id}"


def test_the_worker_check_says_when_nobody_is_working(client, monkeypatch):
    from app.core.celery_app import celery_app
    monkeypatch.setattr(celery_app.control, "ping", lambda timeout=1.0: [{"worker@a": {"ok": "pong"}}])
    working = client.get("/health/worker")
    assert working.status_code == 200 and working.json()["workers"] == 1
    monkeypatch.setattr(celery_app.control, "ping", lambda timeout=1.0: [])
    idle = client.get("/health/worker")
    assert idle.status_code == 503 and idle.json()["status"] == "no worker"


def test_work_whose_worker_died_is_marked_failed(world, db):
    from datetime import datetime, timedelta, timezone
    from app.models import AnalysisRun, AnalysisRunStatus
    from app.tasks.maintenance import fail_stuck

    run = db.get(AnalysisRun, world.run_id)
    run.status = AnalysisRunStatus.RUNNING
    run.started_at = datetime.now(timezone.utc) - timedelta(minutes=30)
    db.commit()
    assert fail_stuck(db)["analysis_runs"] == 0                     # half an hour in: still plausibly working
    assert fail_stuck(db, now=datetime.now(timezone.utc) + timedelta(hours=2))["analysis_runs"] == 1
    db.refresh(run)
    assert run.status == AnalysisRunStatus.FAILED and run.finished_at and "Start it again" in run.error_message
    assert fail_stuck(db, now=datetime.now(timezone.utc) + timedelta(hours=2))["analysis_runs"] == 0
