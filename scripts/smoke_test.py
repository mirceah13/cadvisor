"""
End-to-end smoke test for a running local stack (make up, then: make smoke).

Registers two throwaway organizations and checks that the API works and that
tenant isolation, upload validation, SSRF protection, password reset, roles,
invitations and plan limits hold. Needs the local mail catcher (Mailpit).
The throwaway accounts are deleted at the end. Local development only.
"""
import json, sys, urllib.request, urllib.error, uuid, subprocess, secrets
B="http://localhost:8000/api/v1"
def call(m, path, tok=None, body=None, raw=None, headers=None):
    h={"Content-Type":"application/json"} if raw is None else {}
    h.update(headers or {})
    if tok: h["Authorization"]="Bearer "+tok
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r=urllib.request.Request(B+path, data=data, method=m, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=60) as x: return x.status, json.loads(x.read() or b"null")
    except urllib.error.HTTPError as e:
        t=e.read()
        try: return e.code, json.loads(t)
        except Exception: return e.code, t[:200]
ok=True
def check(name, got, want):
    global ok
    good = got in want if isinstance(want,(list,tuple)) else got==want
    ok &= good; print(("PASS" if good else "FAIL"), name, "->", got)
def same(name, got, want):
    """Exact comparison (check() treats a list or tuple as 'any of these')."""
    global ok
    good = got == want
    ok &= good; print(("PASS" if good else "FAIL"), name, "->", got)
tag=uuid.uuid4().hex[:8]; pw="Tt1!"+secrets.token_urlsafe(12)

def cleanup():
    """Delete the throwaway organizations and users, even if a check crashed."""
    like = f"smoke-_-{tag}@example.com"
    subprocess.run(["docker","exec","cadvisor-postgres","sh","-c",
        "psql -q -U \"$POSTGRES_USER\" -d \"$POSTGRES_DB\" -c \""
        f"delete from organizations where name like 'Smoke _ {tag}'; "
        f"delete from users where email like '{like}';\""], check=False)

import atexit
atexit.register(cleanup)

users={}
for u in "ab":
    s,d=call("POST","/auth/register",body={"email":f"smoke-{u}-{tag}@example.com","password":pw,"full_name":"Smoke "+u,"organization_name":f"Smoke {u} {tag}"})
    check(f"register {u}", s, [200,201]); users[u]=d
    if s == 429:
        sys.exit("Registration is rate limited (RATE_LIMIT_AUTH_PER_MINUTE). Wait a minute and run again.")
A,Bt=users["a"]["access_token"],users["b"]["access_token"]
s,p=call("POST","/projects",A,{"name":"Smoke project"}); check("A creates project", s, [200,201])
s,sub=call("POST","/submissions",A,{"name":"Smoke sub","project_id":p["id"]}); check("A creates submission", s, [200,201])
sid=sub["id"]
check("A reads own submission", call("GET",f"/submissions/{sid}",A)[0], 200)
check("B cannot read A's submission", call("GET",f"/submissions/{sid}",Bt)[0], 404)
check("refresh token rejected as bearer", call("GET","/projects",users["a"]["refresh_token"])[0], 401)
check("access token still works", call("GET","/projects",A)[0], 200)
s,d=call("POST","/auth/refresh",body={"refresh_token":users["a"]["refresh_token"]}); check("refresh flow works", s, 200)
# multipart upload
def upload(tok, sub_id, fname=b"..%2F../evil name?.txt"):
    bd="----b"+tag
    sub_part = f"--{bd}\r\nContent-Disposition: form-data; name=\"submission_id\"\r\n\r\n{sub_id}\r\n" if sub_id else ""
    body=(f"{sub_part}--{bd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"../../evil name?.txt\"\r\nContent-Type: text/plain\r\n\r\nhello\r\n--{bd}--\r\n").encode()
    return call("POST","/files/upload",tok,raw=body,headers={"Content-Type":"multipart/form-data; boundary="+bd})
check("B cannot upload into A's submission", upload(Bt,sid)[0], 404)
s,f=upload(A,sid); check("A uploads to own submission", s, 200)
print("   stored as:", f.get("filename"), "|", f.get("storage_key","").split("/uploads/")[-1])
check("upload with bad submission id", upload(A,"not-a-uuid")[0], 422)
akey=f["storage_key"]
check("B cannot register A's object", call("POST","/files/complete-upload",Bt,{"storage_key":akey,"filename":"x.txt","mime_type":"text/plain","size":5,"sha256":"0"*64})[0], 400)
check("KB url to internal host refused", call("POST","/kb/sources",A,{"title":"t","source_type":"url","category":"standard","url":"http://minio:9000/minio/health/live"})[0], 400)
check("KB url to metadata IP refused", call("POST","/kb/sources",A,{"title":"t","source_type":"url","category":"standard","url":"http://169.254.169.254/latest/meta-data/"})[0], 400)
check("KB url file scheme refused", call("POST","/kb/sources",A,{"title":"t","source_type":"url","category":"standard","url":"file:///etc/passwd"})[0], 400)
check("B cannot ingest A's file into KB", call("POST","/kb/sources",Bt,{"title":"t","source_type":"document","category":"standard","file_id":f["id"]})[0], 404)
check("B cannot read A's findings via run id", call("GET",f"/analysis/submissions/{sid}/findings",Bt)[0], 404)
# password reset
email=f"smoke-a-{tag}@example.com"
check("forgot-password", call("POST","/auth/forgot-password",body={"email":email})[0], [200,202,204])
check("weak password gives 422 not 500", call("POST","/auth/reset-password",body={"token":"x","new_password":"weakpassword"})[0], 422)
tok=subprocess.run(["docker","exec","cadvisor-postgres","sh","-c",f"psql -U \"$POSTGRES_USER\" -d \"$POSTGRES_DB\" -Atc \"select password_reset_token from users where email='{email}'\""],capture_output=True,text=True).stdout.strip()
pw2="Nn2!"+secrets.token_urlsafe(12)
s,d=call("POST","/auth/reset-password",body={"token":tok,"new_password":pw2}); check("reset-password with valid token", s, 200)
if s!=200: print("   ", d)
check("login with new password", call("POST","/auth/login",body={"email":email,"password":pw2})[0], 200)
# ---- Billing -----------------------------------------------------------
s,d=call("GET","/billing/subscription",A); check("billing: subscription", s, 200)
check("billing: new org is on trial", d.get("plan"), "trial")
s,d=call("GET","/billing/usage",A); check("billing: usage", s, 200)
check("billing: usage counts the project", d.get("projects_used"), 1)
check("billing: tiers are public data", call("GET","/billing/tiers")[0], 200)
s,d=call("POST","/billing/upgrade",A,{"tier":"pro"}); check("billing: upgrade to pro", s, 200)
check("billing: plan is now pro", call("GET","/billing/subscription",A)[1].get("plan"), "pro")
check("billing: downgrade refused", call("POST","/billing/upgrade",A,{"tier":"trial"})[0], 400)
s,d=call("POST","/billing/cancel",A); check("billing: cancel", s, 200)
check("billing: cancel flag set", call("GET","/billing/subscription",A)[1].get("cancel_at_period_end"), True)
check("billing: track usage event", call("POST","/billing/usage-events",A,{"event_type":"api_call","metadata":{"k":"v"}})[0], 200)
s,d=call("GET","/billing/usage-history",A); check("billing: usage history", s, 200)
check("billing: history has the events", d.get("count",0) >= 2, True)
check("billing: B is unaffected (still trial)", call("GET","/billing/subscription",Bt)[1].get("plan"), "trial")
check("billing: check-limit", call("GET","/billing/check-limit/projects",A)[1].get("allowed"), True)

# ---- Seed a completed analysis run with findings for org A -------------------
def psql(sql):
    return subprocess.run(["docker","exec","-i","cadvisor-postgres","sh","-c",
        "psql -q -At -v ON_ERROR_STOP=1 -U \"$POSTGRES_USER\" -d \"$POSTGRES_DB\""],
        input=sql, capture_output=True, text=True)
run_id, f1, f2 = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
ev = json.dumps({"title":"Ușă <EI 60> & țeavă","description":"Diacritics and markup must not break the PDF",
                 "location":"Etaj 1","recommendation":"Verify the door rating"}).replace("'", "''")
r = psql(f"""
insert into analysis_runs (id, submission_id, org_id, status, total_findings, critical_findings)
  select '{run_id}', s.id, p.org_id, 'completed', 2, 1 from submissions s join projects p on p.id = s.project_id where s.id = '{sid}';
insert into findings (id, analysis_run_id, category, severity, status, statement, confidence, evidence) values
  ('{f1}', '{run_id}', 'fire_safety', 'critical', 'pending', 'Door rating below requirement', 0.9, '{ev}'::jsonb),
  ('{f2}', '{run_id}', 'fire_safety', 'info', 'pending', 'Evacuation distance annotated', 0.8, '{ev}'::jsonb);
""")
check("seed analysis run", r.returncode, 0)

def raw(path, tok, method="GET", body=None):
    h={"Authorization":"Bearer "+tok}
    if body is not None: h["Content-Type"]="application/json"
    rq=urllib.request.Request(B+path, data=json.dumps(body).encode() if body is not None else None, method=method, headers=h)
    try:
        with urllib.request.urlopen(rq, timeout=120) as x: return x.status, x.read()
    except urllib.error.HTTPError as e: return e.code, e.read()

# ---- Reports ---------------------------------------------------------------
s,d=call("GET","/reports",A); check("reports: list", s, 200)
same("reports: A sees its run", [r_["id"] for r_ in d], [run_id])
same("reports: B sees none", call("GET","/reports",Bt)[1], [])
s,pdf=raw(f"/reports/{run_id}/download",A); check("reports: download", s, 200)
check("reports: body is a PDF", pdf[:5], b"%PDF-")
check("reports: B cannot download A's report", raw(f"/reports/{run_id}/download",Bt)[0], 404)
s,pdf=raw("/reports/generate",A,"POST",{"analysis_run_id":run_id,"async_generation":False,"options":{"severity_levels":["critical"]}})
same("reports: synchronous generate", (s, pdf[:5]), (200, b"%PDF-"))
check("reports: B cannot generate for A's run", call("POST","/reports/generate",Bt,{"analysis_run_id":run_id})[0], 404)
check("reports: bad run id is a 422", call("POST","/reports/generate",A,{"analysis_run_id":"12"})[0], 422)
s,d=call("POST","/reports/generate",A,{"analysis_run_id":run_id}); check("reports: queue background generate", s, 200)
import time
state={}
for _ in range(30):
    s,state=call("GET",f"/reports/task/{d['task_id']}",A)
    if state.get("status") in ("completed","failed"): break
    time.sleep(1)
check("reports: background task completes", state.get("status"), "completed")
check("reports: B cannot read A's task", call("GET",f"/reports/task/{d['task_id']}",Bt)[0], 404)

# ---- Findings and review feedback -------------------------------------------
s,d=call("GET",f"/analysis/submissions/{sid}/findings/summary",A); check("findings: summary", s, 200)
same("findings: summary counts", (d.get("total"), d.get("by_severity")), (2, {"critical":1,"info":1}))
s,d=call("PATCH",f"/analysis/findings/{f1}",A,{"recommendation":"Replace the door"}); check("findings: update", s, 200)
check("findings: recommendation saved", d.get("recommendation"), "Replace the door")
check("findings: B cannot update A's finding", call("PATCH",f"/analysis/findings/{f1}",Bt,{"status":"accepted"})[0], 404)
check("findings: B cannot reanalyze A's submission", call("POST",f"/analysis/submissions/{sid}/reanalyze",Bt)[0], 404)
s,d=call("POST","/feedback/feedback",A,{"finding_id":f1,"action":"accept","notes":"confirmed on site"}); check("feedback: accept", s, 201)
check("feedback: finding becomes accepted", d.get("finding_status"), "accepted")
check("feedback: modify needs a statement", call("POST","/feedback/feedback",A,{"finding_id":f1,"action":"modify"})[0], 400)
check("feedback: unknown action is a 422", call("POST","/feedback/feedback",A,{"finding_id":f1,"action":"nope"})[0], 422)
check("feedback: B cannot review A's finding", call("POST","/feedback/feedback",Bt,{"finding_id":f1,"action":"reject"})[0], 404)
s,d=call("GET",f"/feedback/findings/{f1}/feedback",A); same("feedback: list for finding", (s, len(d)), (200, 1))
check("feedback: B cannot list A's feedback", call("GET",f"/feedback/findings/{f1}/feedback",Bt)[0], 404)
s,d=call("PUT",f"/feedback/findings/{f2}/status",A,{"status":"needs_info","comment":"which door?"}); same("feedback: set status", (s, d.get("status")), (200, "needs_info"))
s,d=call("POST","/feedback/findings/bulk-update",A,{"finding_ids":[f1,f2],"status":"rejected"}); same("feedback: bulk update", (s, d.get("updated_count")), (200, 2))
check("feedback: B cannot bulk-update A's findings", call("POST","/feedback/findings/bulk-update",Bt,{"finding_ids":[f1],"status":"accepted"})[0], 404)
s,d=call("GET","/feedback/feedback/statistics",A); check("feedback: statistics", s, 200)
same("feedback: statistics add up", (d.get("total_findings"), d.get("by_status"), d.get("total_feedback")), (2, {"rejected":2}, 4))
check("feedback: B statistics are empty", call("GET","/feedback/feedback/statistics",Bt)[1].get("total_findings"), 0)
check("feedback: own history", len(call("GET","/feedback/feedback/user",A)[1]), 4)

# ---- Submission profile ------------------------------------------------------
check("profile: get", call("GET",f"/submission-profiles/{sid}/profile",A)[0], 200)
check("profile: processing status", call("GET",f"/submission-profiles/{sid}/processing-status",A)[0], 200)
check("profile: B cannot read A's profile", call("GET",f"/submission-profiles/{sid}/profile",Bt)[0], 404)
check("profile: B cannot regenerate A's profile", call("POST",f"/submission-profiles/{sid}/regenerate-profile",Bt)[0], 404)

# ---- Roles -------------------------------------------------------------------
# Two more users join org A through real invitations (the link is read from the local mail catcher).
import re, time, urllib.parse
O="/organizations"
def invite_token(addr):
    """The token from the newest invitation email to addr (Mailpit, local only)."""
    for _ in range(20):
        q=urllib.parse.quote(f'to:{addr} subject:"invited"')
        with urllib.request.urlopen(f"http://localhost:8025/api/v1/search?query={q}&limit=1", timeout=10) as x:
            msgs=json.loads(x.read())["messages"]
        if msgs and msgs[0]["ID"] not in seen_mail:
            seen_mail.add(msgs[0]["ID"])
            with urllib.request.urlopen(f"http://localhost:8025/api/v1/message/{msgs[0]['ID']}", timeout=10) as x:
                return re.search(r"accept-invite\?token=([\w-]+)", json.loads(x.read())["HTML"]).group(1)
        time.sleep(0.5)
    sys.exit(f"No invitation email arrived for {addr} (is Mailpit running?)")
seen_mail=set()
def login(addr, password):
    s_,d_=call("POST","/auth/login",body={"email":addr,"password":password})
    if s_ == 429: sys.exit("Login is rate limited (RATE_LIMIT_AUTH_PER_MINUTE). Wait a minute and run again.")
    return d_
def member_id(tok, addr):
    return next(m["id"] for m in call("GET",O+"/members",tok)[1] if m["email"]==addr)
Vmail,Cmail,Bmail=(f"smoke-{u}-{tag}@example.com" for u in "vcb")
check("team: invite needs a valid email", call("POST",O+"/invitations",A,{"email":"nope","role":"viewer"})[0], 422)
check("team: nobody can be invited as owner", call("POST",O+"/invitations",A,{"email":Vmail,"role":"owner"})[0], 403)
s_,inv=call("POST",O+"/invitations",A,{"email":Vmail.upper().replace("EXAMPLE.COM","example.com"),"role":"contributor"}); check("team: owner invites", s_, 201)
same("team: invitation response has no token", [k for k in inv if "token" in k], [])
old=invite_token(Vmail)
s_,inv2=call("POST",O+"/invitations",A,{"email":Vmail,"role":"viewer"}); check("team: inviting again renews", s_, 201)
same("team: renewal reuses the invitation", inv2["id"], inv["id"])
vtok=invite_token(Vmail)
check("team: the old link stops working", call("GET",O+"/invitations/lookup?token="+old)[0], 400)
s_,d_=call("GET",O+"/invitations/lookup?token="+vtok); check("team: lookup shows the invitation", s_, 200)
same("team: lookup details", (d_.get("organization"),d_.get("email"),d_.get("role"),d_.get("has_account")), (f"Smoke a {tag}",Vmail,"viewer",False))
check("team: a new account needs name and password", call("POST",O+"/invitations/accept",body={"token":vtok})[0], 400)
check("team: weak password refused", call("POST",O+"/invitations/accept",body={"token":vtok,"full_name":"Smoke v","password":"weakpassword"})[0], 422)
s_,d_=call("POST",O+"/invitations/accept",body={"token":vtok,"full_name":"Smoke v","password":pw}); check("team: accept creates the account", s_, 200)
same("team: accept issues no session", [k for k in d_ if "token" in k], [])
check("team: a used link stops working", call("GET",O+"/invitations/lookup?token="+vtok)[0], 400)
check("team: inviting a member again is refused", call("POST",O+"/invitations",A,{"email":Vmail,"role":"viewer"})[0], 409)
check("team: invite contributor", call("POST",O+"/invitations",A,{"email":Cmail,"role":"contributor"})[0], 201)
check("team: accept contributor", call("POST",O+"/invitations/accept",body={"token":invite_token(Cmail),"full_name":"Smoke c","password":pw})[0], 200)
V,C=login(Vmail,pw)["access_token"],login(Cmail,pw)["access_token"]
same("team: invited user lands in org A as viewer", (call("GET","/auth/me",V)[1].get("role"), call("GET","/auth/me",V)[1].get("organization_id")), ("viewer", users["a"]["user"]["organization_id"]))
s_,d_=call("GET",O+"/members",V); check("team: any member can list members", s_, 200)
same("team: three members", sorted(m["role"] for m in d_), ["contributor","owner","viewer"])
check("team: viewer cannot list invitations", call("GET",O+"/invitations",V)[0], 403)
check("team: contributor cannot invite", call("POST",O+"/invitations",C,{"email":f"smoke-x-{tag}@example.com","role":"viewer"})[0], 403)
check("team: contributor cannot change roles", call("PATCH",f"{O}/members/{member_id(A,Vmail)}",C,{"role":"reviewer"})[0], 403)
# pending, revoked and expired invitations
s_,xinv=call("POST",O+"/invitations",A,{"email":f"smoke-x-{tag}@example.com","role":"reviewer"}); xtok=invite_token(f"smoke-x-{tag}@example.com")
same("team: pending invitation is listed", [i["email"] for i in call("GET",O+"/invitations",A)[1]], [f"smoke-x-{tag}@example.com"])
same("team: pending invitation is not a member", len(call("GET",O+"/members",A)[1]), 3)
check("team: B cannot revoke A's invitation", call("DELETE",f"{O}/invitations/{xinv['id']}",Bt)[0], 404)
psql(f"update org_members set invite_expires_at = now() - interval '1 minute' where id='{xinv['id']}';")
check("team: an expired link stops working", call("GET",O+"/invitations/lookup?token="+xtok)[0], 400)
same("team: expired invitation is flagged", call("GET",O+"/invitations",A)[1][0]["expired"], True)
check("team: owner revokes the invitation", call("DELETE",f"{O}/invitations/{xinv['id']}",A)[0], 204)
same("team: no pending invitations left", call("GET",O+"/invitations",A)[1], [])
# someone who already has an account (B) joins a second organization
check("team: invite an existing user", call("POST",O+"/invitations",A,{"email":Bmail,"role":"reviewer"})[0], 201)
btok=invite_token(Bmail)
same("team: lookup knows the account exists", call("GET",O+"/invitations/lookup?token="+btok)[1].get("has_account"), True)
check("team: existing user accepts with the link alone", call("POST",O+"/invitations/accept",body={"token":btok})[0], 200)
same("team: B's session stays in B's own org", call("GET","/auth/me",Bt)[1].get("organization_id"), users["b"]["user"]["organization_id"])
s_,d_=call("GET",O,Bt); check("team: B lists organizations", s_, 200)
same("team: B is in both, with the right roles", sorted((o["name"],o["role"],o["is_current"]) for o in d_), [(f"Smoke a {tag}","reviewer",False),(f"Smoke b {tag}","owner",True)])
check("team: cannot switch to a foreign org", call("POST","/auth/switch-organization",Bt,{"organization_id":str(uuid.uuid4())})[0], 404)
s_,sw=call("POST","/auth/switch-organization",Bt,{"organization_id":users["a"]["user"]["organization_id"]}); check("team: B switches to org A", s_, 200)
BA=sw["access_token"]
same("team: B is a reviewer in org A", (call("GET","/auth/me",BA)[1].get("role"), len(call("GET","/projects",BA)[1])), ("reviewer", 1))
same("team: B's old token still sees only org B", len(call("GET","/projects",Bt)[1]), 0)
s_,d_=call("POST","/auth/refresh",body={"refresh_token":sw["refresh_token"]}); check("team: refresh after switching", s_, 200)
same("team: refresh stays in org A", d_["user"]["organization_id"], users["a"]["user"]["organization_id"])
check("team: B (reviewer) cannot delete A's project", call("DELETE",f"/projects/{p['id']}",BA)[0], 403)
check("team: B from org B cannot change A's members", call("PATCH",f"{O}/members/{member_id(A,Vmail)}",Bt,{"role":"admin"})[0], 404)
same("roles: A's founder is owner", call("GET","/auth/me",A)[1].get("role"), "owner")
same("roles: viewer can read projects", (call("GET","/projects",V)[0], len(call("GET","/projects",V)[1])), (200, 1))
check("roles: viewer can download a report", raw(f"/reports/{run_id}/download",V)[0], 200)
check("roles: viewer cannot create a project", call("POST","/projects",V,{"name":"nope"})[0], 403)
check("roles: viewer cannot create a submission", call("POST","/submissions",V,{"name":"nope","project_id":p["id"]})[0], 403)
check("roles: viewer cannot upload", upload(V,sid)[0], 403)
check("roles: viewer cannot delete a file", call("DELETE",f"/files/{f['id']}",V)[0], 403)
check("roles: viewer cannot start analysis", call("POST","/analysis/start",V,{"submission_id":sid})[0], 403)
check("roles: viewer cannot review a finding", call("POST","/feedback/feedback",V,{"finding_id":f1,"action":"accept"})[0], 403)
check("roles: viewer cannot add KB sources", call("POST","/kb/sources",V,{"title":"t","source_type":"text","category":"standard","content":"x"})[0], 403)
check("roles: viewer cannot change billing", call("POST","/billing/upgrade",V,{"tier":"enterprise"})[0], 403)
s_,p2=call("POST","/projects",C,{"name":"Contributor project"}); check("roles: contributor can create a project", s_, [200,201])
check("roles: contributor can upload", upload(C,sid)[0], 200)
check("roles: contributor cannot delete a project", call("DELETE",f"/projects/{p2['id']}",C)[0], 403)
check("roles: contributor cannot delete a submission", call("DELETE",f"/submissions/{sid}",C)[0], 403)
check("roles: contributor cannot review a finding", call("PUT",f"/feedback/findings/{f1}/status",C,{"status":"accepted"})[0], 403)
check("roles: contributor cannot add KB sources", call("POST","/kb/sources",C,{"title":"t","source_type":"text","category":"standard","content":"x"})[0], 403)
check("roles: contributor cannot change billing", call("POST","/billing/cancel",C)[0], 403)
check("roles: owner can delete the project", call("DELETE",f"/projects/{p2['id']}",A)[0], [200,204])
s_,d_=call("PATCH",f"{O}/members/{member_id(A,Vmail)}",A,{"status":"suspended"}); check("roles: owner suspends the viewer", s_, 200)
check("roles: suspended member loses read access", call("GET","/projects",V)[0], [403,404])
check("roles: suspended member loses write access", call("POST","/projects",V,{"name":"nope"})[0], 403)

# ---- Changing roles ----------------------------------------------------------
vid,cid,aid=member_id(A,Vmail),member_id(A,Cmail),member_id(A,f"smoke-a-{tag}@example.com")
check("rank: owner cannot change their own role", call("PATCH",f"{O}/members/{aid}",A,{"role":"viewer"})[0], 400)
check("rank: owner cannot remove themselves", call("DELETE",f"{O}/members/{aid}",A)[0], 400)
check("rank: an empty change is refused", call("PATCH",f"{O}/members/{cid}",A,{})[0], 400)
check("rank: unknown role is refused", call("PATCH",f"{O}/members/{cid}",A,{"role":"superuser"})[0], 422)
check("rank: status 'invited' is refused", call("PATCH",f"{O}/members/{cid}",A,{"status":"invited"})[0], 400)
s_,d_=call("PATCH",f"{O}/members/{cid}",A,{"role":"admin"}); check("rank: owner makes the contributor an admin", s_, 200)
same("rank: role changed", d_.get("role"), "admin")
check("rank: the new role applies at once", call("DELETE",f"/projects/{uuid.uuid4()}",C)[0], 404)
check("rank: admin can invite a reviewer", call("POST",O+"/invitations",C,{"email":f"smoke-y-{tag}@example.com","role":"reviewer"})[0], 201)
check("rank: admin cannot invite an admin", call("POST",O+"/invitations",C,{"email":f"smoke-z-{tag}@example.com","role":"admin"})[0], 403)
check("rank: admin cannot change the owner", call("PATCH",f"{O}/members/{aid}",C,{"role":"viewer"})[0], 403)
check("rank: admin cannot suspend the owner", call("PATCH",f"{O}/members/{aid}",C,{"status":"suspended"})[0], 403)
check("rank: admin cannot promote to admin", call("PATCH",f"{O}/members/{vid}",C,{"role":"admin"})[0], 403)
check("rank: admin cannot promote to owner", call("PATCH",f"{O}/members/{vid}",C,{"role":"owner"})[0], 403)
s_,d_=call("PATCH",f"{O}/members/{vid}",C,{"role":"reviewer","status":"active"}); check("rank: admin reactivates and promotes the viewer", s_, 200)
same("rank: viewer is now an active reviewer", (d_.get("role"),d_.get("status")), ("reviewer","active"))
check("rank: the reviewer can review a finding", call("PUT",f"/feedback/findings/{f1}/status",V,{"status":"accepted"})[0], 200)
check("rank: admin cannot remove members", call("DELETE",f"{O}/members/{vid}",C)[0], 403)
check("rank: owner hands ownership to the admin", call("PATCH",f"{O}/members/{cid}",A,{"role":"owner"})[0], 200)
check("rank: the new owner demotes the founder", call("PATCH",f"{O}/members/{aid}",C,{"role":"admin"})[0], 200)
check("rank: the former owner lost billing", call("POST","/billing/cancel",A)[0], 403)
check("rank: the former owner cannot take it back", call("PATCH",f"{O}/members/{cid}",A,{"role":"admin"})[0], 403)
check("rank: the only owner cannot step down", call("PATCH",f"{O}/members/{cid}",C,{"role":"admin"})[0], 400)
check("rank: owner removes a member", call("DELETE",f"{O}/members/{vid}",C)[0], 204)
check("rank: the removed member has no access", call("GET","/projects",V)[0], [403,404])
same("rank: the removed member's account still exists", psql(f"select count(*) from users where email='{Vmail}';").stdout.strip(), "1")

# ---- Team size (org B is on the trial plan: 3 people including pending invitations) ----
s_,b1=call("POST",O+"/invitations",Bt,{"email":f"smoke-p-{tag}@example.com","role":"viewer"}); check("team size: 2 of 3", s_, 201)
check("team size: 3 of 3", call("POST",O+"/invitations",Bt,{"email":f"smoke-q-{tag}@example.com","role":"viewer"})[0], 201)
s_,d_=call("POST",O+"/invitations",Bt,{"email":f"smoke-r-{tag}@example.com","role":"viewer"}); check("team size: a 4th person is refused", s_, 402)
print("   message:", d_.get("detail") if isinstance(d_,dict) else d_)
check("team size: renewing a pending invitation is still allowed", call("POST",O+"/invitations",Bt,{"email":f"smoke-p-{tag}@example.com","role":"contributor"})[0], 201)
check("team size: revoking frees the seat", (call("DELETE",f"{O}/invitations/{b1['id']}",Bt)[0], call("POST",O+"/invitations",Bt,{"email":f"smoke-r-{tag}@example.com","role":"viewer"})[0]), [(204,201)])

# ---- Plan limits (org B is on the trial plan: 3 projects) -------------------------
for i in range(3):
    check(f"limits: project {i+1} of 3", call("POST","/projects",Bt,{"name":f"B project {i+1}"})[0], [200,201])
s_,d_=call("POST","/projects",Bt,{"name":"B project 4"}); check("limits: 4th project refused", s_, 402)
print("   message:", d_.get("detail") if isinstance(d_,dict) else d_)
same("limits: check-limit agrees", call("GET","/billing/check-limit/projects",Bt)[1].get("allowed"), False)
check("limits: reading still works at the limit", call("GET","/projects",Bt)[0], 200)
b_org=f"(select id from organizations where name='Smoke b {tag}')"
psql(f"update subscriptions set limits = limits || '{{\"max_storage_gb\": 0}}'::jsonb where org_id={b_org};")
check("limits: upload refused when storage is full", upload(Bt,"")[0], 402)
psql(f"update subscriptions set limits = limits || '{{\"max_storage_gb\": 5, \"max_projects\": 10}}'::jsonb where org_id={b_org};")
check("limits: upload works again with room", upload(Bt,"")[0], 200)
psql(f"update subscriptions set trial_ends_at = now() - interval '1 day' where org_id={b_org};")
s_,d_=call("POST","/projects",Bt,{"name":"after trial"}); check("limits: expired trial blocks creating", s_, 402)
print("   message:", d_.get("detail") if isinstance(d_,dict) else d_)
check("limits: expired trial can still read", call("GET","/projects",Bt)[0], 200)
check("limits: expired trial can upgrade", call("POST","/billing/upgrade",Bt,{"tier":"pro"})[0], 200)
check("limits: upgraded org can create again", call("POST","/projects",Bt,{"name":"after upgrade"})[0], [200,201])

print("ALL PASSED" if ok else "FAILURES ABOVE"); sys.exit(0 if ok else 1)
