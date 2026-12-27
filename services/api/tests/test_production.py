"""
What production relies on: the API refuses to start on development settings,
says whether it is ready for traffic, and frees the storage of files deleted long ago.
"""
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("ezdxf")

GOOD = dict(
    ENVIRONMENT="production", DATABASE_URL="postgresql://u:p@db/x", REDIS_URL="redis://r", MINIO_ENDPOINT="s3:9000",
    JWT_SECRET="j" * 40, SESSION_SECRET="s" * 40, CORS_ORIGINS="https://app.example.com",
    FRONTEND_URL="https://app.example.com", MINIO_ACCESS_KEY="key-id", MINIO_SECRET_KEY="a-long-secret",
    MINIO_ROOT_USER=None, MINIO_ROOT_PASSWORD=None, DEBUG=False, SQL_ECHO=False,
    CELERY_BROKER_URL="redis://r", CELERY_RESULT_BACKEND="redis://r",
)


def settings(**over):
    from app.core.config import Settings
    return Settings(_env_file=None, **{**GOOD, **over})


def test_a_properly_configured_production_starts():
    assert settings().ENVIRONMENT == "production"


@pytest.mark.parametrize("change, said", [
    ({"DEBUG": True}, "DEBUG must be false"),
    ({"JWT_SECRET": "short"}, "JWT_SECRET"),
    ({"SESSION_SECRET": "generate_me_please_generate_me_please_xx"}, "SESSION_SECRET"),
    ({"SESSION_SECRET": "j" * 40}, "must differ"),
    ({"CORS_ORIGINS": "http://localhost:3000"}, "CORS_ORIGINS"),
    ({"CORS_ORIGINS": "*"}, "CORS_ORIGINS"),
    ({"CORS_ORIGINS": "https://app.example.com,http://app.example.com"}, "CORS_ORIGINS"),
    ({"FRONTEND_URL": "http://localhost:3000"}, "FRONTEND_URL"),
    ({"MINIO_ACCESS_KEY": "minioadmin", "MINIO_SECRET_KEY": "minioadmin"}, "storage credentials"),
    ({"MINIO_SECRET_KEY": None}, "storage credentials"),
])
def test_production_refuses_development_settings(change, said):
    with pytest.raises(ValueError, match=said):
        settings(**change)


def test_the_same_settings_are_fine_in_development():
    relaxed = settings(ENVIRONMENT="development", DEBUG=True, JWT_SECRET="short", CORS_ORIGINS="http://localhost:3000",
                       FRONTEND_URL="http://localhost:3000", MINIO_ACCESS_KEY="minioadmin", MINIO_SECRET_KEY="minioadmin")
    assert relaxed.production_warnings() == []


def test_production_warns_about_choices_an_operator_should_have_made_on_purpose():
    warnings = " ".join(settings().production_warnings())
    for name in ("ALLOWED_HOSTS", "SMTP_ENABLED", "BILLING_PROVIDER", "PURGE_DELETED_FILES",
                 "ENABLE_FILE_SCANNING", "ERROR_WEBHOOK_URL"):
        assert name in warnings
    paid = dict(ALLOWED_HOSTS=["api.example.com"], SMTP_ENABLED=True, BILLING_PROVIDER="stripe", PURGE_DELETED_FILES=True,
                STRIPE_WEBHOOK_SECRET="whsec_example", STRIPE_PRICE_PRO="price_pro",
                ENABLE_FILE_SCANNING=True, ERROR_WEBHOOK_URL="https://hooks.example.com/x")
    assert settings(**paid, STRIPE_SECRET_KEY="sk_live_example").production_warnings() == []
    assert "not set" in " ".join(settings(**paid).production_warnings())                      # no secret key
    assert "test payments" in " ".join(settings(**paid, STRIPE_SECRET_KEY="sk_test_example").production_warnings())


def test_ready_says_which_dependency_is_down_without_saying_why(client, monkeypatch):
    from app import main
    assert client.get("/health").status_code == 200
    ready = client.get("/health/ready")
    assert ready.status_code == 200 and ready.json() == {
        "status": "ready", "checks": {"database": "ok", "redis": "ok", "storage": "ok"}}

    from app.core import security

    class Down:
        def ping(self):
            raise ConnectionError("redis://user:secret@10.0.0.5:6379 refused")

    monkeypatch.setattr(security, "_redis_client", Down())
    down = client.get("/health/ready")
    assert down.status_code == 503
    assert down.json() == {"status": "not ready", "checks": {"database": "ok", "redis": "unavailable", "storage": "ok"}}
    assert "secret" not in down.text and "10.0.0.5" not in down.text
    assert client.get("/health").status_code == 200           # the process itself is still up


def _delete(db, file_id, days_ago):
    from app.models import File
    row = db.query(File).filter(File.id == file_id).one()
    row.is_deleted, row.deleted_at = True, datetime.now(timezone.utc) - timedelta(days=days_ago)
    db.commit()
    return row


def test_the_dashboard_says_whether_a_model_is_configured_without_calling_it(world, monkeypatch):
    from app.core.config import settings as live
    monkeypatch.setattr(live, "LLM_PROVIDER", "openai")

    def tile():
        services = world.owner.get("/api/v1/dashboard/health").json()["services"]
        assert "AI Analysis" not in [s["name"] for s in services]
        return next(s for s in services if s["name"] == "Analysis model")

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    assert tile()["status"] == "healthy"
    monkeypatch.delenv("OPENAI_API_KEY")
    missing = tile()
    assert missing["status"] == "unavailable" and "OPENAI_API_KEY" in missing["message"]
    assert "test-key" not in str(missing)


def test_files_deleted_long_ago_are_removed_from_storage_and_the_row_is_kept(world, outside, db):
    from app.models import AuditLog, File
    from app.services.storage import StorageService
    from app.tasks.maintenance import purge_files
    row = _delete(db, world.file_id, days_ago=91)
    key = row.storage_key
    assert key in outside.bucket.objects

    preview = purge_files(db, StorageService(), dry_run=True)
    assert preview["due"] == 1 and preview["purged"] == 0 and preview["files"] == ["plan-parter.dxf"]
    assert key in outside.bucket.objects                         # a preview removes nothing

    done = purge_files(db, StorageService(), dry_run=False)
    assert done["purged"] == 1 and done["failed"] == 0
    assert key not in outside.bucket.objects
    db.expire_all()
    kept = db.query(File).filter(File.id == world.file_id).one()
    assert kept.purged_at is not None and kept.sha256 and kept.filename == "plan-parter.dxf"
    record = db.query(AuditLog).filter(AuditLog.action == "file.purged").one()
    assert record.details["sha256"] == kept.sha256 and record.actor_email is None      # done by the product

    assert purge_files(db, StorageService(), dry_run=False)["due"] == 0                # not attempted twice


def test_recently_deleted_and_live_files_are_left_alone(world, outside, db):
    from app.services.storage import StorageService
    from app.tasks.maintenance import purge_files
    before = set(outside.bucket.objects)
    assert purge_files(db, StorageService(), dry_run=False)["due"] == 0                # nothing is deleted
    _delete(db, world.file_id, days_ago=89)
    assert purge_files(db, StorageService(), dry_run=False)["due"] == 0                # inside the retention period
    assert set(outside.bucket.objects) == before
    assert purge_files(db, StorageService(), dry_run=True, retention_days=30)["due"] == 1


def test_a_file_a_regulation_still_uses_is_never_removed(world, outside, db):
    from app.models import KnowledgeSource
    from app.services.storage import StorageService
    from app.tasks.maintenance import purge_files
    _delete(db, world.file_id, days_ago=400)
    source = db.query(KnowledgeSource).filter(KnowledgeSource.id == world.source_id).one()
    source.file_id = world.file_id
    db.commit()
    assert purge_files(db, StorageService(), dry_run=False)["due"] == 0


def test_the_daily_job_does_nothing_unless_it_is_switched_on(world, outside, db, monkeypatch):
    from app.core.config import settings as live
    from app.tasks.maintenance import purge_deleted_files
    row = _delete(db, world.file_id, days_ago=200)
    assert purge_deleted_files.run() == {"skipped": True}
    assert row.storage_key in outside.bucket.objects
    monkeypatch.setattr(live, "PURGE_DELETED_FILES", True)
    assert purge_deleted_files.run()["purged"] == 1
    assert row.storage_key not in outside.bucket.objects
