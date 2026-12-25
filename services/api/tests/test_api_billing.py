"""
Paying for a plan through Stripe: checkout, the portal, what its webhooks
change, a failed payment's grace period and the invoices. Stripe itself is
never reached: every call goes to a stand-in that answers as Stripe would.
"""
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("fastapi")
from app.core.config import settings                    # noqa: E402
from app.services import stripe_billing                 # noqa: E402

SECRET = "whsec_example"
WEBHOOK = "/api/v1/billing/webhook"
NOW = int(time.time())


@pytest.fixture
def stripe(monkeypatch):
    """Stripe switched on, with a stand-in for its API. `stripe.calls` lists what was asked of it."""
    for name, value in dict(BILLING_PROVIDER="stripe", STRIPE_SECRET_KEY="sk_test_example", STRIPE_WEBHOOK_SECRET=SECRET,
                            STRIPE_PRICE_PRO="price_pro", STRIPE_PRICE_ENTERPRISE="price_ent", BILLING_GRACE_DAYS=7).items():
        monkeypatch.setattr(settings, name, value)

    class Stand:
        calls = []
        subscriptions = {}          # id -> the subscription Stripe would return
        invoices = []
        down = False

        def send(self, method, path, params=None):
            if self.down:
                raise stripe_billing.BillingError("The payment service could not be reached: ConnectError")
            self.calls.append((method, path, params or {}))
            if path == "/customers":
                return {"id": "cus_1"}
            if path == "/checkout/sessions":
                return {"id": "cs_1", "url": "https://checkout.stripe.test/cs_1"}
            if path == "/billing_portal/sessions":
                return {"url": "https://billing.stripe.test/p_1"}
            if path == "/invoices":
                return {"data": self.invoices}
            if path == "/subscriptions" and method == "GET":
                return {"data": list(self.subscriptions.values())}
            if path.startswith("/subscriptions/"):
                found = self.subscriptions[path.rsplit("/", 1)[1]]
                if method == "POST":
                    found.update({k: v for k, v in (params or {}).items()})
                return found
            raise AssertionError(f"unexpected call to Stripe: {method} {path}")

    stand = Stand()
    monkeypatch.setattr(stripe_billing, "_send", stand.send)
    return stand


def subscription(status="active", price="price_pro", sub_id="sub_1", **more):
    return {"id": sub_id, "customer": "cus_1", "status": status, "cancel_at_period_end": False, "created": NOW,
            "metadata": {}, "items": {"data": [{"price": {"id": price}, "current_period_start": NOW,
                                               "current_period_end": NOW + 30 * 86400}]}, **more}


def deliver(client, kind, obj, event_id=None, secret=SECRET, stamp=None):
    """A webhook as Stripe sends it: signed with the shared secret."""
    body = json.dumps({"id": event_id or f"evt_{kind}_{time.time_ns()}", "type": kind, "data": {"object": obj}}).encode()
    stamp = stamp or int(time.time())
    signature = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return client.post(WEBHOOK, content=body, headers={"stripe-signature": f"t={stamp},v1={signature}",
                                                       "content-type": "application/json"})


def plan(account):
    return account.get("/api/v1/billing/subscription").json()


def paid(client, world, stripe, **more):
    """The organization bought the pro plan and Stripe said so."""
    assert world.owner.post("/api/v1/billing/checkout", json={"tier": "pro"}).status_code == 200
    stripe.subscriptions["sub_1"] = subscription(**more)
    done = deliver(client, "checkout.session.completed",
                   {"id": "cs_1", "customer": "cus_1", "subscription": "sub_1", "client_reference_id": world.org_id})
    assert done.status_code == 200, done.text
    return done


def test_without_stripe_nothing_can_be_bought_and_the_webhook_is_not_there(client, world):
    assert plan(world.owner)["payments"] == "mock" and plan(world.owner)["managed"] is False
    assert world.owner.post("/api/v1/billing/checkout", json={"tier": "pro"}).status_code == 501
    assert world.owner.post("/api/v1/billing/portal").status_code == 501
    assert world.owner.get("/api/v1/billing/invoices").json() == {"invoices": []}
    assert client.post(WEBHOOK, content=b"{}").status_code == 404


def test_checkout_sends_the_owner_to_stripe_and_changes_nothing_yet(client, world, stripe, member, db):
    from app.models import AuditLog
    assert plan(world.owner)["payments"] == "stripe" and plan(world.owner)["purchasable"] == ["enterprise", "pro"]
    started = world.owner.post("/api/v1/billing/checkout", json={"tier": "pro"})
    assert started.status_code == 200 and started.json() == {"url": "https://checkout.stripe.test/cs_1"}

    customer = next(params for method, path, params in stripe.calls if path == "/customers")
    assert set(customer) == {"name", "metadata"} and customer["name"] == "Atelier Alfa"      # no person's details
    session = next(params for method, path, params in stripe.calls if path == "/checkout/sessions")
    assert session["mode"] == "subscription" and session["line_items"] == [{"price": "price_pro", "quantity": 1}]
    assert session["client_reference_id"] == world.org_id and session["tax_id_collection"] == {"enabled": True}
    assert session["success_url"].endswith("/billing?checkout=success")

    now = plan(world.owner)
    assert now["plan"] == "trial" and now["status"] == "trial" and now["managed"] is True     # not paid yet
    assert db.query(AuditLog).filter(AuditLog.action == "billing.checkout_started").count() == 1

    assert world.owner.post("/api/v1/billing/checkout", json={"tier": "gold"}).status_code == 400
    for role in ("admin", "reviewer", "viewer"):                                              # only an owner pays
        other = member(world.owner, role)
        assert other.post("/api/v1/billing/checkout", json={"tier": "pro"}).status_code == 403
        assert other.post("/api/v1/billing/portal").status_code == 403
        assert other.get("/api/v1/billing/invoices").status_code == 403
    # the free upgrade of development is closed once payments are real
    assert world.owner.post("/api/v1/billing/upgrade", json={"tier": "pro"}).status_code == 409


def test_the_plan_changes_when_stripe_says_it_was_paid(client, world, stripe, db):
    from app.models import AuditLog
    assert paid(client, world, stripe).json()["outcome"] == "pro active"
    now = plan(world.owner)
    assert (now["plan"], now["status"], now["trial_ends_at"]) == ("pro", "active", None)
    assert now["limits"]["projects"] == 20 and now["current_period_end"] is not None
    record = db.query(AuditLog).filter(AuditLog.action == "plan.changed").one()
    assert record.details["changes"]["plan"] == {"from": "trial", "to": "pro"} and record.details["by"] == "payment provider"

    # a second checkout would be a second subscription: the plan is changed in the portal instead
    assert world.owner.post("/api/v1/billing/checkout", json={"tier": "enterprise"}).status_code == 409
    portal = world.owner.post("/api/v1/billing/portal")
    assert portal.json() == {"url": "https://billing.stripe.test/p_1"}

    moved = deliver(client, "customer.subscription.updated", subscription(price="price_ent"))
    assert moved.json()["outcome"] == "enterprise active" and plan(world.owner)["limits"]["projects"] == -1


def test_a_webhook_is_believed_only_with_stripes_signature(client, world, stripe):
    world.owner.post("/api/v1/billing/checkout", json={"tier": "pro"})
    forged = deliver(client, "customer.subscription.updated", subscription(), secret="whsec_someone_else")
    assert forged.status_code == 400
    stale = deliver(client, "customer.subscription.updated", subscription(), stamp=int(time.time()) - 3600)
    assert stale.status_code == 400
    assert client.post(WEBHOOK, content=b'{"id": "evt_1", "type": "x"}').status_code == 400       # no signature at all
    assert plan(world.owner)["plan"] == "trial"

    with pytest.raises(stripe_billing.BillingError):
        stripe_billing.verify(b"{}", "t=1,v1=00", SECRET)
    body = b'{"id": "evt_ok", "type": "ping"}'
    good = hmac.new(SECRET.encode(), b"100." + body, hashlib.sha256).hexdigest()
    assert stripe_billing.verify(body, f"t=100,v1=bad,v1={good}", SECRET, now=120)["id"] == "evt_ok"   # a rotated secret


def test_an_event_is_handled_once_and_one_about_someone_else_is_left_alone(client, world, stripe, db):
    from app.models import AuditLog, BillingEvent
    paid(client, world, stripe)
    first = deliver(client, "customer.subscription.updated", subscription(price="price_ent"), event_id="evt_same")
    again = deliver(client, "customer.subscription.updated", subscription(price="price_pro"), event_id="evt_same")
    assert first.json()["outcome"] == "enterprise active" and again.json()["outcome"] == "already handled"
    assert plan(world.owner)["plan"] == "enterprise"

    stranger = deliver(client, "customer.subscription.updated", {**subscription(), "customer": "cus_unknown"})
    assert stranger.status_code == 200 and stranger.json()["outcome"] == "not ours"
    unknown = deliver(client, "charge.refunded", {"customer": "cus_1"})
    assert unknown.json()["outcome"] == "ignored"
    assert db.query(BillingEvent).count() == 4
    assert db.query(AuditLog).filter(AuditLog.action == "plan.changed").count() == 2


def test_a_failed_payment_gives_a_week_then_new_work_waits(client, world, stripe, outside, member, db):
    from app.models import AuditLog, Subscription
    paid(client, world, stripe)
    member(world.owner, "admin")
    outside.emails.clear()
    failed = deliver(client, "invoice.payment_failed", {"customer": "cus_1", "number": "INV-7", "amount_due": 9900,
                                                        "currency": "eur"})
    assert failed.json()["outcome"] == "past due"
    now = plan(world.owner)
    assert now["status"] == "past_due" and now["plan"] == "pro" and now["grace_ends_at"] is not None

    # only the owner manages billing, so only the owner is written to; once, however often the charge is retried
    assert [e["to"] for e in outside.emails] == [world.owner.email]
    assert "INV" not in outside.emails[0]["html"] and "/billing" in outside.emails[0]["html"]
    deliver(client, "invoice.payment_failed", {"customer": "cus_1", "number": "INV-7", "amount_due": 9900})
    assert len(outside.emails) == 1
    record = db.query(AuditLog).filter(AuditLog.action == "billing.payment_failed").first()
    assert record.details["invoice"] == "INV-7" and record.details["amount"] == 99.0

    # inside the grace period work goes on
    assert world.owner.post("/api/v1/projects", json={"name": "During grace"}).status_code in (200, 201)
    # after it, new work is refused and what exists stays readable
    row = db.query(Subscription).filter(Subscription.org_id == world.org_id).one()
    row.past_due_since = datetime.now(timezone.utc) - timedelta(days=8)
    db.commit()
    refused = world.owner.post("/api/v1/projects", json={"name": "After grace"})
    assert refused.status_code == 402 and "payment" in refused.json()["detail"].lower()
    assert world.owner.get(f"/api/v1/submissions/{world.submission_id}").status_code == 200

    # the payment is made good: back to normal
    recovered = deliver(client, "invoice.paid", {"customer": "cus_1", "number": "INV-7"})
    assert recovered.json()["outcome"] == "paid, active again"
    assert plan(world.owner)["status"] == "active" and plan(world.owner)["grace_ends_at"] is None
    assert world.owner.post("/api/v1/projects", json={"name": "Paid again"}).status_code in (200, 201)


def test_the_payment_failed_email_is_in_the_readers_language(client, world, stripe, outside, db):
    from app.models import User
    paid(client, world, stripe)
    db.query(User).filter(User.email == world.owner.email).one().language = "ro"
    db.commit()
    outside.emails.clear()
    deliver(client, "customer.subscription.updated", subscription(status="past_due"))
    assert len(outside.emails) == 1 and outside.emails[0]["subject"] == "O plată pentru Atelier Alfa nu a reușit"
    assert "Actualizează metoda de plată" in outside.emails[0]["html"]


def test_cancelling_keeps_the_plan_until_the_period_ends_then_new_work_needs_a_plan(client, world, stripe, db):
    from app.models import AuditLog
    paid(client, world, stripe)
    cancelled = world.owner.post("/api/v1/billing/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert ("POST", "/subscriptions/sub_1", {"cancel_at_period_end": True}) in stripe.calls
    now = plan(world.owner)
    assert now["cancel_at_period_end"] is True and now["status"] == "active" and now["plan"] == "pro"

    ended = deliver(client, "customer.subscription.deleted", subscription(status="canceled", ended_at=NOW))
    assert ended.json()["outcome"] == "pro cancelled"
    assert plan(world.owner)["status"] == "cancelled"
    assert world.owner.post("/api/v1/projects", json={"name": "After the end"}).status_code == 402
    assert world.owner.get(f"/api/v1/submissions/{world.submission_id}").status_code == 200       # data is kept
    assert db.query(AuditLog).filter(AuditLog.action == "plan.cancelled").count() == 2             # asked for, then ended

    # and a plan can be bought again
    assert world.owner.post("/api/v1/billing/checkout", json={"tier": "pro"}).status_code == 200


def test_coming_back_from_stripe_asks_it_how_things_stand(client, world, stripe):
    world.owner.post("/api/v1/billing/checkout", json={"tier": "pro"})
    assert world.owner.post("/api/v1/billing/sync").json()["plan"] == "trial"          # nothing bought yet
    stripe.subscriptions["sub_old"] = subscription(status="canceled", sub_id="sub_old", created=NOW - 100)
    stripe.subscriptions["sub_1"] = subscription()
    synced = world.owner.post("/api/v1/billing/sync")                                   # the webhook never came
    assert synced.status_code == 200 and (synced.json()["plan"], synced.json()["status"]) == ("pro", "active")


def test_invoices_are_listed_from_stripe(client, world, stripe):
    assert world.owner.get("/api/v1/billing/invoices").json() == {"invoices": []}       # no customer yet: nothing asked
    assert not stripe.calls
    paid(client, world, stripe)
    stripe.invoices = [
        {"id": "in_2", "number": "CADV-0002", "created": NOW, "total": 9900, "currency": "eur", "status": "paid",
         "hosted_invoice_url": "https://invoice.stripe.test/in_2", "invoice_pdf": "https://invoice.stripe.test/in_2.pdf"},
        {"id": "in_3", "number": None, "created": NOW, "total": 9900, "currency": "eur", "status": "draft"},
    ]
    listed = world.owner.get("/api/v1/billing/invoices").json()["invoices"]
    assert [(i["number"], i["total"], i["currency"], i["status"]) for i in listed] == [("CADV-0002", 99.0, "EUR", "paid")]
    assert listed[0]["pdf"].endswith("in_2.pdf")


def test_when_stripe_is_down_the_person_is_told_and_the_event_is_asked_for_again(client, world, stripe):
    world.owner.post("/api/v1/billing/checkout", json={"tier": "pro"})
    stripe.down = True
    assert world.owner.post("/api/v1/billing/portal").status_code == 502
    late = deliver(client, "checkout.session.completed", {"customer": "cus_1", "subscription": "sub_1"}, event_id="evt_late")
    assert late.status_code == 503                                                     # Stripe delivers it again
    stripe.down = False
    stripe.subscriptions["sub_1"] = subscription()
    assert deliver(client, "checkout.session.completed", {"customer": "cus_1", "subscription": "sub_1"},
                   event_id="evt_late").json()["outcome"] == "pro active"


def test_nested_values_are_sent_the_way_stripe_reads_them():
    assert stripe_billing._flatten({"a": {"b": [{"c": 1}, {"c": True}]}, "d": None, "e": "x"}) == [
        ("a[b][0][c]", "1"), ("a[b][1][c]", "true"), ("e", "x")]


def test_another_organization_cannot_be_reached_through_billing(client, world, stripe, signup):
    paid(client, world, stripe)
    other = signup("Atelier Beta")
    assert plan(other)["plan"] == "trial" and plan(other)["managed"] is False
    assert other.get("/api/v1/billing/invoices").json() == {"invoices": []}


def test_a_plan_can_be_moved_down_and_nothing_is_deleted(client, world, db):
    """Development billing: the plan changes at once, in either direction."""
    from app.models import AuditLog
    up = world.owner.post("/api/v1/billing/upgrade", json={"tier": "enterprise"})
    assert up.status_code == 200 and up.json()["subscription"]["plan"] == "enterprise" and up.json()["over_limit"] == []
    for name in ("Two", "Three", "Four"):
        assert world.owner.post("/api/v1/projects", json={"name": name}).status_code in (200, 201)

    down = world.owner.post("/api/v1/billing/upgrade", json={"tier": "pro"})
    assert down.status_code == 200 and down.json()["subscription"]["limits"]["projects"] == 20
    assert down.json()["over_limit"] == []
    assert world.owner.post("/api/v1/billing/upgrade", json={"tier": "pro"}).status_code == 400      # already there

    trial = world.owner.post("/api/v1/billing/upgrade", json={"tier": "trial"})
    body = trial.json()
    assert trial.status_code == 200 and body["subscription"]["status"] == "trial" and body["subscription"]["trial_ends_at"]
    assert body["over_limit"] == ["projects"]                                       # four projects, the trial allows three
    assert len(world.owner.get("/api/v1/projects").json()) == 4                      # all still there
    assert world.owner.post("/api/v1/projects", json={"name": "Five"}).status_code == 402
    changes = [r.details["changes"]["plan"] for r in db.query(AuditLog).filter(AuditLog.action == "plan.changed")
               .order_by(AuditLog.created_at)]
    assert changes == [{"from": "trial", "to": "enterprise"}, {"from": "enterprise", "to": "pro"}, {"from": "pro", "to": "trial"}]


def test_with_stripe_a_paid_plan_is_moved_at_stripe(client, world, stripe, member):
    paid(client, world, stripe, price="price_ent")
    stripe.subscriptions["sub_1"]["items"]["data"][0]["id"] = "si_1"
    assert plan(world.owner)["plan"] == "enterprise" and plan(world.owner)["payments_mode"] == "test"

    def send(method, path, params=None, original=stripe.send):
        if method == "POST" and path == "/subscriptions/sub_1" and "items" in (params or {}):
            stripe.calls.append((method, path, params))
            stripe.subscriptions["sub_1"]["items"]["data"][0]["price"]["id"] = params["items"][0]["price"]
            return stripe.subscriptions["sub_1"]
        return original(method, path, params)
    stripe_billing._send = send

    down = world.owner.post("/api/v1/billing/upgrade", json={"tier": "pro"})
    assert down.status_code == 200, down.text
    change = next(params for method, path, params in stripe.calls if "items" in params and path == "/subscriptions/sub_1")
    assert change["items"] == [{"id": "si_1", "price": "price_pro"}] and change["proration_behavior"] == "create_prorations"
    assert plan(world.owner)["plan"] == "pro" and plan(world.owner)["limits"]["projects"] == 20
    assert world.owner.post("/api/v1/billing/upgrade", json={"tier": "trial"}).status_code == 400    # cancel instead
    assert member(world.owner, "admin").post("/api/v1/billing/upgrade", json={"tier": "pro"}).status_code == 403


def test_analytics_count_each_day(world, signup):
    result = world.owner.get("/api/v1/billing/analytics", params={"days": 7})
    assert result.status_code == 200
    body = result.json()
    assert len(body["series"]) == 7 and body["series"][-1]["date"] == datetime.now(timezone.utc).date().isoformat()
    assert body["timezone"] == "UTC"
    local = world.owner.get("/api/v1/billing/analytics", params={"days": 7, "tz": "Europe/Bucharest"}).json()
    assert local["totals"]["analyses"] == 1 and local["timezone"] in ("Europe/Bucharest", "UTC")
    assert world.owner.get("/api/v1/billing/analytics", params={"tz": "Nowhere/Town"}).json()["timezone"] == "UTC"
    today = body["series"][-1]
    assert (today["analyses"], today["findings"], today["submissions"], today["files"]) == (1, 2, 1, 1)
    assert body["totals"]["analyses"] == 1 and all(day["analyses"] == 0 for day in body["series"][:-1])
    assert world.owner.get("/api/v1/billing/analytics", params={"days": 3}).status_code == 422
    other = signup("Atelier Beta").get("/api/v1/billing/analytics").json()
    assert other["totals"]["analyses"] == 0 and len(other["series"]) == 30
