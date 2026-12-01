from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.relapse_log import RelapseLog
from app.models.sobriety_tracking import SobrietyTracking
from app.models.user import User
from app.schemas.tracking import (
    OnboardingQuestionnaireRequest,
    RelapseRequest,
    SobrietyStatusResponse,
)

router = APIRouter(prefix="/tracking", tags=["Tracking"])


def _build_status_response(db: Session, user: User) -> SobrietyStatusResponse:
    now = datetime.now(timezone.utc)
    tracking = (
        db.query(SobrietyTracking)
        .filter(SobrietyTracking.user_id == user.id)
        .first()
    )
    relapses = (
        db.query(RelapseLog)
        .filter(RelapseLog.user_id == user.id)
        .order_by(RelapseLog.created_at.desc())
        .all()
    )

    started_at = tracking.started_at if tracking else user.created_at
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)

    days_without_betting = max(0, (now - started_at).days)
    last_relapse_at = relapses[0].created_at if relapses else None

    return SobrietyStatusResponse(
        weekly_bet_days_initial=None,
        days_without_betting=days_without_betting,
        streak_started_at=started_at,
        last_relapse_at=last_relapse_at,
        relapse_count=len(relapses),
    )


@router.get("/status", response_model=SobrietyStatusResponse)
def get_sobriety_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _build_status_response(db, current_user)


@router.post("/onboarding", response_model=SobrietyStatusResponse)
def submit_onboarding(
    payload: OnboardingQuestionnaireRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tracking = (
        db.query(SobrietyTracking)
        .filter(SobrietyTracking.user_id == current_user.id)
        .first()
    )
    if not tracking:
        tracking = SobrietyTracking(
            user_id=current_user.id,
            started_at=datetime.now(timezone.utc),
        )
        db.add(tracking)
        db.commit()
        db.refresh(tracking)

    response = _build_status_response(db, current_user)
    response.weekly_bet_days_initial = payload.weekly_bet_days_initial
    return response


@router.post("/relapse", response_model=SobrietyStatusResponse, status_code=status.HTTP_201_CREATED)
def register_relapse(
    payload: RelapseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    relapse = RelapseLog(
        user_id=current_user.id,
        notes=payload.note,
    )
    db.add(relapse)

    tracking = (
        db.query(SobrietyTracking)
        .filter(SobrietyTracking.user_id == current_user.id)
        .first()
    )
    if tracking:
        tracking.started_at = now
    else:
        tracking = SobrietyTracking(
            user_id=current_user.id,
            started_at=now,
        )
        db.add(tracking)

    db.commit()
    return _build_status_response(db, current_user)
