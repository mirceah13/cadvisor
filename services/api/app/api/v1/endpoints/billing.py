from typing import Optional
from datetime import datetime
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core import audit
from app.core.database import get_db
from app.core.security import get_current_user
from app.core.rbac import require
from app.core.org import get_current_org_id
from app.models import User, Subscription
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


@router.post("/upgrade", dependencies=[Depends(require("org:manage_billing"))])
def upgrade_subscription(
    request: UpgradeRequest,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Upgrade subscription to a new tier.
    
    For production: Requires payment_method_id for Stripe integration.
    For development: Works with mock payment processing.
    """
    # Mock billing takes no payment, so in production it would be a free upgrade for anyone
    if settings.ENVIRONMENT.lower() == "production" and settings.BILLING_PROVIDER == "mock":
        raise HTTPException(
            status_code=501,
            detail="Online upgrades are not available yet. Please contact support to change your plan."
        )

    # Verify tier exists
    if request.tier not in SUBSCRIPTION_TIERS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid tier. Available: {', '.join(SUBSCRIPTION_TIERS.keys())}"
        )
    
    # Get current subscription
    service = SubscriptionService(db)
    current_sub = service.get_subscription(org_id)
    
    # Prevent downgrade (would need special handling)
    tier_order = ["trial", "pro", "enterprise"]
    current_idx = tier_order.index(current_sub.plan) if current_sub.plan in tier_order else 0
    new_idx = tier_order.index(request.tier)
    
    if new_idx < current_idx:
        raise HTTPException(
            status_code=400,
            detail="Downgrades not supported. Please contact support."
        )
    
    # Check if already on this tier
    if current_sub.plan == request.tier and current_sub.status.value == "active":
        raise HTTPException(
            status_code=400,
            detail=f"Already subscribed to {request.tier} tier"
        )
    
    previous_plan = current_sub.plan

    # Perform upgrade
    try:
        subscription = service.upgrade_subscription(
            org_id=org_id,
            new_tier=request.tier,
            payment_method_id=request.payment_method_id
        )
        
        # Track upgrade event
        audit.record(db, "plan.changed", org_id=org_id, user=current_user, resource=("subscription", subscription.id),
                     details={"changes": {"plan": {"from": previous_plan, "to": request.tier}}})
        service.track_usage_event(
            org_id=org_id,
            event_type="subscription_upgraded",
            metadata={
                "from_tier": previous_plan,
                "to_tier": request.tier,
            },
            user_id=current_user.id,
        )
        
        return {
            "message": f"Successfully upgraded to {request.tier} tier",
            "subscription": _subscription_response(service, subscription)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upgrade failed: {str(e)}")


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
            features=tier_data["features"]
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

