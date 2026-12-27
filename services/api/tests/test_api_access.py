"""
Who may call what. These tests read the route table, so an endpoint added
later is covered without anyone remembering to write a test for it.
"""
import inspect
import uuid

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

# Reachable without signing in, by design
PUBLIC = {
    ("GET", "/"), ("GET", "/health"), ("GET", "/health/ready"),
    # For monitoring: says only whether a worker answers and how many tasks wait
    ("GET", "/health/worker"),
    ("POST", "/api/v1/auth/register"), ("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/verify-email"), ("POST", "/api/v1/auth/forgot-password"),
    ("POST", "/api/v1/auth/reset-password"),
    # Takes the email and password itself: nobody can be signed in to a deleted organization
    ("POST", "/api/v1/auth/restore-organization"),
    ("GET", "/api/v1/organizations/invitations/lookup"), ("POST", "/api/v1/organizations/invitations/accept"),
    ("GET", "/api/v1/billing/tiers"),
    # The payment provider calls this; it is believed only with the provider's signature (test_api_billing)
    ("POST", "/api/v1/billing/webhook"),
}

# Signed-in routes that change something without a role check from app.core.rbac.require,
# and why that is right. A new one must be added here on purpose, or given a role check.
WRITES_WITHOUT_ROLE_CHECK = {
    ("POST", "/api/v1/auth/switch-organization"): "acts on the caller's own session",
    ("POST", "/api/v1/auth/logout"): "acts on the caller's own session",
    ("POST", "/api/v1/auth/change-password"): "acts on the caller's own account",
    ("PUT", "/api/v1/auth/me/language"): "acts on the caller's own account",
    ("PUT", "/api/v1/auth/me/notifications"): "acts on the caller's own account",
    ("POST", "/api/v1/auth/me/delete"): "acts on the caller's own account, after their password",
    ("DELETE", "/api/v1/auth/sessions/{session_id}"): "acts on the caller's own sessions",
    ("POST", "/api/v1/auth/sessions/end-others"): "acts on the caller's own sessions",
    ("POST", "/api/v1/organizations"): "any signed-in user may found an organization",
    ("PATCH", "/api/v1/organizations/members/{member_id}"): "role checked in the handler (test_team_changes_need_the_right_role)",
    ("DELETE", "/api/v1/organizations/members/{member_id}"): "role checked in the handler (test_team_changes_need_the_right_role)",
    ("POST", "/api/v1/organizations/invitations"): "role checked in the handler (test_team_changes_need_the_right_role)",
    ("DELETE", "/api/v1/organizations/invitations/{invitation_id}"): "role checked in the handler (test_team_changes_need_the_right_role)",
    ("POST", "/api/v1/kb/search"): "a search; reads only",
    ("POST", "/api/v1/billing/usage-events"): "analytics only; plan limits are counted from real rows, not from these",
    ("POST", "/api/v1/reports/generate"): "renders a report of an existing run; changes no data",
    ("POST", "/api/v1/reports/batch-generate"): "renders reports of existing runs; changes no data",
}


def routes():
    from app.main import app
    out = []
    declared = []
    for route in app.routes:
        # A router included under a prefix is one entry holding its routes; older versions list them flat
        declared.extend(route.effective_route_contexts() if hasattr(route, "effective_route_contexts") else [route])
    for route in declared:
        if not hasattr(route, "dependant"):
            continue
        calls = []

        def walk(dependant):
            for sub in dependant.dependencies:
                calls.append(sub.call)
                walk(sub)
        walk(route.dependant)
        names = {getattr(c, "__qualname__", type(c).__name__) for c in calls}
        permissions = [inspect.getclosurevars(c).nonlocals.get("permission") for c in calls
                       if getattr(c, "__qualname__", "") == "require.<locals>.checker"]
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            out.append({
                "method": method, "path": route.path, "key": (method, route.path),
                "signed_in": bool(names & {"get_current_user", "HTTPBearer"}),
                "permission": next((p for p in permissions if p), None),
                "role_checked": bool(permissions),
            })
    return out


def url(path):
    """The path with every {id} filled by an id that does not exist."""
    out = path
    while "{" in out:
        start, end = out.index("{"), out.index("}")
        name = out[start + 1:end]
        out = out[:start] + ("projects" if name == "limit_type" else str(uuid.uuid4())) + out[end + 1:]
    return out


def test_every_route_is_public_on_purpose_or_needs_a_sign_in():
    unprotected = {r["key"] for r in routes() if not r["signed_in"]}
    assert unprotected == PUBLIC, f"routes open to anyone changed: {sorted(unprotected ^ PUBLIC)}"


def test_every_write_has_a_role_check_or_a_stated_reason():
    bare = {r["key"] for r in routes()
            if r["signed_in"] and r["method"] != "GET" and not r["permission"]}
    # a route with a plan-limit check but no permission still counts as bare
    assert bare == set(WRITES_WITHOUT_ROLE_CHECK), (
        f"writes without a role check changed: {sorted(bare ^ set(WRITES_WITHOUT_ROLE_CHECK))}")


def test_nothing_answers_without_a_token(client):
    for route in routes():
        if route["key"] in PUBLIC:
            continue
        response = client.request(route["method"], url(route["path"]), json={})
        assert response.status_code in (401, 403), f"{route['key']} answered {response.status_code} without a token"


def test_a_bad_or_refresh_token_is_not_a_sign_in(client, signup):
    account = signup()
    assert client.get("/api/v1/projects", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": account.email, "password": "Test-pass-1!"}).json()
    refresh = {"Authorization": f"Bearer {login['refresh_token']}"}
    assert client.get("/api/v1/projects", headers=refresh).status_code == 401
    assert account.get("/api/v1/projects").status_code == 200
    assert account.post("/api/v1/auth/logout").status_code == 204
    assert account.get("/api/v1/projects").status_code == 401          # the token was revoked


def test_a_viewer_can_read_and_can_change_nothing(signup, member):
    viewer = member(signup(), "viewer")
    assert viewer.get("/api/v1/projects").status_code == 200
    checked = 0
    for route in routes():
        if not route["permission"]:
            continue
        response = viewer.request(route["method"], url(route["path"]), json={})
        assert response.status_code == 403, (
            f"a viewer got {response.status_code} from {route['key']} (needs {route['permission']})")
        checked += 1
    assert checked >= 25


@pytest.mark.parametrize("role, allowed, refused", [
    ("contributor", ["project:create", "submission:create", "submission:analyze"], ["finding:review", "project:delete", "kb:create"]),
    ("reviewer", ["finding:review", "project:update"], ["project:delete", "submission:delete", "kb:create", "org:manage_billing"]),
    ("admin", ["project:delete", "kb:create", "submission:delete"], ["org:manage_billing"]),
    ("owner", ["org:manage_billing", "project:delete"], []),
])
def test_each_role_is_stopped_exactly_where_the_matrix_says(signup, member, role, allowed, refused):
    account = signup() if role == "owner" else member(signup(), role)
    by_permission = {}
    for route in routes():
        if route["permission"]:
            by_permission.setdefault(route["permission"], route)
    for permission in refused:
        route = by_permission[permission]
        assert account.request(route["method"], url(route["path"]), json={}).status_code == 403, (role, permission)
    for permission in allowed:
        route = by_permission[permission]
        # past the role check: the request then fails on its empty body or unknown id, never on the role
        assert account.request(route["method"], url(route["path"]), json={}).status_code != 403, (role, permission)


def test_team_changes_need_the_right_role(signup, member, world, upgrade):
    upgrade(world.owner)                 # the trial allows three people
    viewer, reviewer, admin = (member(world.owner, r) for r in ("viewer", "reviewer", "admin"))
    members = {m["email"]: m for m in world.owner.get("/api/v1/organizations/members").json()}
    target = members[viewer.email]["id"]

    for account in (viewer, reviewer):
        assert account.post("/api/v1/organizations/invitations",
                            json={"email": "new@example.com", "role": "viewer"}).status_code == 403
        assert account.patch(f"/api/v1/organizations/members/{target}", json={"role": "admin"}).status_code == 403
        assert account.delete(f"/api/v1/organizations/members/{target}").status_code == 403

    # an admin may invite and promote below their own rank, but not create owners or remove people
    assert admin.post("/api/v1/organizations/invitations",
                      json={"email": "new@example.com", "role": "reviewer"}).status_code == 201
    assert admin.post("/api/v1/organizations/invitations",
                      json={"email": "boss@example.com", "role": "owner"}).status_code == 403
    assert admin.patch(f"/api/v1/organizations/members/{target}", json={"role": "contributor"}).status_code == 200
    assert admin.patch(f"/api/v1/organizations/members/{target}", json={"role": "admin"}).status_code == 403
    assert admin.delete(f"/api/v1/organizations/members/{target}").status_code == 403
    assert world.owner.delete(f"/api/v1/organizations/members/{target}").status_code == 204
    # the last owner cannot be demoted or removed
    assert world.owner.patch(f"/api/v1/organizations/members/{world.member_id}", json={"role": "admin"}).status_code in (400, 409)
    assert world.owner.delete(f"/api/v1/organizations/members/{world.member_id}").status_code in (400, 409)
