"""
Payments through Stripe.

Stripe holds the card, takes the payment, writes the invoice and retries a
failed charge. CADVisor asks it for a checkout page or a customer-portal page,
and then believes only what Stripe says about the subscription: by webhook, or
by asking (sync) when the person comes back from one of those pages.

Stripe's HTTP API is called directly with httpx, so no payment library is
installed. Nothing here is reached unless BILLING_PROVIDER is "stripe" and a
secret key is set.
"""
import hashlib
import hmac
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit
from app.core.config import settings
from app.models import BillingEvent, Organization, Subscription, SubscriptionStatus
from app.services.subscription import SUBSCRIPTION_TIERS

logger = logging.getLogger(__name__)

API = "https://api.stripe.com/v1"
PAID_TIERS = ("pro", "enterprise")

# Stripe's subscription states, as ours. "incomplete" is a first payment still being made: nothing changes yet.
STATUS = {
    "trialing": SubscriptionStatus.ACTIVE,
    "active": SubscriptionStatus.ACTIVE,
    "past_due": SubscriptionStatus.PAST_DUE,
    "unpaid": SubscriptionStatus.PAST_DUE,
    "canceled": SubscriptionStatus.CANCELLED,
    "incomplete_expired": SubscriptionStatus.CANCELLED,
    "paused": SubscriptionStatus.CANCELLED,
}


class BillingError(Exception):
    """Stripe refused, could not be reached, or sent something that cannot be trusted."""


def enabled() -> bool:
    return settings.BILLING_PROVIDER == "stripe" and bool(settings.STRIPE_SECRET_KEY)


def prices() -> Dict[str, str]:
    """Tier -> Stripe price id, for the tiers that can be bought."""
    found = {"pro": settings.STRIPE_PRICE_PRO, "enterprise": settings.STRIPE_PRICE_ENTERPRISE}
    return {tier: price for tier, price in found.items() if price}


def tier_of(price_id: Optional[str]) -> Optional[str]:
    return next((tier for tier, price in prices().items() if price == price_id), None)


# ---------------------------------------------------------------------- #
# Talking to Stripe
# ---------------------------------------------------------------------- #
def _flatten(params: Dict[str, Any], prefix: str = "") -> List[Tuple[str, str]]:
    """Nested values as Stripe's form fields: {"a": {"b": [1]}} -> [("a[b][0]", "1")]."""
    out: List[Tuple[str, str]] = []
    for key, value in params.items():
        name = f"{prefix}[{key}]" if prefix else str(key)
        if value is None:
            continue
        if isinstance(value, dict):
            out += _flatten(value, name)
        elif isinstance(value, (list, tuple)):
            out += _flatten({str(i): item for i, item in enumerate(value)}, name)
        elif isinstance(value, bool):
            out.append((name, "true" if value else "false"))
        else:
            out.append((name, str(value)))
    return out


def _send(method: str, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """One call to Stripe. Tests replace this; it is the only way out."""
    if not enabled():
        raise BillingError("Payments are not set up")
    import httpx
    fields = _flatten(params or {})
    try:
        response = httpx.request(
            method, f"{API}{path}",
            params=fields if method == "GET" else None,
            data=dict(fields) if method != "GET" else None,
            auth=(settings.STRIPE_SECRET_KEY, ""), timeout=20.0,
        )
    except httpx.HTTPError as e:
        raise BillingError(f"The payment service could not be reached: {type(e).__name__}") from e
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.status_code >= 400:
        message = (body.get("error") or {}).get("message") or f"HTTP {response.status_code}"
        logger.warning("Stripe refused %s %s: %s", method, path, message)
        raise BillingError(message)
    return body


def verify(payload: bytes, header: Optional[str], secret: Optional[str] = None,
           now: Optional[float] = None, tolerance: int = 300) -> Dict[str, Any]:
    """
    The event in a webhook body, if Stripe signed it: the Stripe-Signature
    header is "t=<seconds>,v1=<hmac-sha256 of 't.payload'>". Raises BillingError
    for a missing or wrong signature and for one older than `tolerance` seconds.
    """
    secret = secret or settings.STRIPE_WEBHOOK_SECRET
    if not secret:
        raise BillingError("No webhook secret is set")
    parts: Dict[str, List[str]] = {}
    for item in (header or "").split(","):
        key, _, value = item.strip().partition("=")
        if key and value:
            parts.setdefault(key, []).append(value)
    stamp = (parts.get("t") or [""])[0]
    if not stamp.isdigit() or not parts.get("v1"):
        raise BillingError("The signature is missing")
    expected = hmac.new(secret.encode(), stamp.encode() + b"." + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, given) for given in parts["v1"]):
        raise BillingError("The signature does not match")
    if abs((now if now is not None else time.time()) - int(stamp)) > tolerance:
        raise BillingError("The signature is too old")
    try:
        event = json.loads(payload)
    except ValueError as e:
        raise BillingError("The event is not JSON") from e
    if not isinstance(event, dict) or not event.get("id") or not event.get("type"):
        raise BillingError("The event has no id or type")
    return event


# ---------------------------------------------------------------------- #
# Pages the person is sent to
# ---------------------------------------------------------------------- #
def _customer(db: Session, subscription: Subscription, organization: Organization) -> str:
    """The organization's Stripe customer, made on first need. Only its name and our id are sent."""
    if subscription.provider_customer_id and subscription.provider == "stripe":
        return subscription.provider_customer_id
    made = _send("POST", "/customers", {"name": organization.name, "metadata": {"org_id": str(organization.id)}})
    subscription.provider = "stripe"
    subscription.provider_customer_id = made["id"]
    subscription.provider_subscription_id = None
    db.commit()
    return made["id"]


def has_live_subscription(subscription: Subscription) -> bool:
    return (subscription.provider == "stripe" and bool(subscription.provider_subscription_id)
            and subscription.status in (SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE))


def checkout_url(db: Session, subscription: Subscription, organization: Organization, tier: str,
                 language: str = "en") -> str:
    """Stripe's payment page for a first paid plan. A plan change goes through the portal instead."""
    price = prices().get(tier)
    if not price:
        raise BillingError(f"The {tier} plan cannot be bought online")
    back = f"{settings.FRONTEND_URL}/billing"
    session = _send("POST", "/checkout/sessions", {
        "mode": "subscription",
        "customer": _customer(db, subscription, organization),
        "client_reference_id": str(organization.id),
        "line_items": [{"price": price, "quantity": 1}],
        "subscription_data": {"metadata": {"org_id": str(organization.id), "tier": tier}},
        # A company's invoice needs its address and tax number (CUI / VAT id)
        "billing_address_collection": "required",
        "tax_id_collection": {"enabled": True},
        "customer_update": {"name": "auto", "address": "auto"},
        "locale": "ro" if language == "ro" else "en",
        "success_url": f"{back}?checkout=success",
        "cancel_url": f"{back}?checkout=cancelled",
    })
    return session["url"]


def portal_url(db: Session, subscription: Subscription, organization: Organization, language: str = "en") -> str:
    """Stripe's own page for the card, the plan, cancelling and past invoices."""
    session = _send("POST", "/billing_portal/sessions", {
        "customer": _customer(db, subscription, organization),
        "return_url": f"{settings.FRONTEND_URL}/billing?portal=back",
        "locale": "ro" if language == "ro" else "en",
    })
    return session["url"]


def invoices(subscription: Subscription, limit: int = 24) -> List[Dict[str, Any]]:
    """The organization's invoices, newest first, as Stripe holds them."""
    if subscription.provider != "stripe" or not subscription.provider_customer_id:
        return []
    listed = _send("GET", "/invoices", {"customer": subscription.provider_customer_id, "limit": limit})
    return [{
        "id": inv.get("id"),
        "number": inv.get("number"),
        "date": _when(inv.get("created")).isoformat() if inv.get("created") else None,
        "total": (inv.get("total") or 0) / 100,
        "currency": (inv.get("currency") or "").upper(),
        "status": inv.get("status"),                 # draft, open, paid, uncollectible, void
        "url": inv.get("hosted_invoice_url"),
        "pdf": inv.get("invoice_pdf"),
    } for inv in listed.get("data", []) if inv.get("status") != "draft"]


def cancel_at_period_end(db: Session, subscription: Subscription) -> Subscription:
    """Stop renewing. The plan stays until the paid period is over."""
    if not has_live_subscription(subscription):
        raise BillingError("There is no paid subscription to cancel")
    apply(db, subscription, _send("POST", f"/subscriptions/{subscription.provider_subscription_id}",
                                  {"cancel_at_period_end": True}))
    return subscription


def change_plan(db: Session, subscription: Subscription, tier: str) -> Subscription:
    """
    Move a paid subscription to another plan, up or down. Stripe credits or
    charges the difference for the rest of the period on the next invoice.
    """
    price = prices().get(tier)
    if not price:
        raise BillingError(f"The {tier} plan cannot be bought online")
    if not has_live_subscription(subscription):
        raise BillingError("There is no paid subscription to change")
    current = _send("GET", f"/subscriptions/{subscription.provider_subscription_id}")
    items = (current.get("items") or {}).get("data") or []
    if not items:
        raise BillingError("The subscription has nothing to change")
    apply(db, subscription, _send("POST", f"/subscriptions/{subscription.provider_subscription_id}", {
        "items": [{"id": items[0]["id"], "price": price}],
        "proration_behavior": "create_prorations",
        "cancel_at_period_end": False,
        "metadata": {"org_id": str(subscription.org_id), "tier": tier},
    }))
    return subscription


# ---------------------------------------------------------------------- #
# What Stripe says, written onto our subscription
# ---------------------------------------------------------------------- #
def _when(seconds: Optional[int]) -> Optional[datetime]:
    return datetime.fromtimestamp(int(seconds), tz=timezone.utc) if seconds else None


def _period(stripe_subscription: Dict[str, Any]) -> Tuple[Optional[datetime], Optional[datetime]]:
    """The paid period; newer Stripe versions keep it on the subscription's item."""
    items = ((stripe_subscription.get("items") or {}).get("data") or [{}])
    first = items[0] if items else {}
    start = stripe_subscription.get("current_period_start") or first.get("current_period_start")
    end = stripe_subscription.get("current_period_end") or first.get("current_period_end")
    return _when(start), _when(end)


def apply(db: Session, subscription: Subscription, stripe_subscription: Dict[str, Any]) -> str:
    """
    Make our subscription say what Stripe's does. Returns what changed, in a
    few words, and records a plan change or a cancellation in the audit trail.
    """
    state = stripe_subscription.get("status")
    status = STATUS.get(state)
    if status is None:
        return f"left alone ({state})"
    items = ((stripe_subscription.get("items") or {}).get("data") or [])
    price = ((items[0].get("price") or {}).get("id")) if items else None
    tier = tier_of(price) or (stripe_subscription.get("metadata") or {}).get("tier")
    if tier not in PAID_TIERS:
        return "left alone (not one of our plans)"

    before = (subscription.plan, subscription.status)
    subscription.provider = "stripe"
    subscription.provider_customer_id = stripe_subscription.get("customer") or subscription.provider_customer_id
    start, end = _period(stripe_subscription)

    if status == SubscriptionStatus.CANCELLED:
        # The paid plan is over. Everything stays readable; new work needs a plan again.
        subscription.status = SubscriptionStatus.CANCELLED
        subscription.provider_subscription_id = None
        subscription.cancel_at_period_end = False
        subscription.past_due_since = None
        subscription.current_period_end = _when(stripe_subscription.get("ended_at")) or end or subscription.current_period_end
    else:
        subscription.plan = tier
        subscription.status = status
        subscription.limits = dict(SUBSCRIPTION_TIERS[tier]["limits"])
        subscription.trial_ends_at = None
        subscription.provider_subscription_id = stripe_subscription.get("id")
        subscription.cancel_at_period_end = bool(stripe_subscription.get("cancel_at_period_end"))
        subscription.current_period_start = start or subscription.current_period_start
        subscription.current_period_end = end or subscription.current_period_end
        if status == SubscriptionStatus.PAST_DUE:
            subscription.past_due_since = subscription.past_due_since or datetime.now(timezone.utc)
        else:
            subscription.past_due_since = None

    after = (subscription.plan, subscription.status)
    if after != before:
        if subscription.status == SubscriptionStatus.CANCELLED:
            audit.record(db, "plan.cancelled", org_id=subscription.org_id, resource=("subscription", subscription.id),
                         details={"plan": subscription.plan, "by": "payment provider"})
        elif before[0] != after[0] or before[1] in (SubscriptionStatus.TRIAL, SubscriptionStatus.CANCELLED,
                                                    SubscriptionStatus.EXPIRED):
            audit.record(db, "plan.changed", org_id=subscription.org_id, resource=("subscription", subscription.id),
                         details={"changes": {"plan": {"from": before[0], "to": after[0]}}, "by": "payment provider"})
    db.commit()
    return f"{subscription.plan} {subscription.status.value}"


def grace_ends_at(subscription: Subscription) -> Optional[datetime]:
    """Until when an organization with a failed payment can go on working."""
    if subscription.status != SubscriptionStatus.PAST_DUE or not subscription.past_due_since:
        return None
    return subscription.past_due_since + timedelta(days=settings.BILLING_GRACE_DAYS)


def sync(db: Session, subscription: Subscription) -> str:
    """Ask Stripe how the organization's subscription stands, and apply it. For when a webhook is late or lost."""
    if subscription.provider != "stripe" or not subscription.provider_customer_id:
        return "nothing to ask about"
    listed = _send("GET", "/subscriptions", {"customer": subscription.provider_customer_id, "status": "all", "limit": 10})
    found = listed.get("data", [])
    if not found:
        return "no subscription yet"
    # A live one first; otherwise the most recent
    live = [s for s in found if s.get("status") in ("active", "trialing", "past_due", "unpaid")]
    chosen = max(live or found, key=lambda s: s.get("created") or 0)
    return apply(db, subscription, chosen)


def _ours(db: Session, obj: Dict[str, Any]) -> Optional[Subscription]:
    """Our subscription for a Stripe object: by its customer, else by the organization id we attached."""
    customer = obj.get("customer")
    if customer:
        found = db.query(Subscription).filter(Subscription.provider_customer_id == customer).first()
        if found:
            return found
    org_id = obj.get("client_reference_id") or (obj.get("metadata") or {}).get("org_id")
    if org_id:
        try:
            return db.query(Subscription).filter(Subscription.org_id == org_id).first()
        except Exception:  # noqa: BLE001  not a uuid: not ours
            db.rollback()
    return None


def handle(db: Session, event: Dict[str, Any]) -> str:
    """
    Act on one verified Stripe event, once. Returns what was done. An event
    that is not about one of our organizations is acknowledged and left alone.
    """
    if db.query(BillingEvent.id).filter(BillingEvent.id == event["id"]).first():
        return "already handled"
    kind = event["type"]
    obj = (event.get("data") or {}).get("object") or {}
    subscription = _ours(db, obj)
    outcome = "not ours"
    notify = None

    if subscription is not None:
        if kind == "checkout.session.completed":
            subscription.provider = "stripe"
            subscription.provider_customer_id = obj.get("customer") or subscription.provider_customer_id
            db.commit()
            outcome = (apply(db, subscription, _send("GET", f"/subscriptions/{obj['subscription']}"))
                       if obj.get("subscription") else "no subscription on the session")
        elif kind in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
            was_past_due = subscription.status == SubscriptionStatus.PAST_DUE
            outcome = apply(db, subscription, obj)
            if subscription.status == SubscriptionStatus.PAST_DUE and not was_past_due:
                notify = "failed"
        elif kind == "invoice.payment_failed":
            if has_live_subscription(subscription) or subscription.provider_subscription_id:
                first = subscription.status != SubscriptionStatus.PAST_DUE
                subscription.status = SubscriptionStatus.PAST_DUE
                subscription.past_due_since = subscription.past_due_since or datetime.now(timezone.utc)
                audit.record(db, "billing.payment_failed", org_id=subscription.org_id,
                             resource=("subscription", subscription.id),
                             details={"invoice": obj.get("number"), "amount": (obj.get("amount_due") or 0) / 100,
                                      "currency": (obj.get("currency") or "").upper(),
                                      "grace_until": grace_ends_at(subscription).isoformat()})
                db.commit()
                notify = "failed" if first else None
                outcome = "past due"
            else:
                outcome = "no subscription of ours to mark"
        elif kind == "invoice.paid":
            if subscription.status == SubscriptionStatus.PAST_DUE:
                subscription.status = SubscriptionStatus.ACTIVE
                subscription.past_due_since = None
                audit.record(db, "billing.payment_recovered", org_id=subscription.org_id,
                             resource=("subscription", subscription.id), details={"invoice": obj.get("number")})
                db.commit()
                outcome = "paid, active again"
            else:
                outcome = "paid"
        else:
            outcome = "ignored"

    db.add(BillingEvent(id=event["id"], type=kind, org_id=subscription.org_id if subscription else None,
                        outcome=outcome[:255]))
    try:
        db.commit()
    except IntegrityError:                # the same event, delivered twice at once
        db.rollback()
        return "already handled"

    if notify == "failed":
        try:
            from app.services.notifications import payment_failed
            payment_failed(str(subscription.org_id))
        except Exception:  # noqa: BLE001  the state is stored; an email must not fail the webhook
            logger.exception("Could not send the payment-failed email")
    return outcome
