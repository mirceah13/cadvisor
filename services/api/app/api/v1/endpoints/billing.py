from typing import Optional
from datetime import datetime
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core import audit
from app.core.database import get_db
from app.core.security import get_current_user
from app.core.rbac import require
from app.core.org import get_current_org_id
from app.core.i18n import tr
from app.models import Organization, User, Subscription
from app.services import stripe_billing
from app.services.stripe_billing import BillingError
from app.services.subscription import SubscriptionService, SUBSCRIPTION_TIERS

router = APIRouter()


# Request/Response Models
class SubscriptionResponse(BaseModel):
    id: UUID
    plan: str
    tier: str  # same as plan; kept for older clients
    status: str
    trial_ends_at: Optional[str] = None
    current_period_start: Optional[str] = None
    current_period_end: Optional[str] = None
    cancel_at_period_end: bool
    # Limits without the "max_" prefix: projects, submissions_per_month, storage_gb, ...
    limits: dict
    provider: Optional[str] = None
    # How plans are paid for here: "stripe" (real payments), "mock" (development: no payment) or "off"
    payments: str = "off"
    # The plans that can be bought online now
    purchasable: list = []
    # The organization has a customer record at the payment provider: its portal and invoices are there
    managed: bool = False
    # A payment failed; work goes on until this moment
    grace_ends_at: Optional[str] = None
    # With real payments: "test" while the key is a test key, "live" otherwise
    payments_mode: Optional[str] = None


def _payments() -> str:
    if stripe_billing.enabled():
        return "stripe"
    if settings.BILLING_PROVIDER == "mock" and settings.ENVIRONMENT.lower() != "production":
        return "mock"
    return "off"


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _subscription_response(service: SubscriptionService, subscription: Subscription) -> SubscriptionResponse:
    limits = {k[4:]: v for k, v in service.get_limits(subscription).items()}
    return SubscriptionResponse(
        id=subscription.id,
        plan=subscription.plan,
        tier=subscription.plan,
        status=subscription.status.value,
        trial_ends_at=_iso(subscription.trial_ends_at),
        current_period_start=_iso(subscription.current_period_start),
        current_period_end=_iso(subscription.current_period_end),
        cancel_at_period_end=subscription.cancel_at_period_end,
        limits=limits,
        provider=subscription.provider,
        payments=_payments(),
        purchasable=sorted(stripe_billing.prices()) if stripe_billing.enabled() else (
            ["pro", "enterprise"] if _payments() == "mock" else []),
        managed=subscription.provider == "stripe" and bool(subscription.provider_customer_id),
        grace_ends_at=_iso(stripe_billing.grace_ends_at(subscription)),
        payments_mode=(("live" if str(settings.STRIPE_SECRET_KEY).startswith(("sk_live_", "rk_live_")) else "test")
                       if stripe_billing.enabled() else None),
    )


class UsageStatsResponse(BaseModel):
    subscription: dict
    usage: dict
    limits: dict
    projects_used: int
    submissions_this_month: int
    storage_used_gb: float


class UpgradeRequest(BaseModel):
    tier: str = Field(..., description="Target tier: trial, pro, enterprise")
    payment_method_id: Optional[str] = Field(None, description="Stripe payment method ID")


class UsageEventCreate(BaseModel):
    event_type: str = Field(..., description="Event type: submission_created, analysis_run, file_uploaded, api_call, report_generated")
    metadata: Optional[dict] = None


class TierInfo(BaseModel):
    id: str
    name: str
    price_monthly: int
    limits: dict
    features: list
    purchasable: bool = False


@router.get("/subscription", response_model=SubscriptionResponse)
def get_subscription(
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Get current subscription details for organization.
    
    Automatically creates trial subscription if none exists.
    """
    service = SubscriptionService(db)
    subscription = service.get_subscription(org_id)
    
    return _subscription_response(service, subscription)


@router.get("/usage", response_model=UsageStatsResponse)
def get_usage_stats(
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Get comprehensive usage statistics for organization.
    
    Shows current usage vs limits for all metrics:
    - Projects count
    - Submissions per month
    - Analysis runs per day
    - Storage usage (GB)
    - Team members
    - Knowledge base sources
    """
    service = SubscriptionService(db)
    stats = service.get_usage_stats(org_id)
    
    return UsageStatsResponse(**stats)


def _over(service: SubscriptionService, org_id: UUID, tier: str) -> list:
    """Quantities the organization already uses more of than `tier` allows."""
    limits = service.get_tier_limits(tier)
    over = []
    for key, limit in limits.items():
        name = key[4:]
        if name == "file_size_mb" or limit == -1:
            continue
        if service._get_current_usage(org_id, name) > limit:
            over.append(name)
    return over


@router.post("/upgrade", dependencies=[Depends(require("org:manage_billing"))])
def change_plan(
    request: UpgradeRequest,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Move the organization to another plan, higher or lower.

    Nothing is deleted by moving down: what is over the lower plan's limits
    stays, and only new work of that kind is refused. `over_limit` in the
    answer names those quantities.

    - Development (mock billing): the plan changes at once, without payment.
    - Stripe, with a paid subscription: the subscription's price is changed at
      Stripe, with the difference credited or charged pro rata.
    - Stripe, without a paid subscription: 409, a first plan is bought through checkout.
    """
    if request.tier not in SUBSCRIPTION_TIERS:
        raise HTTPException(status_code=400, detail=f"Invalid tier. Available: {', '.join(SUBSCRIPTION_TIERS.keys())}")
    service = SubscriptionService(db)
    current_sub = service.get_subscription(org_id)
    if current_sub.plan == request.tier and current_sub.status.value in ("active", "trial"):
        raise HTTPException(status_code=400, detail=tr("The organization is already on this plan."))
    previous_plan = current_sub.plan

    if settings.BILLING_PROVIDER != "mock":
        if not stripe_billing.enabled():
            raise HTTPException(status_code=501, detail=tr("Online payments are not set up for this installation."))
        if not stripe_billing.has_live_subscription(current_sub):
            raise HTTPException(status_code=409, detail=tr("Plans are paid for online: start a checkout to change the plan."))
        if request.tier not in stripe_billing.prices():
            # the free trial is not a plan to move to: cancelling ends the paid plan
            raise HTTPException(status_code=400, detail=tr("This plan cannot be bought online."))
        try:
            subscription = stripe_billing.change_plan(db, current_sub, request.tier)
        except BillingError as e:
            raise _refused(e)
    else:
        # Mock billing takes no payment, so in production it would be a free plan for anyone
        if settings.ENVIRONMENT.lower() == "production":
            raise HTTPException(
                status_code=501,
                detail="Online upgrades are not available yet. Please contact support to change your plan."
            )
        subscription = service.upgrade_subscription(org_id=org_id, new_tier=request.tier,
                                                    payment_method_id=request.payment_method_id)
        audit.record(db, "plan.changed", org_id=org_id, user=current_user, resource=("subscription", subscription.id),
                     details={"changes": {"plan": {"from": previous_plan, "to": request.tier}}})
        db.commit()

    service.track_usage_event(org_id=org_id, event_type="subscription_changed",
                              metadata={"from_tier": previous_plan, "to_tier": request.tier}, user_id=current_user.id)
    return {
        "message": f"Plan changed to {request.tier}",
        "subscription": _subscription_response(service, subscription),
        "over_limit": _over(service, org_id, request.tier),
    }


@router.post("/cancel", dependencies=[Depends(require("org:manage_billing"))])
def cancel_subscription(
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Cancel subscription at end of current period.
    
    Subscription remains active until period end, then reverts to trial.
    """
    service = SubscriptionService(db)
    current = service.get_subscription(org_id)
    if current.provider == "stripe" and current.provider_subscription_id:
        # The provider stops the renewal; our record follows what it answers
        try:
            subscription = stripe_billing.cancel_at_period_end(db, current)
        except BillingError as e:
            raise HTTPException(status_code=502, detail=tr("The payment service did not accept the request: {reason}",
                                                           reason=str(e)))
    else:
        subscription = service.cancel_subscription(org_id)
    audit.record(db, "plan.cancelled", org_id=org_id, user=current_user, resource=("subscription", subscription.id),
                 details={"plan": subscription.plan,
                          "ends": subscription.current_period_end.isoformat() if subscription.current_period_end else None})
    
    # Track cancellation
    service.track_usage_event(
        org_id=org_id,
        event_type="subscription_canceled",
        user_id=current_user.id,
    )
    
    return {
        "message": "Subscription will be canceled at period end",
        "subscription": _subscription_response(service, subscription)
    }


class CheckoutRequest(BaseModel):
    tier: str = Field(..., description="The plan to buy: pro or enterprise")


def _billing_context(db: Session, org_id: UUID):
    if not stripe_billing.enabled():
        raise HTTPException(status_code=501, detail=tr("Online payments are not set up for this installation."))
    service = SubscriptionService(db)
    return service, service.get_subscription(org_id), db.query(Organization).filter(Organization.id == org_id).first()


def _refused(error: BillingError) -> HTTPException:
    return HTTPException(status_code=502, detail=tr("The payment service did not accept the request: {reason}",
                                                    reason=str(error)))


@router.post("/checkout", dependencies=[Depends(require("org:manage_billing"))])
def start_checkout(
    request: CheckoutRequest,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db),
):
    """
    The address of the payment page for a paid plan. The plan changes when the
    provider confirms the payment, not when this is called. An organization
    that already pays changes its plan in the portal instead (409).
    """
    service, subscription, organization = _billing_context(db, org_id)
    if request.tier not in stripe_billing.prices():
        raise HTTPException(status_code=400, detail=tr("This plan cannot be bought online."))
    if stripe_billing.has_live_subscription(subscription):
        raise HTTPException(status_code=409, detail=tr("This organization already has a paid plan: change it from "
                                                       "\"Manage subscription\"."))
    try:
        url = stripe_billing.checkout_url(db, subscription, organization, request.tier,
                                          current_user.language or organization.language)
    except BillingError as e:
        raise _refused(e)
    audit.record(db, "billing.checkout_started", org_id=org_id, user=current_user,
                 resource=("subscription", subscription.id), details={"plan": request.tier})
    db.commit()
    return {"url": url}


@router.post("/portal", dependencies=[Depends(require("org:manage_billing"))])
def open_portal(
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db),
):
    """The address of the provider's own page for the card, the plan, cancelling and invoices."""
    service, subscription, organization = _billing_context(db, org_id)
    try:
        return {"url": stripe_billing.portal_url(db, subscription, organization,
                                                 current_user.language or organization.language)}
    except BillingError as e:
        raise _refused(e)


@router.post("/sync", dependencies=[Depends(require("org:manage_billing"))])
def sync_subscription(
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db),
):
    """
    Ask the provider how the subscription stands and apply it: what the page
    does when someone comes back from paying, in case the webhook is late.
    """
    service, subscription, organization = _billing_context(db, org_id)
    try:
        stripe_billing.sync(db, subscription)
    except BillingError as e:
        raise _refused(e)
    db.refresh(subscription)
    return _subscription_response(service, subscription)


@router.get("/invoices", dependencies=[Depends(require("org:manage_billing"))])
def list_invoices(
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db),
):
    """The organization's invoices, newest first. Each links to the provider's copy and its PDF."""
    if not stripe_billing.enabled():
        return {"invoices": []}
    subscription = SubscriptionService(db).get_subscription(org_id)
    try:
        return {"invoices": stripe_billing.invoices(subscription)}
    except BillingError as e:
        raise _refused(e)


@router.post("/webhook", include_in_schema=False)
async def provider_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Where the payment provider reports what happened. Nobody is signed in:
    the body is believed only if it carries the provider's signature.
    """
    if not stripe_billing.enabled() or not settings.STRIPE_WEBHOOK_SECRET:
        raise HTTPException(status_code=404, detail="Not found")
    payload = await request.body()
    try:
        event = stripe_billing.verify(payload, request.headers.get("stripe-signature"))
    except BillingError:
        raise HTTPException(status_code=400, detail="Invalid signature")
    try:
        return {"received": True, "outcome": stripe_billing.handle(db, event)}
    except BillingError:
        # The provider could not be asked just now: answer 503 so it delivers the event again later
        db.rollback()
        raise HTTPException(status_code=503, detail="Try again later")


@router.get("/tiers", response_model=list[TierInfo])
def list_tiers():
    """
    Get all available subscription tiers with pricing and features.
    """
    tiers = []
    for tier_id, tier_data in SUBSCRIPTION_TIERS.items():
        tiers.append(TierInfo(
            id=tier_id,
            name=tier_data["name"],
            price_monthly=tier_data["price_monthly"],
            limits=tier_data["limits"],
            features=tier_data["features"],
            purchasable=(tier_id in stripe_billing.prices()) if stripe_billing.enabled() else (
                _payments() == "mock" and tier_id != "trial"),
        ))
    
    return tiers


@router.post("/usage-events")
def track_usage_event(
    event: UsageEventCreate,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Track a usage event for analytics and billing.
    
    Event types:
    - submission_created
    - analysis_run
    - file_uploaded
    - api_call
    - report_generated
    """
    service = SubscriptionService(db)
    usage_event = service.track_usage_event(
        org_id=org_id,
        event_type=event.event_type,
        metadata=event.metadata,
        user_id=current_user.id,
    )
    
    return {
        "id": usage_event.id,
        "event_type": usage_event.event_type,
        "created_at": usage_event.created_at.isoformat(),
        "message": "Usage event tracked"
    }


@router.get("/usage-history")
def get_usage_history(
    event_type: Optional[str] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    limit: int = Query(default=100, le=500),
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Get usage event history with optional filters.
    """
    service = SubscriptionService(db)
    events = service.get_usage_history(
        org_id=org_id,
        event_type=event_type,
        start_date=start_date,
        end_date=end_date,
        limit=limit
    )
    
    return {
        "events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "metadata": e.event_metadata,
                "created_at": e.created_at.isoformat()
            }
            for e in events
        ],
        "count": len(events)
    }


@router.get("/usage-summary")
def get_usage_summary(
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Get aggregated usage summary by event type.
    
    Returns counts for each event type in the specified time range.
    """
    service = SubscriptionService(db)
    summary = service.get_usage_summary(
        org_id=org_id,
        start_date=start_date,
        end_date=end_date
    )
    
    return {
        "summary": summary,
        "total_events": sum(summary.values())
    }


@router.get("/analytics")
def get_analytics(
    days: int = Query(default=30, ge=7, le=90),
    tz: str = Query(default="UTC", max_length=64, description="Time zone the days are counted in, e.g. Europe/Bucharest"),
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db),
):
    """
    Day by day over the last `days` days: analyses run, findings reported,
    model cost, submissions created and files uploaded, with totals.
    """
    return SubscriptionService(db).get_analytics(org_id, days, tz)


@router.get("/check-limit/{limit_type}")
def check_limit(
    limit_type: str,
    amount: int = Query(default=1, ge=1),
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Check if organization is within usage limits.
    
    Limit types:
    - projects
    - submissions_per_month
    - analysis_per_day
    - storage_gb
    - team_members
    - kb_sources
    """
    service = SubscriptionService(db)
    allowed, error_message = service.check_limit(
        org_id=org_id,
        limit_type=limit_type,
        requested_amount=amount
    )
    
    if not allowed:
        return {
            "allowed": False,
            "error": error_message
        }
    
    return {
        "allowed": True,
        "message": f"Within limits for {limit_type}"
    }

