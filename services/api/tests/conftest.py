"""
Shared test setup.

Tests that need the API run against their own database, never the one the
application uses: the name is the application's with "_test" added, on the same
server (or TEST_DATABASE_URL). It is dropped, created and migrated from scratch
once per test run, and emptied after every test.

Nothing outside the process is touched besides that database: object storage,
Redis, the task queue and email are stand-ins held in memory.

Tests of pure code (app.grounding, app.rules) need none of this and still run
where only pytest is installed.
"""
import io
import json
import os
import re
import uuid
from types import SimpleNamespace

import pytest


def _test_database_url() -> str:
    """Where the tests may write. Empty when no database is configured."""
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        return explicit
    url = os.environ.get("DATABASE_URL") or ""
    found = re.match(r"^(.*/)([^/?]+)(\?.*)?$", url)
    if not found:
        return ""
    name = found.group(2)
    return f"{found.group(1)}{name if name.endswith('_test') else name + '_test'}{found.group(3) or ''}"


TEST_DATABASE_URL = _test_database_url()
if TEST_DATABASE_URL:
    # Before anything imports the application: its engine binds to DATABASE_URL at import.
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    os.environ["SMTP_ENABLED"] = "false"
    os.environ.pop("MODEL_PLAN", None)


def _database_name(url: str) -> str:
    return re.match(r"^.*/([^/?]+)(\?.*)?$", url).group(1)


# --------------------------------------------------------------------------- stand-ins

class FakeRedis:
    """The few commands the sign-in code uses, held in memory."""

    def __init__(self):
        self.data = {}

    def ping(self):
        return True

    def get(self, key):
        return self.data.get(key)

    def exists(self, key):
        return 1 if key in self.data else 0

    def setex(self, key, seconds, value):
        self.data[key] = value

    def incr(self, key):
        self.data[key] = int(self.data.get(key, 0)) + 1
        return self.data[key]

    def expire(self, key, seconds):
        return True

    def ttl(self, key):
        return 900 if key in self.data else -2

    def delete(self, *keys):
        for key in keys:
            self.data.pop(key, None)


class FakeBucket:
    """An object store in memory, with the client calls StorageService makes."""

    def __init__(self):
        self.objects = {}

    def bucket_exists(self, bucket):
        return True

    def make_bucket(self, bucket):
        pass

    def put_object(self, bucket, key, data, length=-1, content_type=None, **kwargs):
        self.objects[key] = data.read() if hasattr(data, "read") else bytes(data)
        return SimpleNamespace(etag="test", object_name=key)

    def _need(self, key):
        if key not in self.objects:
            from minio.error import S3Error
            raise S3Error("NoSuchKey", "The specified key does not exist.", key, "test", "test", None)
        return self.objects[key]

    def stat_object(self, bucket, key):
        return SimpleNamespace(size=len(self._need(key)), etag="test", content_type="application/octet-stream")

    def get_object(self, bucket, key, **kwargs):
        data = self._need(key)

        class Body(io.BytesIO):
            def stream(self, amt=32768, **kw):
                return iter(lambda: self.read(amt), b"")

            def close_conn(self):
                pass

            release_conn = close_conn

        return Body(data)

    def fget_object(self, bucket, key, path):
        with open(path, "wb") as out:
            out.write(self._need(key))

    def remove_object(self, bucket, key):
        self.objects.pop(key, None)

    def copy_object(self, bucket, key, source):
        self.objects[key] = self._need(source.object_name)

    def presigned_get_object(self, bucket, key, **kwargs):
        return f"http://storage.test/{bucket}/{key}"

    def presigned_put_object(self, bucket, key, **kwargs):
        return f"http://storage.test/{bucket}/{key}?upload"


# --------------------------------------------------------------------------- database

@pytest.fixture(scope="session")
def database():
    """A fresh, fully migrated test database. Skips where there is no database to use."""
    try:
        import alembic  # noqa: F401
        import psycopg2  # noqa: F401
        import sqlalchemy
    except ImportError:
        pytest.skip("the API's requirements are not installed")
    if not TEST_DATABASE_URL:
        pytest.skip("no DATABASE_URL or TEST_DATABASE_URL")
    name = _database_name(TEST_DATABASE_URL)
    assert name.endswith("_test"), f"refusing to run tests against a database not named *_test: {name}"

    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    admin = create_engine(make_url(TEST_DATABASE_URL).set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    except sqlalchemy.exc.OperationalError as e:
        why = f"the database server cannot be reached: {str(e).splitlines()[0]}"
        if os.environ.get("CI"):
            pytest.fail(why)             # in CI a missing database is a failure, not a quiet skip
        pytest.skip(why)
    finally:
        admin.dispose()

    from alembic import command
    from alembic.config import Config
    from app.core.database import engine

    assert engine.url.database == name
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config = Config(os.path.join(here, "alembic.ini"))
    config.set_main_option("script_location", os.path.join(here, "alembic"))
    command.upgrade(config, "head")       # every migration, from an empty database
    yield engine
    engine.dispose()
    if not os.environ.get("KEEP_TEST_DATABASE"):      # set it to look at what a failing test left
        admin = create_engine(make_url(TEST_DATABASE_URL).set(database="postgres"), isolation_level="AUTOCOMMIT")
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def db(database):
    """A session on the test database; every table is emptied after the test."""
    from sqlalchemy import text
    from app.core.database import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        with database.begin() as conn:
            tables = [row[0] for row in conn.execute(text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"))]
            if tables:
                conn.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE"))


# --------------------------------------------------------------------------- the API

@pytest.fixture
def outside(monkeypatch):
    """Stand-ins for everything outside the process. Returns what was sent to them."""
    from app.core import security
    from app.services import storage

    bucket = FakeBucket()

    def init(self):
        self.client = bucket
        self.bucket_name = "test"

    monkeypatch.setattr(storage.StorageService, "__init__", init)
    monkeypatch.setattr(security, "_redis_client", FakeRedis())

    tasks = []
    import celery

    def delay(self, *args, **kwargs):
        tasks.append((self.name.rsplit(".", 1)[-1], args, kwargs))
        return SimpleNamespace(id=str(uuid.uuid4()))

    monkeypatch.setattr(celery.Task, "delay", delay)
    monkeypatch.setattr(celery.Task, "apply_async", lambda self, args=(), kwargs=None, **kw: delay(self, *args, **(kwargs or {})))

    emails = []
    from app.core import email

    async def send(to, subject, html):
        emails.append({"to": to, "subject": subject, "html": html})

    monkeypatch.setattr(email, "send_email", send)

    # No test can reach a hosted model or spend money: every way out answers from here.
    from app.services import embeddings, llm, visual_embeddings

    world = SimpleNamespace(bucket=bucket, tasks=tasks, emails=emails, prompts=[], answer=None)

    async def ask(self, prompt, schema, system_prompt=None, *args, **kwargs):
        world.prompts.append({"prompt": prompt, "schema": schema, "system": system_prompt})
        if world.answer is None:
            return {"error": "No model in tests"}
        answer = world.answer(prompt, schema) if callable(world.answer) else world.answer
        return {"text": json.dumps(answer), "model": "test-model", "cut_off": False, "tokens": (1000, 200)}

    async def refuse(self, *args, **kwargs):
        raise RuntimeError("No model in tests")

    for name in ("_openai_json", "_anthropic_json", "_ollama_json"):
        monkeypatch.setattr(llm.LLMService, name, ask)
    for name in ("generate", "generate_with_context", "chat"):
        monkeypatch.setattr(llm.LLMService, name, refuse)

    async def embed(self, texts, *args, **kwargs):
        return [[0.1] * 768 for _ in texts]          # everything is "similar": the search finds what is there

    monkeypatch.setattr(embeddings.EmbeddingService, "generate_embeddings_batch", embed)
    monkeypatch.setattr(visual_embeddings.VisualEmbeddingService, "generate_text_embedding", lambda self, text: None)
    monkeypatch.setattr(visual_embeddings.VisualEmbeddingService, "generate_image_embedding", lambda self, data: None)

    def run(name):
        """Do, here and now, the queued background jobs of this name (what the worker would do)."""
        from app.core.celery_app import celery_app
        due = [t for t in tasks if t[0] == name]
        assert due, f"no {name} job was queued; queued: {[t[0] for t in tasks]}"
        results = []
        for job in due:
            tasks.remove(job)
            task = celery_app.tasks[next(n for n in celery_app.tasks if n.rsplit(".", 1)[-1] == name)]
            try:
                results.append(task.run(*job[1], **job[2]))
            finally:
                task.after_return()
        return results

    world.run = run
    return world


@pytest.fixture
def client(db, outside):
    from fastapi.testclient import TestClient
    from app.api.v1.endpoints import auth
    from app.main import app

    app.state.limiter.enabled = False
    auth.limiter.enabled = False
    with TestClient(app) as test_client:
        yield test_client


PASSWORD = "Test-pass-1!"   # a throwaway that satisfies the password policy


class Account:
    """A signed-in user of the test API."""

    def __init__(self, client, token, user):
        self.client, self.token, self.user = client, token, user
        self.headers = {"Authorization": f"Bearer {token}"}
        self.email = user["email"]

    def get(self, url, **kw):
        return self.client.get(url, headers=self.headers, **kw)

    def post(self, url, **kw):
        return self.client.post(url, headers=self.headers, **kw)

    def put(self, url, **kw):
        return self.client.put(url, headers=self.headers, **kw)

    def patch(self, url, **kw):
        return self.client.patch(url, headers=self.headers, **kw)

    def delete(self, url, **kw):
        return self.client.delete(url, headers=self.headers, **kw)

    def request(self, method, url, **kw):
        return self.client.request(method, url, headers=self.headers, **kw)


@pytest.fixture
def signup(client):
    """signup("Atelier") registers a new owner with a new organization."""
    def make(organization="Atelier Test", name="Owner", language=None):
        email = f"{uuid.uuid4().hex[:12]}@example.com"
        response = client.post("/api/v1/auth/register", json={
            "email": email, "password": PASSWORD, "full_name": name, "organization_name": organization,
            **({"language": language} if language else {})})
        assert response.status_code == 201, response.text
        body = response.json()
        return Account(client, body["access_token"], body["user"])
    return make


@pytest.fixture
def member(client, db):
    """member(owner, "viewer") adds a signed-in user with that role to the owner's organization."""
    from app.core.security import get_password_hash
    from app.models import OrgMember, OrgMemberStatus, User, UserRole

    def make(owner, role):
        owner_row = db.query(User).filter(User.email == owner.email).one()
        org_id = db.query(OrgMember).filter(OrgMember.user_id == owner_row.id).one().org_id
        email = f"{role}-{uuid.uuid4().hex[:10]}@example.com"
        user = User(email=email, password_hash=get_password_hash(PASSWORD), name=role.title(),
                    is_active=True, email_verified=True)
        db.add(user)
        db.flush()
        db.add(OrgMember(org_id=org_id, user_id=user.id, role=UserRole(role), status=OrgMemberStatus.ACTIVE))
        db.commit()
        response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert response.status_code == 200, response.text
        body = response.json()
        return Account(client, body["access_token"], body["user"])
    return make


# --------------------------------------------------------------------------- a populated organization

CASE_PLAN = {
    "name": "plan-parter.dxf",
    "layers": ["A-FOC-REI60", "A-FOC-EI30"],
    "texts": ["LEGENDA REZISTENTA LA FOC", "Pereti portanti REI 60", "Pereti despartitori EI 30", "Birou", "Hol"],
    "doors": [{"tag": "U1", "width": 0.9, "height": 2.1, "count": 2}, {"tag": "U2", "width": 0.7, "height": 2.0}],
    "stairs": [{"width": 1.2, "tread": 0.3}],
    "table": {"Grad de rezistenta la foc": "II", "Risc de incendiu": "mic"},
}


@pytest.fixture
def plan_bytes(tmp_path):
    """A small DXF plan with known content, as bytes."""
    pytest.importorskip("ezdxf")
    from evals.drawings import build
    with open(build(CASE_PLAN, str(tmp_path / CASE_PLAN["name"])), "rb") as f:
        return f.read()


@pytest.fixture
def world(signup, db, plan_bytes, outside):
    """
    An organization with one of everything: a project, a submission, an
    uploaded and parsed plan, a finished analysis run with two findings and a
    regulation. Returns the owner's account and the ids.
    """
    from app.models import AnalysisRun, File, Finding, KnowledgeSource, OrgMember, User

    owner = signup("Atelier Alfa")
    project = owner.post("/api/v1/projects", json={"name": "Bloc A"})
    assert project.status_code in (200, 201), project.text
    submission = owner.post("/api/v1/submissions", json={"name": "Faza DTAC", "project_id": project.json()["id"]})
    assert submission.status_code in (200, 201), submission.text
    upload = owner.post(
        "/api/v1/files/upload",
        files={"file": (CASE_PLAN["name"], plan_bytes, "application/dxf")},
        data={"submission_id": submission.json()["id"]},
    )
    assert upload.status_code in (200, 201), upload.text

    outside.run("process_cad_file")          # read the drawing, as the worker would
    user = db.query(User).filter(User.email == owner.email).one()
    membership = db.query(OrgMember).filter(OrgMember.user_id == user.id).one()
    file = db.query(File).filter(File.id == upload.json()["id"]).one()
    assert file.parsed_metadata.get("processing_status") == "completed", file.parsed_metadata

    run = AnalysisRun(submission_id=file.submission_id, org_id=membership.org_id, status="completed",
                      total_findings=2, config={"check_types": ["fire_safety"], "progress": 100,
                                                "coverage": {"fire_safety": {"status": "assessed", "findings": 2}}})
    db.add(run)
    db.flush()
    narrow = Finding(analysis_run_id=run.id, category="fire_safety", severity="critical", status="pending",
                     statement="Escape door U2 is narrower than one flow unit: 0.70 m against 0.80 m.", confidence=0.9,
                     evidence={"title": "Escape door U2 is narrower than one flow unit", "description": "0.70 m against 0.80 m.",
                               "rule": {"id": "RO-FIRE-110", "version": 1}, "marks": [{"door": "U2"}]})
    ratings = Finding(analysis_run_id=run.id, category="fire_safety", severity="info", status="pending",
                      statement="Fire resistance ratings on the plan: EI 30, REI 60.", confidence=0.8,
                      evidence={"title": "Fire resistance ratings on the plan", "description": "EI 30, REI 60.",
                                "marks": [{"text": "REI 60", "contains": True}]})
    source = KnowledgeSource(org_id=membership.org_id, title="P 118 (test)", source_type="text",
                             category="fire_safety", status="indexed", uploaded_by=user.id)
    db.add_all([narrow, ratings, source])
    db.commit()

    return SimpleNamespace(
        owner=owner, org_id=str(membership.org_id), member_id=str(membership.id),
        project_id=project.json()["id"], submission_id=submission.json()["id"], file_id=str(file.id),
        run_id=str(run.id), finding_id=str(narrow.id), source_id=str(source.id),
    )


@pytest.fixture
def upgrade(db):
    """upgrade(account) moves the account's organization to a paid plan (more room for tests)."""
    from app.models import OrgMember, User
    from app.services.subscription import SubscriptionService

    def make(account, tier="pro"):
        user = db.query(User).filter(User.email == account.email).one()
        org_id = db.query(OrgMember).filter(OrgMember.user_id == user.id).first().org_id
        SubscriptionService(db).upgrade_subscription(org_id, tier)
        return org_id
    return make
