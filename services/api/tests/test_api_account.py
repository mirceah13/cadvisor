"""
Account lifecycle: sessions, notification choices, deleting an account,
deleting and restoring an organization, handing over ownership, retention and
the export. See docs/account-lifecycle.md.
"""
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone

from tests.conftest import PASSWORD, Account


def sign_in(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def as_account(client, response):
    body = response.json()
    return Account(client, body["access_token"], body["user"]), body


# ----------------------------------------------------------------- sessions

def test_each_sign_in_is_a_session_that_can_be_ended_from_elsewhere(client, signup):
    first = signup()
    second, tokens = as_account(client, sign_in(client, first.email))

    listed = first.get("/api/v1/auth/sessions").json()
    assert len(listed) == 2 and listed[0]["current"] and not listed[1]["current"]

    assert first.delete(f"/api/v1/auth/sessions/{listed[1]['id']}").status_code == 204
    assert second.get("/api/v1/projects").status_code == 401                      # its access token stopped at once
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    assert first.get("/api/v1/projects").status_code == 200
    assert len(first.get("/api/v1/auth/sessions").json()) == 1
    assert first.delete(f"/api/v1/auth/sessions/{listed[1]['id']}").status_code == 404   # already ended


def test_a_session_belongs_to_one_person(client, signup):
    one, other = signup("One"), signup("Other")
    theirs = other.get("/api/v1/auth/sessions").json()[0]["id"]
    assert one.delete(f"/api/v1/auth/sessions/{theirs}").status_code == 404
    assert other.get("/api/v1/projects").status_code == 200


def test_refresh_stays_in_the_same_session_and_sign_out_ends_it(client, signup):
    account = signup()
    _, tokens = as_account(client, sign_in(client, account.email))
    again = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert again.status_code == 200
    renewed, renewed_tokens = as_account(client, again)
    assert len(account.get("/api/v1/auth/sessions").json()) == 2                  # sign-up and one sign-in, not three

    assert renewed.post("/api/v1/auth/logout").status_code == 204
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": renewed_tokens["refresh_token"]}).status_code == 401
    assert len(account.get("/api/v1/auth/sessions").json()) == 1


def test_changing_the_password_signs_every_other_device_out(client, signup):
    here = signup()
    elsewhere, _ = as_account(client, sign_in(client, here.email))
    third, _ = as_account(client, sign_in(client, here.email))
    assert here.post("/api/v1/auth/sessions/end-others").json() == {"ended": 2}
    assert elsewhere.get("/api/v1/projects").status_code == 401 and third.get("/api/v1/projects").status_code == 401

    again, _ = as_account(client, sign_in(client, here.email))
    changed = here.post("/api/v1/auth/change-password",
                        json={"current_password": PASSWORD, "new_password": "Another-pass-2!"})
    assert changed.status_code == 204
    assert again.get("/api/v1/projects").status_code == 401
    assert here.get("/api/v1/projects").status_code == 200                         # the device that changed it stays


# ------------------------------------------------------------ notifications

def test_a_person_can_turn_a_notification_off(world, member, db, outside):
    from app.models import AnalysisRun, Submission, User
    from app.services import notifications

    reviewer = member(world.owner, "reviewer")
    assert reviewer.get("/api/v1/auth/me/notifications").json() == {
        "reviewer_assigned": True, "analysis_finished": True, "finding_discussed": True, "review_completed": True}
    person = db.query(User).filter(User.email == reviewer.email).one()
    submission = db.query(Submission).filter(Submission.id == world.submission_id).one()
    submission.reviewer_id = person.id
    db.commit()
    run = db.query(AnalysisRun).filter(AnalysisRun.id == world.run_id).one()

    assert reviewer.email in notifications.analysis_finished(db, run)
    saved = reviewer.put("/api/v1/auth/me/notifications", json={"analysis_finished": False})
    assert saved.status_code == 200 and saved.json()["analysis_finished"] is False and saved.json()["review_completed"]
    db.expire_all()
    assert reviewer.email not in notifications.analysis_finished(db, run)


# ------------------------------------------------------- deleting an account

def test_a_member_can_delete_their_account_and_the_records_keep_no_name(client, world, member, db, outside):
    from app.models import AuditLog, OrgMember, User

    person = member(world.owner, "contributor")
    assert person.post("/api/v1/projects", json={"name": "Made by them"}).status_code in (200, 201)
    assert person.post("/api/v1/auth/me/delete", json={"password": "wrong"}).status_code == 400

    done = person.post("/api/v1/auth/me/delete", json={"password": PASSWORD})
    assert done.status_code == 200 and done.json() == {"deleted": True, "organizations_deleted": []}
    assert person.get("/api/v1/projects").status_code in (401, 403)                # signed out everywhere
    assert sign_in(client, person.email).status_code == 401

    row = db.query(User).filter(User.id == person.user["id"]).one()
    assert row.email.endswith("@deleted.invalid") and row.name == "Deleted user" and not row.is_active and row.deleted_at
    assert db.query(OrgMember).filter(OrgMember.user_id == row.id).count() == 0
    assert db.query(AuditLog).filter(AuditLog.action == "account.deleted").one().actor_email == person.email
    assert any(mail["to"] == person.email and "deleted" in mail["subject"] for mail in outside.emails)
    assert len(world.owner.get("/api/v1/projects").json()) == 2                    # their work stays
    # the address is free again
    assert client.post("/api/v1/auth/register", json={
        "email": person.email, "password": PASSWORD, "full_name": "Back", "organization_name": "New"}).status_code == 201


def test_the_last_owner_must_hand_over_or_delete_the_organization_first(client, world, member, db):
    from app.models import Organization

    admin = member(world.owner, "admin")
    refused = world.owner.post("/api/v1/auth/me/delete", json={"password": PASSWORD})
    assert refused.status_code == 409 and "Atelier Alfa" in refused.json()["detail"]
    assert world.owner.get("/api/v1/projects").status_code == 200                  # nothing happened

    members = world.owner.get("/api/v1/organizations/members").json()
    other = next(m for m in members if m["email"] == admin.email)
    assert admin.post("/api/v1/organizations/transfer-ownership",
                      json={"member_id": other["id"], "password": PASSWORD}).status_code == 403
    assert world.owner.post("/api/v1/organizations/transfer-ownership",
                            json={"member_id": other["id"], "password": "wrong"}).status_code == 400
    handed = world.owner.post("/api/v1/organizations/transfer-ownership",
                              json={"member_id": other["id"], "password": PASSWORD})
    assert handed.status_code == 200 and handed.json()["your_role"] == "admin"
    roles = {m["email"]: m["role"] for m in admin.get("/api/v1/organizations/members").json()}
    assert roles == {world.owner.email: "admin", admin.email: "owner"}

    assert world.owner.post("/api/v1/auth/me/delete", json={"password": PASSWORD}).status_code == 200
    assert not db.query(Organization).filter(Organization.name == "Atelier Alfa").one().is_deleted


def test_someone_alone_in_their_organization_takes_it_with_them(client, signup, db):
    from app.models import Organization

    alone = signup("Atelier Solo")
    done = alone.post("/api/v1/auth/me/delete", json={"password": PASSWORD})
    assert done.json()["organizations_deleted"] == ["Atelier Solo"]
    organization = db.query(Organization).filter(Organization.name == "Atelier Solo").one()
    assert organization.is_deleted and organization.purge_after > datetime.now(timezone.utc) + timedelta(days=29)


# -------------------------------------------- deleting an organization

def test_an_owner_deletes_the_organization_and_can_restore_it(client, world, member, db, outside):
    from app.models import AuditLog

    admin = member(world.owner, "admin")
    body = {"password": PASSWORD, "name": "Atelier Alfa"}
    assert admin.post("/api/v1/organizations/current/delete", json=body).status_code == 403
    assert world.owner.post("/api/v1/organizations/current/delete",
                            json={**body, "name": "Something else"}).status_code == 400
    assert world.owner.post("/api/v1/organizations/current/delete",
                            json={**body, "password": "wrong"}).status_code == 400

    done = world.owner.post("/api/v1/organizations/current/delete", json=body)
    assert done.status_code == 200 and done.json()["deleted"] and done.json()["removed_after"]
    assert world.owner.get("/api/v1/projects").status_code in (403, 404)           # gone for everyone, at once
    assert admin.get(f"/api/v1/projects/{world.project_id}").status_code in (403, 404)
    assert world.owner.get("/api/v1/organizations").json() == []
    told = {mail["to"] for mail in outside.emails if "was deleted" in mail["subject"]}
    assert told == {world.owner.email, admin.email}

    # the admin learns why they cannot sign in, and cannot undo it
    refused = sign_in(client, admin.email)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "organization_deleted"
    assert refused.json()["detail"]["can_restore"] is False and refused.json()["detail"]["organization"] == "Atelier Alfa"
    assert client.post("/api/v1/auth/restore-organization",
                       json={"email": admin.email, "password": PASSWORD}).status_code == 404
    assert sign_in(client, world.owner.email).json()["detail"]["can_restore"] is True
    assert client.post("/api/v1/auth/restore-organization",
                       json={"email": world.owner.email, "password": "wrong"}).status_code == 401

    back = client.post("/api/v1/auth/restore-organization", json={"email": world.owner.email, "password": PASSWORD})
    assert back.status_code == 200 and back.json() == {"restored": ["Atelier Alfa"]}
    owner, _ = as_account(client, sign_in(client, world.owner.email))
    assert [p["name"] for p in owner.get("/api/v1/projects").json()] == ["Bloc A"]
    assert sign_in(client, admin.email).status_code == 200
    actions = [a for (a,) in db.query(AuditLog.action).filter(AuditLog.action.like("org.%")).order_by(AuditLog.created_at)]
    assert actions == ["org.deletion_scheduled", "org.restored"]


def test_a_deleted_organization_is_removed_for_good_after_the_wait(client, world, db, outside):
    from app.models import File, Organization, Project, User
    from app.services.storage import StorageService
    from app.tasks.maintenance import purge_organizations

    assert outside.bucket.objects
    world.owner.post("/api/v1/organizations/current/delete", json={"password": PASSWORD, "name": "Atelier Alfa"})
    storage = StorageService()

    assert purge_organizations(db, storage, dry_run=False)["due"] == 0             # still in its waiting period
    later = datetime.now(timezone.utc) + timedelta(days=31)
    preview = purge_organizations(db, storage, dry_run=True, now=later)
    assert preview["due"] == 1 and preview["removed"] == 0 and preview["organizations"] == ["Atelier Alfa"]
    assert db.query(Organization).count() == 1 and outside.bucket.objects

    done = purge_organizations(db, storage, dry_run=False, now=later)
    assert done["removed"] == 1 and done["failed"] == 0
    assert db.query(Organization).count() == 0 and db.query(Project).count() == 0 and db.query(File).count() == 0
    assert not outside.bucket.objects
    assert db.query(User).filter(User.email == world.owner.email).count() == 1     # the person's account stays
    assert sign_in(client, world.owner.email).status_code == 401
    assert client.post("/api/v1/auth/restore-organization",
                       json={"email": world.owner.email, "password": PASSWORD}).status_code == 404


def test_two_organizations_can_have_the_same_name(signup):
    assert signup("Atelier Same").get("/api/v1/projects").status_code == 200
    assert signup("Atelier Same").get("/api/v1/projects").status_code == 200


# ---------------------------------------------------------------- retention

def test_an_organization_sets_how_long_deleted_files_are_kept(world, member, db):
    from app.models import File
    from app.services.storage import StorageService
    from app.tasks.maintenance import purge_files

    current = next(o for o in world.owner.get("/api/v1/organizations").json() if o["is_current"])
    assert current["retention_days"] == 90 and current["retention_is_default"] and current["deletion_wait_days"] == 30
    assert member(world.owner, "reviewer").patch("/api/v1/organizations/current",
                                                 json={"retention_days": 30}).status_code == 403
    assert world.owner.patch("/api/v1/organizations/current", json={"retention_days": 3}).status_code == 422
    saved = world.owner.patch("/api/v1/organizations/current", json={"retention_days": 30})
    assert saved.status_code == 200 and saved.json()["retention_days"] == 30 and not saved.json()["retention_is_default"]

    file = db.query(File).filter(File.id == world.file_id).one()
    file.is_deleted, file.deleted_at = True, datetime.now(timezone.utc) - timedelta(days=45)
    db.commit()
    assert purge_files(db, StorageService(), dry_run=True)["due"] == 1             # 45 days is past this organization's 30

    back = world.owner.patch("/api/v1/organizations/current", json={"retention_days": 0})
    assert back.json()["retention_days"] == 90 and back.json()["retention_is_default"]
    assert purge_files(db, StorageService(), dry_run=True)["due"] == 0             # but not past the default 90


# ------------------------------------------------------------------- export

def test_the_export_holds_the_records_and_the_drawings(world, member, signup, db):
    from app.models import AuditLog

    assert member(world.owner, "reviewer").get("/api/v1/organizations/current/export").status_code == 403
    other = signup("Atelier Beta")
    other.post("/api/v1/projects", json={"name": "Not yours"})

    response = world.owner.get("/api/v1/organizations/current/export")
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = set(archive.namelist())
    assert {"README.txt", "organization.json", "projects.json", "submissions.json", "files.json",
            "analysis_runs.json", "findings.json", "findings.csv", "decisions.json", "audit_log.json"} <= names
    drawings = [n for n in names if n.startswith("files/Bloc A/Faza DTAC/")]
    assert len(drawings) == 1 and len(archive.read(drawings[0])) > 100

    assert [p["name"] for p in json.loads(archive.read("projects.json"))] == ["Bloc A"]
    organization = json.loads(archive.read("organization.json"))[0]
    assert organization["name"] == "Atelier Alfa" and world.owner.email in [m["email"] for m in organization["members"]]
    assert len(json.loads(archive.read("findings.json"))) == 2
    assert archive.read("findings.csv").decode("utf-8-sig").count("\n") == 3      # a heading and two findings
    everything = b"".join(archive.read(n) for n in names if n.endswith(".json"))
    for secret in (b"Not yours", b"password", b"storage_key", b"invite_token"):
        where = [n for n in names if n.endswith(".json") and secret in archive.read(n)]
        assert not where, f"{secret!r} is in {where}"
    assert db.query(AuditLog).filter(AuditLog.action == "org.exported").one().details["files"] == 1
