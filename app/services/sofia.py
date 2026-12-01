from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.relapse_log import RelapseLog
from app.models.sobriety_tracking import SobrietyTracking
from app.models.sofia import (
    SofiaAssessmentFeedback,
    SofiaRiskAssessment,
    SofiaTriggerPattern,
)
from app.models.user import User
from app.schemas.sofia import RiskLevel, SofiaRiskFactor


def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _classify_risk(score: int) -> RiskLevel:
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "moderate"
    return "low"


def _normalize_trigger(trigger_context: Optional[str]) -> Optional[tuple[str, str]]:
    if not trigger_context:
        return None
    cleaned = " ".join(trigger_context.strip().lower().split())
    if not cleaned:
        return None
    return f"trigger:{cleaned}", cleaned


def _get_user_help_rate(db: Session, user_id: int) -> Optional[float]:
    feedbacks = (
        db.query(SofiaAssessmentFeedback)
        .filter(SofiaAssessmentFeedback.user_id == user_id)
        .all()
    )
    if not feedbacks:
        return None
    helped_count = sum(1 for fb in feedbacks if fb.helped)
    return helped_count / len(feedbacks)


def _build_recommended_action(
    db: Session,
    user_id: int,
    level: RiskLevel,
    trigger_context: Optional[str],
) -> str:
    trigger_tip = (
        f" Atenção redobrada ao gatilho '{trigger_context.strip()}'."
        if trigger_context and trigger_context.strip()
        else ""
    )

    help_rate = _get_user_help_rate(db, user_id)
    adaptation_note = ""
    if help_rate is not None and help_rate < 0.5:
        adaptation_note = (
            " Como as últimas sugestões tiveram baixa efetividade para você, "
            "tente trocar de ambiente imediatamente ou acionar alguém de confiança."
        )

    actions: dict[RiskLevel, str] = {
        "critical": (
            f"Risco elevado agora. Ative o modo de pausa imediata por 15 minutos, afaste-se "
            f"de telas/plataformas de aposta e fale com sua rede de apoio ou suporte.{trigger_tip}{adaptation_note}"
        ),
        "high": (
            f"Seu nível de atenção está alto. Faça a missão 'Momento de respiro', reduza o "
            f"acesso fácil a meios de pagamento e registre o que está sentindo.{trigger_tip}{adaptation_note}"
        ),
        "moderate": (
            f"Risco moderado. Mantenha sua rotina, faça o check-in diário e antecipe "
            f"planos para horários mais vulneráveis.{trigger_tip}{adaptation_note}"
        ),
        "low": (
            f"Cenário estável no momento. Continue firme na sequência atual e conclua "
            f"suas missões diárias para reforçar o hábito.{trigger_tip}{adaptation_note}"
        ),
    }
    return actions[level]


def _get_pattern_map(db: Session, user_id: int) -> dict[str, SofiaTriggerPattern]:
    patterns = (
        db.query(SofiaTriggerPattern)
        .filter(SofiaTriggerPattern.user_id == user_id)
        .all()
    )
    return {p.context_key: p for p in patterns}


def _upsert_trigger_pattern(
    db: Session,
    user_id: int,
    context_key: str,
    display_label: str,
    craving_intensity: Optional[int],
) -> None:
    pattern = (
        db.query(SofiaTriggerPattern)
        .filter(
            SofiaTriggerPattern.user_id == user_id,
            SofiaTriggerPattern.context_key == context_key,
        )
        .first()
    )
    is_high_craving = (
        1 if (craving_intensity is not None and craving_intensity >= 6) else 0
    )
    craving_val = float(
        craving_intensity) if craving_intensity is not None else None

    if pattern is None:
        initial_weight = 1.15 if is_high_craving else 1.0
        pattern = SofiaTriggerPattern(
            user_id=user_id,
            context_key=context_key,
            display_label=display_label,
            occurrences=1,
            high_craving_count=is_high_craving,
            avg_craving=craving_val if craving_val is not None else 0.0,
            learned_weight=initial_weight,
        )
        db.add(pattern)
        return

    prev_occurrences = pattern.occurrences
    new_occurrences = prev_occurrences + 1
    new_high_count = pattern.high_craving_count + is_high_craving

    if craving_val is not None:
        new_avg_craving = (
            (pattern.avg_craving * prev_occurrences) + craving_val
        ) / new_occurrences
    else:
        new_avg_craving = pattern.avg_craving

    high_ratio = new_high_count / new_occurrences
    raw_weight = 0.85 + (high_ratio * 0.65)
    clamped_weight = round(max(0.80, min(1.50, raw_weight)), 2)

    pattern.occurrences = new_occurrences
    pattern.high_craving_count = new_high_count
    pattern.avg_craving = round(new_avg_craving, 2)
    pattern.learned_weight = clamped_weight
    pattern.display_label = display_label


def evaluate_user_risk(
    db: Session,
    user: User,
    craving_intensity: Optional[int] = None,
    mood_score: Optional[int] = None,
    trigger_context: Optional[str] = None,
    now: Optional[datetime] = None,
) -> tuple[int, RiskLevel, list[SofiaRiskFactor], str, int, int]:
    current_time = _to_utc(now) or datetime.now(timezone.utc)
    score = 15
    factors: list[SofiaRiskFactor] = []
    patterns = _get_pattern_map(db, user.id)

    # 1. Tempo sem apostar (streak)
    tracking = (
        db.query(SobrietyTracking)
        .filter(SobrietyTracking.user_id == user.id)
        .first()
    )
    ref_dt = _to_utc(
        tracking.started_at if tracking and tracking.started_at else user.created_at
    )
    days_clean = max(0, (current_time - ref_dt).days) if ref_dt else 0

    if days_clean < 3:
        impact = 20
        score += impact
        factors.append(
            SofiaRiskFactor(
                code="EARLY_STREAK",
                label="Início da jornada",
                impact=impact,
                detail=f"Apenas {days_clean} dia(s) limpo(s); primeiros dias exigem maior vigilância.",
            )
        )
    elif days_clean >= 14:
        impact = -10
        score += impact
        factors.append(
            SofiaRiskFactor(
                code="STRONG_STREAK",
                label="Sequência consolidada",
                impact=impact,
                detail=f"{days_clean} dias consecutivos sem apostar reduzem a vulnerabilidade base.",
            )
        )

    # 2. Recaídas recentes (últimos 30 dias)
    window_30d = current_time - timedelta(days=30)
    relapse_query = db.query(RelapseLog).filter(RelapseLog.user_id == user.id)
    recent_relapses = 0
    for log in relapse_query.all():
        log_dt = _to_utc(
            getattr(log, "occurred_at", None) or getattr(
                log, "created_at", None)
        )
        if log_dt and log_dt >= window_30d:
            recent_relapses += 1

    if recent_relapses > 0:
        impact = min(30, recent_relapses * 15)
        score += impact
        factors.append(
            SofiaRiskFactor(
                code="RECENT_RELAPSES",
                label="Histórico recente (30d)",
                impact=impact,
                detail=f"{recent_relapses} registro(s) de recaída nos últimos 30 dias.",
            )
        )

    # 3. Intensidade de fissura (0 a 10)
    if craving_intensity is not None:
        impact = craving_intensity * 3
        score += impact
        factors.append(
            SofiaRiskFactor(
                code="CRAVING_INTENSITY",
                label="Intensidade da vontade",
                impact=impact,
                detail=f"Fissura informada em {craving_intensity}/10.",
            )
        )

    # 4. Humor (1 a 5)
    if mood_score is not None and mood_score <= 2:
        impact = 15 if mood_score == 1 else 8
        score += impact
        factors.append(
            SofiaRiskFactor(
                code="LOW_MOOD",
                label="Humor fragilizado",
                impact=impact,
                detail=f"Humor informado em {mood_score}/5.",
            )
        )

    # 5. Janela temporal sensível + aprendizado de janela
    local_now = current_time.astimezone()
    is_late_night = local_now.hour >= 22 or local_now.hour < 5
    is_weekend = local_now.weekday() >= 4
    if is_late_night or is_weekend:
        window_key = "window:late_night" if is_late_night else "window:weekend"
        learned_win = patterns.get(window_key)
        base_win_impact = 5
        if learned_win and learned_win.occurrences >= 2:
            impact = max(2, round(base_win_impact *
                         learned_win.learned_weight))
            detail = (
                f"Janela sensível com padrão aprendido ({learned_win.high_craving_count}/"
                f"{learned_win.occurrences} vezes com fissura alta; peso {learned_win.learned_weight}x)."
            )
        else:
            impact = base_win_impact
            detail = "Período noturno ou de fim de semana com maior tempo livre/exposição."

        score += impact
        factors.append(
            SofiaRiskFactor(
                code="SENSITIVE_WINDOW",
                label="Janela de maior exposição",
                impact=impact,
                detail=detail,
            )
        )

    # 6. Gatilho explícito informado pelo usuário (com aprendizado individual)
    normalized = _normalize_trigger(trigger_context)
    if normalized:
        ctx_key, label = normalized
        learned_trig = patterns.get(ctx_key)
        if learned_trig and learned_trig.occurrences >= 2:
            impact = round(8 * learned_trig.learned_weight)
            score += impact
            factors.append(
                SofiaRiskFactor(
                    code="LEARNED_TRIGGER",
                    label=f"Gatilho recorrente: {label}",
                    impact=impact,
                    detail=(
                        f"Aprendido com seu histórico: {learned_trig.high_craving_count}/"
                        f"{learned_trig.occurrences} registro(s) com fissura alta "
                        f"(média {learned_trig.avg_craving}/10, peso {learned_trig.learned_weight}x)."
                    ),
                )
            )

    final_score = max(0, min(100, score))
    level = _classify_risk(final_score)
    action = _build_recommended_action(
        db=db,
        user_id=user.id,
        level=level,
        trigger_context=trigger_context,
    )

    return final_score, level, factors, action, days_clean, recent_relapses


def create_risk_assessment(
    db: Session,
    user: User,
    craving_intensity: Optional[int] = None,
    mood_score: Optional[int] = None,
    trigger_context: Optional[str] = None,
    notes: Optional[str] = None,
) -> SofiaRiskAssessment:
    current_time = datetime.now(timezone.utc)
    final_score, level, factors, action, _, _ = evaluate_user_risk(
        db=db,
        user=user,
        craving_intensity=craving_intensity,
        mood_score=mood_score,
        trigger_context=trigger_context,
        now=current_time,
    )

    assessment = SofiaRiskAssessment(
        user_id=user.id,
        craving_intensity=craving_intensity,
        mood_score=mood_score,
        trigger_context=trigger_context,
        notes=notes,
        risk_score=final_score,
        risk_level=level,
        factors=[f.model_dump() for f in factors],
        recommended_action=action,
        created_at=current_time,
    )
    db.add(assessment)

    local_now = current_time.astimezone()
    if local_now.hour >= 22 or local_now.hour < 5:
        _upsert_trigger_pattern(
            db=db,
            user_id=user.id,
            context_key="window:late_night",
            display_label="Madrugada / Noite avançada",
            craving_intensity=craving_intensity,
        )
    elif local_now.weekday() >= 4:
        _upsert_trigger_pattern(
            db=db,
            user_id=user.id,
            context_key="window:weekend",
            display_label="Fim de semana",
            craving_intensity=craving_intensity,
        )

    normalized = _normalize_trigger(trigger_context)
    if normalized:
        ctx_key, label = normalized
        _upsert_trigger_pattern(
            db=db,
            user_id=user.id,
            context_key=ctx_key,
            display_label=label,
            craving_intensity=craving_intensity,
        )

    db.commit()
    db.refresh(assessment)
    return assessment


def record_assessment_feedback(
    db: Session,
    assessment: SofiaRiskAssessment,
    user: User,
    helped: bool,
    post_craving_intensity: Optional[int] = None,
    notes: Optional[str] = None,
) -> SofiaAssessmentFeedback:
    feedback = SofiaAssessmentFeedback(
        assessment_id=assessment.id,
        user_id=user.id,
        helped=helped,
        post_craving_intensity=post_craving_intensity,
        notes=notes,
    )
    db.add(feedback)

    normalized = _normalize_trigger(assessment.trigger_context)
    if normalized and post_craving_intensity is not None:
        ctx_key, _ = normalized
        pattern = (
            db.query(SofiaTriggerPattern)
            .filter(
                SofiaTriggerPattern.user_id == user.id,
                SofiaTriggerPattern.context_key == ctx_key,
            )
            .first()
        )
        if pattern:
            if helped and post_craving_intensity <= 3:
                pattern.learned_weight = round(
                    max(0.80, pattern.learned_weight - 0.05), 2
                )
            elif not helped and post_craving_intensity >= 6:
                pattern.learned_weight = round(
                    min(1.50, pattern.learned_weight + 0.08), 2
                )

    db.commit()
    db.refresh(feedback)
    return feedback
