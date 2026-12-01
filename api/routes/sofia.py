from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.sofia import SofiaRiskAssessment, SofiaTriggerPattern
from app.models.user import User
from app.schemas.sofia import (
    SofiaFeedbackRequest,
    SofiaFeedbackResponse,
    SofiaRiskAssessmentRequest,
    SofiaRiskAssessmentResponse,
    SofiaRiskFactor,
    SofiaRiskStatusResponse,
    SofiaTriggerPatternResponse,
)
from app.services.sofia import (
    create_risk_assessment,
    evaluate_user_risk,
    record_assessment_feedback,
)
from app.services.sofia_engagement import build_sofia_alerts, recommend_sofia_missions

router = APIRouter(prefix="/sofia", tags=["Sofia AI - Adaptive Risk"])


@router.get("/risk-status", response_model=SofiaRiskStatusResponse)
def get_risk_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    score, level, factors, action, days_clean, recent_relapses = evaluate_user_risk(
        db=db,
        user=current_user,
    )
    last_assessment = (
        db.query(SofiaRiskAssessment)
        .filter(SofiaRiskAssessment.user_id == current_user.id)
        .order_by(SofiaRiskAssessment.created_at.desc())
        .first()
    )
    trigger_ctx = last_assessment.trigger_context if last_assessment else None
    alerts = build_sofia_alerts(
        level=level,
        factors=factors,
        trigger_context=trigger_ctx,
    )
    missions = recommend_sofia_missions(
        db=db,
        user_id=current_user.id,
        level=level,
        trigger_context=trigger_ctx,
    )

    return SofiaRiskStatusResponse(
        current_risk_score=score,
        current_risk_level=level,
        days_clean=days_clean,
        recent_relapses_30d=recent_relapses,
        last_assessment_at=last_assessment.created_at if last_assessment else None,
        factors=factors,
        recommended_action=action,
        alerts=alerts,
        recommended_missions=missions,
    )


@router.post(
    "/risk-assessment",
    response_model=SofiaRiskAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_risk_assessment(
    payload: SofiaRiskAssessmentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    assessment = create_risk_assessment(
        db=db,
        user=current_user,
        craving_intensity=payload.craving_intensity,
        mood_score=payload.mood_score,
        trigger_context=payload.trigger_context,
        notes=payload.notes,
    )
    risk_factors = [SofiaRiskFactor(**f) for f in (assessment.factors or [])]
    alerts = build_sofia_alerts(
        level=assessment.risk_level,
        factors=risk_factors,
        trigger_context=assessment.trigger_context,
    )
    missions = recommend_sofia_missions(
        db=db,
        user_id=current_user.id,
        level=assessment.risk_level,
        trigger_context=assessment.trigger_context,
    )

    return SofiaRiskAssessmentResponse(
        id=assessment.id,
        user_id=assessment.user_id,
        risk_score=assessment.risk_score,
        risk_level=assessment.risk_level,
        factors=risk_factors,
        recommended_action=assessment.recommended_action,
        alerts=alerts,
        recommended_missions=missions,
        craving_intensity=assessment.craving_intensity,
        mood_score=assessment.mood_score,
        trigger_context=assessment.trigger_context,
        created_at=assessment.created_at,
    )


@router.get("/risk-history", response_model=list[SofiaRiskAssessmentResponse])
def get_risk_history(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(SofiaRiskAssessment)
        .filter(SofiaRiskAssessment.user_id == current_user.id)
        .order_by(SofiaRiskAssessment.created_at.desc())
        .limit(limit)
        .all()
    )


@router.post(
    "/risk-assessments/{assessment_id}/feedback",
    response_model=SofiaFeedbackResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_assessment_feedback(
    assessment_id: int,
    payload: SofiaFeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    assessment = (
        db.query(SofiaRiskAssessment)
        .filter(
            SofiaRiskAssessment.id == assessment_id,
            SofiaRiskAssessment.user_id == current_user.id,
        )
        .first()
    )
    if not assessment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Avaliação de risco não encontrada para este usuário.",
        )

    return record_assessment_feedback(
        db=db,
        assessment=assessment,
        user=current_user,
        helped=payload.helped,
        post_craving_intensity=payload.post_craving_intensity,
        notes=payload.notes,
    )


@router.get("/patterns", response_model=list[SofiaTriggerPatternResponse])
def get_learned_patterns(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(SofiaTriggerPattern)
        .filter(SofiaTriggerPattern.user_id == current_user.id)
        .order_by(
            SofiaTriggerPattern.learned_weight.desc(),
            SofiaTriggerPattern.occurrences.desc(),
        )
        .all()
    )
