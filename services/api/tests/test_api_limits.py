"""Plan limits: what a trial allows, what happens when it ends, and who may change the plan."""
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")


def subscription_of(db, account):
    from app.models import OrgMember, Subscription, User
    user = db.query(User).filter(User.email == account.email).one()
    org_id = db.query(OrgMember).filter(OrgMember.user_id == user.id).first().org_id
    return db.query(Subscription).filter(Subscription.org_id == org_id).one()


def set_limits(db, account, **limits):
    from sqlalchemy.orm import attributes
    subscription = subscription_of(db, account)
    subscription.limits = {**(subscription.limits or {}), **limits}
    attributes.flag_modified(subscription, "limits")
    db.commit()


def refused(response, limit):
    assert response.status_code == 402, f"{response.status_code}: {response.text[:200]}"
    assert response.headers["x-limit-type"] == limit
    return True


def test_a_trial_stops_at_three_projects(signup):
    owner = signup()
    for name in ("Unu", "Doi", "Trei"):
        assert owner.post("/api/v1/projects", json={"name": name}).status_code in (200, 201)
    assert refused(owner.post("/api/v1/projects", json={"name": "Patru"}), "projects")
    assert "Patru" not in owner.get("/api/v1/projects").text
    # deleting one frees the place
    first = owner.get("/api/v1/projects").json()
    first = (first.get("items") or first.get("projects")) if isinstance(first, dict) else first
    assert owner.delete(f"/api/v1/projects/{first[0]['id']}").status_code in (200, 204)
    assert owner.post("/api/v1/projects", json={"name": "Patru"}).status_code in (200, 201)


def test_an_ended_trial_can_read_but_not_add(world, db):
    subscription = subscription_of(db, world.owner)
    subscription.trial_ends_at = datetime.now(timezone.utc) - timedelta(days=1)
    db.commit()
    assert refused(world.owner.post("/api/v1/projects", json={"name": "Nou"}), "projects")
    assert refused(world.owner.post("/api/v1/submissions", json={"name": "x", "project_id": world.project_id}),
                   "submissions_per_month")
    assert refused(world.owner.post("/api/v1/analysis/start", json={"submission_id": world.submission_id}), "analysis_per_day")
    assert refused(world.owner.post("/api/v1/organizations/invitations", json={"email": "a@example.com", "role": "viewer"}),
                   "team_members")
    # the work already done stays readable, and the report can still be taken
    assert world.owner.get(f"/api/v1/projects/{world.project_id}").status_code == 200
    assert world.owner.get(f"/api/v1/analysis/submissions/{world.submission_id}/findings").status_code == 200
    assert world.owner.get(f"/api/v1/files/{world.file_id}/download").status_code == 200
    usage = world.owner.get("/api/v1/billing/usage")
    assert usage.status_code == 200


def test_the_team_size_counts_pending_invitations(signup):
    owner = signup()                                  # a trial allows three people, the owner included
    for email in ("a@example.com", "b@example.com"):
        assert owner.post("/api/v1/organizations/invitations", json={"email": email, "role": "viewer"}).status_code == 201
    assert refused(owner.post("/api/v1/organizations/invitations", json={"email": "c@example.com", "role": "viewer"}),
                   "team_members")
    # inviting the same address again renews the invitation and takes no new place
    assert owner.post("/api/v1/organizations/invitations", json={"email": "a@example.com", "role": "reviewer"}).status_code == 201


def test_analyses_per_day_and_file_size_are_capped(world, db, outside):
    set_limits(db, world.owner, max_analysis_per_day=2)          # the fixture's run counts as one
    start = {"submission_id": world.submission_id, "check_types": ["fire_safety"]}
    assert world.owner.post("/api/v1/analysis/start", json=start).status_code == 200
    outside.run("run_compliance_analysis")
    assert refused(world.owner.post("/api/v1/analysis/start", json=start), "analysis_per_day")

    set_limits(db, world.owner, max_file_size_mb=0.00001)
    stored = len(outside.bucket.objects)
    upload = world.owner.post("/api/v1/files/upload", files={"file": ("big.dxf", b"0" * 5000, "application/dxf")},
                              data={"submission_id": world.submission_id})
    assert refused(upload, "file_size_mb")
    assert len(outside.bucket.objects) == stored


def test_only_the_owner_changes_the_plan_and_upgrading_lifts_the_limits(signup, member, db):
    owner = signup()
    admin = member(owner, "admin")
    assert admin.post("/api/v1/billing/upgrade", json={"tier": "pro"}).status_code == 403
    assert admin.post("/api/v1/billing/cancel").status_code == 403
    assert admin.get("/api/v1/billing/subscription").status_code == 200           # everyone may see the plan

    assert owner.post("/api/v1/billing/upgrade", json={"tier": "platinum"}).status_code in (400, 422)
    assert owner.post("/api/v1/billing/upgrade", json={"tier": "pro"}).status_code == 200
    for n in range(5):
        assert owner.post("/api/v1/projects", json={"name": f"P{n}"}).status_code in (200, 201)
    assert subscription_of(db, owner).plan == "pro"

    assert owner.post("/api/v1/billing/cancel").status_code == 200
    db.expire_all()
    assert subscription_of(db, owner).cancel_at_period_end is True
    assert owner.post("/api/v1/projects", json={"name": "still paid for"}).status_code in (200, 201)


def test_the_usage_figures_match_what_exists(world):
    usage = world.owner.get("/api/v1/billing/usage").json()
    text = str(usage)
    assert world.owner.get("/api/v1/billing/check-limit/projects").status_code == 200
    assert world.owner.get("/api/v1/billing/check-limit/nonsense").status_code in (200, 400, 404)
    assert "projects" in text and "team_members" in text
    projects = usage.get("usage", usage).get("projects", {})
    current = projects.get("current", projects.get("used")) if isinstance(projects, dict) else projects
    assert current == 1
