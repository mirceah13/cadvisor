"""
Subscription & Billing Service - Manages subscriptions, usage tracking, and limits
"""
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import (
    Subscription, SubscriptionStatus, UsageEvent, OrgMember, OrgMemberStatus,
    Project, Submission, AnalysisRun, File, KnowledgeSource,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


# Subscription tier definitions
SUBSCRIPTION_TIERS = {
    "trial": {
        "name": "Trial",
        "price_monthly": 0,
        "limits": {
            "max_projects": 3,
            "max_submissions_per_month": 10,
            "max_file_size_mb": 50,
            "max_analysis_per_day": 5,
            "max_storage_gb": 1,
            "max_team_members": 3,
            "max_kb_sources": 5
        },
        "features": [
            "Basic compliance checks",
            "PDF report generation",
            "Email support"
        ]
    },
    "pro": {
        "name": "Professional",
        "price_monthly": 99,
        "limits": {
            "max_projects": 20,
            "max_submissions_per_month": 100,
            "max_file_size_mb": 500,
            "max_analysis_per_day": 50,
            "max_storage_gb": 50,
            "max_team_members": 10,
            "max_kb_sources": 50
        },
        "features": [
            "All compliance checks",
            "Advanced AI analysis",
            "Custom templates",
            "Priority support",
            "API access"
        ]
    },
    "enterprise": {
        "name": "Enterprise",
        "price_monthly": 499,
        "limits": {
            "max_projects": -1,  # unlimited
            "max_submissions_per_month": -1,
            "max_file_size_mb": 2000,
            "max_analysis_per_day": -1,
            "max_storage_gb": 500,
            "max_team_members": -1,
            "max_kb_sources": -1
        },
        "features": [
            "Unlimited everything",
            "Custom integrations",
            "Dedicated support",
            "SLA guarantee",
            "On-premise option"
        ]
    }
}


class SubscriptionService:
    """Service for managing subscriptions and usage limits"""

    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------ #
    # Subscription
    # ------------------------------------------------------------------ #
    def get_subscription(self, org_id: UUID) -> Subscription:
        """The organization's subscription (one row per org); a trial is created if missing."""
        subscription = self.db.query(Subscription).filter(
            Subscription.org_id == org_id
        ).first()
        if not subscription:
            subscription = self._create_trial_subscription(org_id)
        return subscription

    def _create_trial_subscription(self, org_id: UUID) -> Subscription:
        trial_end = _now() + timedelta(days=14)
        subscription = Subscription(
            org_id=org_id,
            provider="mock",
            plan="trial",
            status=SubscriptionStatus.TRIAL,
            trial_ends_at=trial_end,
            current_period_start=_now(),
            current_period_end=trial_end,
            limits=dict(SUBSCRIPTION_TIERS["trial"]["limits"]),
        )
        self.db.add(subscription)
        self.db.commit()
        self.db.refresh(subscription)
        return subscription

    def upgrade_subscription(
        self,
        org_id: UUID,
        new_tier: str,
        payment_method_id: Optional[str] = None
    ) -> Subscription:
        """Move the organization to a new tier (mock billing: no payment is taken)."""
        if new_tier not in SUBSCRIPTION_TIERS:
            raise ValueError(f"Invalid tier: {new_tier}")

        subscription = self.get_subscription(org_id)
        subscription.plan = new_tier
        subscription.status = SubscriptionStatus.ACTIVE
        subscription.trial_ends_at = None
        subscription.cancel_at_period_end = False
        subscription.current_period_start = _now()
        subscription.current_period_end = _now() + timedelta(days=30)
        subscription.limits = dict(SUBSCRIPTION_TIERS[new_tier]["limits"])

        if payment_method_id:
            subscription.provider_customer_id = f"mock_cus_{org_id}"
            subscription.provider_subscription_id = f"mock_sub_{org_id}"

        self.db.commit()
        self.db.refresh(subscription)
        return subscription

    def cancel_subscription(self, org_id: UUID) -> Subscription:
        """Flag the subscription to end at the close of the current period."""
        subscription = self.get_subscription(org_id)
        subscription.cancel_at_period_end = True
        self.db.commit()
        self.db.refresh(subscription)
        return subscription

    # ------------------------------------------------------------------ #
    # Limits
    # ------------------------------------------------------------------ #
    def get_tier_limits(self, tier: str) -> Dict[str, Any]:
        """Default limits for a tier"""
        return SUBSCRIPTION_TIERS.get(tier, SUBSCRIPTION_TIERS["trial"])["limits"]

    def get_tier_info(self, tier: str) -> Dict[str, Any]:
        """Full tier information"""
        return SUBSCRIPTION_TIERS.get(tier, SUBSCRIPTION_TIERS["trial"])

    def get_limits(self, subscription: Subscription) -> Dict[str, Any]:
        """
        Effective limits: the tier defaults, overridden by whatever is stored
        on the subscription row (older rows use max_users for team members).
        """
        limits = dict(self.get_tier_limits(subscription.plan))
        stored = dict(subscription.limits or {})
        if "max_users" in stored and "max_team_members" not in stored:
            stored["max_team_members"] = stored["max_users"]
        stored.pop("max_users", None)
        limits.update({k: v for k, v in stored.items() if k.startswith("max_")})
        return limits

    def check_limit(
        self,
        org_id: UUID,
        limit_type: str,
        requested_amount: int = 1
    ) -> tuple[bool, Optional[str]]:
        """Whether the organization may use `requested_amount` more of `limit_type`."""
        subscription = self.get_subscription(org_id)
        limits = self.get_limits(subscription)

        if subscription.status == SubscriptionStatus.TRIAL and subscription.trial_ends_at:
            if _now() > subscription.trial_ends_at:
                return False, "Trial period has expired. Please upgrade to continue."

        if subscription.status in (
            SubscriptionStatus.CANCELLED, SubscriptionStatus.PAST_DUE, SubscriptionStatus.EXPIRED
        ):
            return False, f"Subscription is {subscription.status.value}. Please update billing."

        limit_value = limits.get(f"max_{limit_type}")
        if limit_value is None:
            return False, f"Unknown limit type: {limit_type}"
        if limit_value == -1:  # unlimited
            return True, None

        current_usage = self._get_current_usage(org_id, limit_type)
        if current_usage + requested_amount > limit_value:
            return False, f"Limit exceeded: {limit_type} (current: {current_usage}, limit: {limit_value})"
        return True, None

    def _storage_bytes(self, org_id: UUID) -> int:
        return self.db.query(func.coalesce(func.sum(File.size_bytes), 0)).filter(
            File.org_id == org_id,
            File.is_deleted == False,  # noqa: E712
        ).scalar() or 0

    def _get_current_usage(self, org_id: UUID, usage_type: str) -> int:
        """Current usage count for one limit type"""
        if usage_type == "projects":
            return self.db.query(func.count(Project.id)).filter(
                Project.org_id == org_id,
                Project.is_deleted == False,  # noqa: E712
            ).scalar() or 0

        if usage_type == "submissions_per_month":
            start_of_month = _now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            return self.db.query(func.count(Submission.id)).join(
                Project, Submission.project_id == Project.id
            ).filter(
                Project.org_id == org_id,
                Submission.created_at >= start_of_month
            ).scalar() or 0

        if usage_type == "analysis_per_day":
            start_of_day = _now().replace(hour=0, minute=0, second=0, microsecond=0)
            return self.db.query(func.count(AnalysisRun.id)).filter(
                AnalysisRun.org_id == org_id,
                AnalysisRun.created_at >= start_of_day
            ).scalar() or 0

        if usage_type == "storage_gb":
            return int(self._storage_bytes(org_id) / (1024 ** 3))

        if usage_type == "team_members":
            return self.db.query(func.count(OrgMember.id)).filter(
                OrgMember.org_id == org_id,
                OrgMember.status != OrgMemberStatus.SUSPENDED
            ).scalar() or 0

        if usage_type == "kb_sources":
            return self.db.query(func.count(KnowledgeSource.id)).filter(
                KnowledgeSource.org_id == org_id
            ).scalar() or 0

        return 0

    def get_usage_stats(self, org_id: UUID) -> Dict[str, Any]:
        """Usage against limits for every metered quantity."""
        subscription = self.get_subscription(org_id)
        limits = self.get_limits(subscription)

        usage: Dict[str, Any] = {}
        for limit_key, limit in limits.items():
            usage_type = limit_key[4:]  # strip "max_"
            if usage_type == "file_size_mb":
                continue  # a per-file cap, not a running total
            current = self._get_current_usage(org_id, usage_type)
            usage[usage_type] = {
                "current": current,
                "limit": limit,
                "percentage": round(current / limit * 100, 1) if limit and limit > 0 else 0,
                "remaining": (limit - current) if limit and limit > 0 else -1,
            }

        return {
            "subscription": {
                "plan": subscription.plan,
                "status": subscription.status.value,
                "trial_ends_at": subscription.trial_ends_at.isoformat() if subscription.trial_ends_at else None,
                "current_period_end": subscription.current_period_end.isoformat() if subscription.current_period_end else None,
                "cancel_at_period_end": subscription.cancel_at_period_end,
            },
            "usage": usage,
            "limits": limits,
            # Flat figures used by the billing page
            "projects_used": usage.get("projects", {}).get("current", 0),
            "submissions_this_month": usage.get("submissions_per_month", {}).get("current", 0),
            "storage_used_gb": round(self._storage_bytes(org_id) / (1024 ** 3), 2),
        }

    def check_file_size_limit(
        self,
        org_id: UUID,
        file_size_bytes: int
    ) -> tuple[bool, Optional[str]]:
        """Whether a file of this size fits the tier's per-file cap."""
        limits = self.get_limits(self.get_subscription(org_id))
        max_size_mb = limits.get("max_file_size_mb", 50)
        file_size_mb = file_size_bytes / (1024 * 1024)
        if file_size_mb > max_size_mb:
            return False, f"File size exceeds limit: {file_size_mb:.1f}MB (max: {max_size_mb}MB)"
        return True, None

    def check_storage_limit(
        self,
        org_id: UUID,
        additional_bytes: int = 0
    ) -> tuple[bool, Optional[str]]:
        """Whether storing `additional_bytes` more keeps the organization within its storage limit."""
        limits = self.get_limits(self.get_subscription(org_id))
        max_gb = limits.get("max_storage_gb", 1)
        if max_gb == -1:  # unlimited
            return True, None
        used = self._storage_bytes(org_id)
        if used + additional_bytes > max_gb * (1024 ** 3):
            return False, f"Storage limit exceeded: {used / (1024 ** 3):.2f}GB used of {max_gb}GB"
        return True, None

    # ------------------------------------------------------------------ #
    # Usage events
    # ------------------------------------------------------------------ #
    def track_usage_event(
        self,
        org_id: UUID,
        event_type: str,
        metadata: Optional[Dict[str, Any]] = None,
        user_id: Optional[UUID] = None,
    ) -> UsageEvent:
        """Record a usage event (submission_created, analysis_run, file_uploaded, ...)."""
        event = UsageEvent(
            org_id=org_id,
            user_id=user_id,
            event_type=event_type,
            event_metadata=metadata or {},
        )
        self.db.add(event)
        self.db.commit()
        self.db.refresh(event)
        return event

    def get_usage_history(
        self,
        org_id: UUID,
        event_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100
    ) -> List[UsageEvent]:
        query = self.db.query(UsageEvent).filter(UsageEvent.org_id == org_id)
        if event_type:
            query = query.filter(UsageEvent.event_type == event_type)
        if start_date:
            query = query.filter(UsageEvent.created_at >= start_date)
        if end_date:
            query = query.filter(UsageEvent.created_at <= end_date)
        return query.order_by(UsageEvent.created_at.desc()).limit(limit).all()

    def get_usage_summary(
        self,
        org_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, int]:
        query = self.db.query(
            UsageEvent.event_type,
            func.count(UsageEvent.id).label('count')
        ).filter(UsageEvent.org_id == org_id)
        if start_date:
            query = query.filter(UsageEvent.created_at >= start_date)
        if end_date:
            query = query.filter(UsageEvent.created_at <= end_date)
        return {event_type: count for event_type, count in query.group_by(UsageEvent.event_type).all()}

    def get_available_tiers(self) -> List[Dict[str, Any]]:
        return [{"id": tier_id, **tier_info} for tier_id, tier_info in SUBSCRIPTION_TIERS.items()]
