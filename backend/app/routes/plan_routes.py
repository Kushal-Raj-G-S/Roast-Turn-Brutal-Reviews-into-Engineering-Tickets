"""
Plan management routes.

GET /user/plan  — current plan + usage for the authenticated user

Users can't change their own plan: only the project owner does, in Supabase.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select, func

from app.database.auth_supabase import get_current_user
from app.models.models_supabase import Profile
from app.models.bulk_models import Upload
from app.models.usage_models import get_monthly_usage, get_current_month
from app.core.plans import get_limits

router = APIRouter(prefix="/user", tags=["plan"])


# ---------------------------------------------------------------------------
# Response schema
# ---------------------------------------------------------------------------

class PlanResponse(BaseModel):
    plan: str
    label: str
    uploads_used: int
    uploads_limit: int | None      # None = unlimited
    reviews_limit: int | None      # None = unlimited
    reset_date: str                # ISO date — first day of next month


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_bulk_session():
    """Re-use the same engine the bulk API created."""
    from app.api.bulk_api import get_engine_instance
    engine = get_engine_instance()
    if not engine:
        raise HTTPException(status_code=503, detail="Database not initialised")
    with Session(engine) as session:
        yield session


def _month_upload_count(session: Session, user_id) -> int:
    """Count uploads for the current calendar month using usage tracking."""
    return get_monthly_usage(session, str(user_id))


def _next_reset() -> str:
    """Return first day of next month as ISO date."""
    now = datetime.now(timezone.utc)
    if now.month == 12:
        return datetime(now.year + 1, 1, 1).date().isoformat()
    return datetime(now.year, now.month + 1, 1).date().isoformat()


# ---------------------------------------------------------------------------
# GET /user/plan
# ---------------------------------------------------------------------------

@router.get("/plan", response_model=PlanResponse)
def get_user_plan(
    session: Session = Depends(_get_bulk_session),
    user: Profile = Depends(get_current_user),
):
    """Return the current plan and this month's upload usage."""
    plan = getattr(user, "plan", "free") or "free"
    limits = get_limits(plan)

    uploads_used = _month_upload_count(session, user.id)

    return PlanResponse(
        plan=plan,
        label=limits["label"],
        uploads_used=uploads_used,
        uploads_limit=limits["uploads_per_month"],
        reviews_limit=limits["max_reviews"],
        reset_date=_next_reset(),
    )
