"""Accounts: registering, signing in, tokens, passwords, invitations and switching organization."""
import re

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

from tests.conftest import PASSWORD  # noqa: E402

NEW_PASSWORD = "Other-pass-2?"


def token_in(emails, to, kind):
    """The one-time token from the last email of this kind sent to this address."""
    for mail in reversed(emails):
        found = re.search(rf"/auth/{kind}\?token=([\w\-]+)", mail["html"])
        if mail["to"] == to and found:
            return found.group(1)
    raise AssertionError(f"no {kind} email was sent to {to}: {[(m['to'], m['subject']) for m in emails]}")


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_registering_makes_an_owner_on_a_trial(signup, db):
    from app.models import Subscription
    account = signup("Birou de Arhitectura")
    assert account.user["role"] == "owner"
    subscription = db.query(Subscription).one()
    assert subscription.plan == "trial" and subscription.trial_ends_at is not None
    assert "password" not in str(account.user).lower()


def test_registering_refuses_a_used_email_and_a_weak_password(client, signup):
    account = signup()
    body = {"email": account.email, "password": PASSWORD, "full_name": "X", "organization_name": "Y"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 400
    for weak in ("short1!", "alllowercase1!", "NoDigits!!", "NoSpecial11"):
        body = {"email": "fresh@example.com", "password": weak, "full_name": "X", "organization_name": "Y"}
        assert client.post("/api/v1/auth/register", json=body).status_code == 422, weak


def test_a_wrong_password_is_refused_and_five_of_them_lock_the_account(client, signup):
    account = signup()
    assert login(client, account.email).status_code == 200
    for _ in range(5):
        wrong = login(client, account.email, "Wrong-pass-9!")
        assert wrong.status_code == 401
        assert wrong.json()["detail"] == "Invalid email or password"
    assert login(client, account.email).status_code == 429          # even the right password now waits
    # an address nobody registered answers the same way as a wrong password
    assert login(client, "nobody@example.com").json()["detail"] == "Invalid email or password"


def test_a_refresh_token_works_once(client, signup):
    account = signup()
    tokens = login(client, account.email).json()
    renewed = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert renewed.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {renewed.json()['access_token']}"}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": "junk"}).status_code == 401


def test_the_emailed_link_verifies_the_address_once(client, signup, outside):
    account = signup()
    assert account.get("/api/v1/auth/me").json()["email_verified"] is False
    token = token_in(outside.emails, account.email, "verify-email")
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert account.get("/api/v1/auth/me").json()["email_verified"] is True
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 400


def test_a_forgotten_password_is_reset_by_the_emailed_link(client, signup, outside):
    account = signup()
    sent = len(outside.emails)
    assert client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"}).status_code == 204
    assert len(outside.emails) == sent                       # no mail, and the same answer: no way to probe for accounts
    assert client.post("/api/v1/auth/forgot-password", json={"email": account.email}).status_code == 204
    token = token_in(outside.emails, account.email, "reset-password")

    assert client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "weak"}).status_code == 422
    assert client.post("/api/v1/auth/reset-password", json={"token": "x" * 43, "new_password": NEW_PASSWORD}).status_code == 400
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}).status_code == 200
    assert login(client, account.email).status_code == 401
    assert login(client, account.email, NEW_PASSWORD).status_code == 200
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": PASSWORD}).status_code == 400


def test_an_expired_reset_link_is_refused(client, signup, outside, db):
    from datetime import datetime, timedelta, timezone
    from app.models import User
    account = signup()
    client.post("/api/v1/auth/forgot-password", json={"email": account.email})
    token = token_in(outside.emails, account.email, "reset-password")
    user = db.query(User).filter(User.email == account.email).one()
    user.password_reset_token_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}).status_code == 400
    assert login(client, account.email).status_code == 200


def test_changing_the_password_needs_the_current_one(client, signup, outside):
    account = signup()
    wrong = account.post("/api/v1/auth/change-password", json={"current_password": "Wrong-pass-9!", "new_password": NEW_PASSWORD})
    assert wrong.status_code == 400
    done = account.post("/api/v1/auth/change-password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD})
    assert done.status_code == 204
    assert login(client, account.email).status_code == 401
    assert login(client, account.email, NEW_PASSWORD).status_code == 200
    assert outside.emails[-1]["to"] == account.email          # the owner of the account is told


def test_a_deactivated_user_is_signed_out_everywhere(client, signup, db):
    from app.models import User
    account = signup()
    db.query(User).filter(User.email == account.email).update({"is_active": False})
    db.commit()
    assert account.get("/api/v1/projects").status_code in (401, 403)
    assert login(client, account.email).status_code == 401


def test_an_invited_person_joins_with_the_invited_role(client, signup, outside, world):
    owner = world.owner
    invited = owner.post("/api/v1/organizations/invitations", json={"email": "Ana@Example.com", "role": "reviewer"})
    assert invited.status_code == 201, invited.text
    token = token_in(outside.emails, "ana@example.com", "accept-invite")

    shown = client.get("/api/v1/organizations/invitations/lookup", params={"token": token})
    assert shown.status_code == 200
    assert shown.json() == {"organization": "Atelier Alfa", "email": "ana@example.com", "role": "reviewer", "has_account": False}

    # a new account needs a name and a password that passes the policy
    assert client.post("/api/v1/organizations/invitations/accept", json={"token": token}).status_code == 400
    weak = client.post("/api/v1/organizations/invitations/accept", json={"token": token, "full_name": "Ana", "password": "weak"})
    assert weak.status_code == 422
    accepted = client.post("/api/v1/organizations/invitations/accept",
                           json={"token": token, "full_name": "Ana", "password": PASSWORD})
    assert accepted.status_code == 200 and accepted.json()["account_created"] is True
    assert client.post("/api/v1/organizations/invitations/accept",
                       json={"token": token, "full_name": "Eve", "password": PASSWORD}).status_code in (400, 404)

    session = login(client, "ana@example.com").json()
    assert session["user"]["role"] == "reviewer"
    ana = {"Authorization": f"Bearer {session['access_token']}"}
    assert "Bloc A" in client.get("/api/v1/projects", headers=ana).text                   # sees the team's work
    assert client.delete(f"/api/v1/projects/{world.project_id}", headers=ana).status_code == 403   # within her role


def test_a_cancelled_or_expired_invitation_no_longer_works(client, signup, outside, db):
    from datetime import datetime, timedelta, timezone
    from app.models import OrgMember, OrgMemberStatus
    owner = signup()
    first = owner.post("/api/v1/organizations/invitations", json={"email": "one@example.com", "role": "viewer"}).json()
    token = token_in(outside.emails, "one@example.com", "accept-invite")
    assert owner.delete(f"/api/v1/organizations/invitations/{first['id']}").status_code == 204
    assert client.get("/api/v1/organizations/invitations/lookup", params={"token": token}).status_code in (400, 404)

    owner.post("/api/v1/organizations/invitations", json={"email": "two@example.com", "role": "viewer"})
    token = token_in(outside.emails, "two@example.com", "accept-invite")
    db.query(OrgMember).filter(OrgMember.status == OrgMemberStatus.INVITED).update(
        {"invite_expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)})
    db.commit()
    assert client.post("/api/v1/organizations/invitations/accept",
                       json={"token": token, "full_name": "Two", "password": PASSWORD}).status_code in (400, 404)
    assert login(client, "two@example.com").status_code == 401


def test_a_suspended_member_loses_access_at_once(signup, member, world, upgrade):
    upgrade(world.owner)
    reviewer = member(world.owner, "reviewer")
    assert reviewer.get(f"/api/v1/projects/{world.project_id}").status_code == 200
    target = next(m["id"] for m in world.owner.get("/api/v1/organizations/members").json() if m["email"] == reviewer.email)
    assert world.owner.patch(f"/api/v1/organizations/members/{target}", json={"status": "suspended"}).status_code == 200
    assert reviewer.get(f"/api/v1/projects/{world.project_id}").status_code in (401, 403, 404)
    assert "Bloc A" not in reviewer.get("/api/v1/projects").text


def test_someone_in_two_organizations_sees_one_at_a_time(client, signup, outside, world):
    other = signup("Atelier Beta")
    other.post("/api/v1/projects", json={"name": "Vila B"})
    world.owner.post("/api/v1/organizations/invitations", json={"email": other.email, "role": "viewer"})
    token = token_in(outside.emails, other.email, "accept-invite")
    accepted = client.post("/api/v1/organizations/invitations/accept", json={"token": token})
    assert accepted.status_code == 200 and accepted.json()["account_created"] is False

    assert "Vila B" in other.get("/api/v1/projects").text and "Bloc A" not in other.get("/api/v1/projects").text
    switched = other.post("/api/v1/auth/switch-organization", json={"organization_id": world.org_id})
    assert switched.status_code == 200 and switched.json()["user"]["role"] == "viewer"
    there = {"Authorization": f"Bearer {switched.json()['access_token']}"}
    listing = client.get("/api/v1/projects", headers=there).text
    assert "Bloc A" in listing and "Vila B" not in listing
    # the role there applies there: an owner at home, a viewer here
    assert client.post("/api/v1/projects", headers=there, json={"name": "x"}).status_code == 403
    assert other.post("/api/v1/projects", json={"name": "Vila C"}).status_code in (200, 201)
