from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.gamification import Mission, UserMissionCompletion
from app.schemas.sofia import (
    RiskLevel,
    SofiaAlert,
    SofiaRecommendedMission,
    SofiaRiskFactor,
)


def build_sofia_alerts(
    level: RiskLevel,
    factors: list[SofiaRiskFactor],
    trigger_context: Optional[str] = None,
) -> list[SofiaAlert]:
    alerts: list[SofiaAlert] = []
    clean_trigger = trigger_context.strip(
    ) if trigger_context and trigger_context.strip() else None

    if level == "critical":
        alerts.append(
            SofiaAlert(
                code="CRITICAL_RISK_GUARD",
                severity="urgent",
                title="Alerta de atenção máxima",
                message=(
                    "Seu score de risco está crítico agora. Faça uma pausa imediata de 15 minutos, "
                    "feche apps de aposta e acione alguém de confiança."
                ),
                trigger_context=clean_trigger,
                action_label="Iniciar pausa de 15 min",
            )
        )
    elif level == "high":
        alerts.append(
            SofiaAlert(
                code="HIGH_RISK_ALERT",
                severity="warning",
                title="Risco elevado detectado",
                message=(
                    "A Sofia identificou sinais de maior vulnerabilidade. Complete uma missão "
                    "rápida de regulação antes de tomar qualquer decisão."
                ),
                trigger_context=clean_trigger,
                action_label="Ver missão recomendada",
            )
        )
    elif level == "moderate":
        alerts.append(
            SofiaAlert(
                code="MODERATE_CHECKIN",
                severity="info",
                title="Check-in preventivo",
                message=(
                    "Cenário moderado: mantenha seu ritmo e antecipe o que fazer nos momentos "
                    "de maior ociosidade ou estresse."
                ),
                trigger_context=clean_trigger,
                action_label="Fazer check-in",
            )
        )

    if clean_trigger:
        alerts.append(
            SofiaAlert(
                code="TRIGGER_CONTEXT_ACTIVE",
                severity="warning" if level in (
                    "high", "critical") else "info",
                title=f"Gatilho em foco: {clean_trigger}",
                message=(
                    f"Você associou este momento a '{clean_trigger}'. Prepare uma resposta "
                    f"prática para não depender só da força de vontade."
                ),
                trigger_context=clean_trigger,
                action_label="Ver estratégia",
            )
        )

    learned_factor = next(
        (f for f in factors if f.code == "LEARNED_TRIGGER"), None)
    if learned_factor:
        alerts.append(
            SofiaAlert(
                code="RECURRING_PATTERN_ALERT",
                severity="warning",
                title="Padrão recorrente reconhecido pela Sofia",
                message=learned_factor.detail,
                trigger_context=clean_trigger,
                action_label="Ajustar plano",
            )
        )

    return alerts


def _completed_mission_ids_today(db: Session, user_id: int) -> set[int]:
    now_utc = datetime.now(timezone.utc)
    start_of_day = datetime(
        year=now_utc.year,
        month=now_utc.month,
        day=now_utc.day,
        tzinfo=timezone.utc,
    )

    completions = (
        db.query(UserMissionCompletion)
        .filter(UserMissionCompletion.user_id == user_id)
        .all()
    )
    completed_ids: set[int] = set()
    for item in completions:
        dt = (
            getattr(item, "completed_at", None)
            or getattr(item, "created_at", None)
        )
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt >= start_of_day:
                mission_id = getattr(item, "mission_id", None)
                if mission_id is not None:
                    completed_ids.add(int(mission_id))
    return completed_ids


def _mission_keywords_for_context(
    level: RiskLevel,
    trigger_context: Optional[str],
) -> list[str]:
    keywords: list[str] = []
    if level in ("high", "critical"):
        keywords.extend(["respiro", "pausa", "calma", "apoio", "foco"])
    elif level == "moderate":
        keywords.extend(["check-in", "rotina", "registro", "hábito"])
    else:
        keywords.extend(["sequência", "diária", "consistência", "meta"])

    if trigger_context:
        ctx = trigger_context.lower()
        if "noite" in ctx or "madrugada" in ctx or "sono" in ctx:
            keywords.extend(["sono", "noite", "descanso"])
        if "ansiedade" in ctx or "estresse" in ctx:
            keywords.extend(["respiração", "ansiedade", "mente"])
        if "dinheiro" in ctx or "pagamento" in ctx or "folga" in ctx:
            keywords.extend(["finanças", "controle", "planejamento"])

    return keywords


def recommend_sofia_missions(
    db: Session,
    user_id: int,
    level: RiskLevel,
    trigger_context: Optional[str] = None,
    limit: int = 3,
) -> list[SofiaRecommendedMission]:
    completed_today = _completed_mission_ids_today(db, user_id)
    keywords = _mission_keywords_for_context(level, trigger_context)

    missions = db.query(Mission).all()
    active_missions = [
        m for m in missions if getattr(m, "is_active", True) is not False
    ]

    scored_missions: list[tuple[int, bool, Mission]] = []
    for mission in active_missions:
        title = (getattr(mission, "title", "") or "").lower()
        desc = (getattr(mission, "description", "") or "").lower()
        haystack = f"{title} {desc}"

        match_score = sum(10 for kw in keywords if kw in haystack)
        is_done_today = mission.id in completed_today
        if is_done_today:
            match_score -= 25

        scored_missions.append((match_score, is_done_today, mission))

    scored_missions.sort(key=lambda pair: (-pair[0], pair[1], pair[2].id))

    recommendations: list[SofiaRecommendedMission] = []
    for idx, (_, is_done_today, mission) in enumerate(scored_missions[:limit], start=1):
        title = getattr(mission, "title", f"Missão #{mission.id}")
        reason = (
            "Já concluída hoje — ótimo reforço para manter o ritmo."
            if is_done_today
            else (
                f"Alinhada ao seu nível de risco ({level})"
                + (f" e ao contexto '{trigger_context.strip()}'." if trigger_context and trigger_context.strip() else ".")
            )
        )
        recommendations.append(
            SofiaRecommendedMission(
                mission_id=mission.id,
                title=title,
                reason=reason,
                priority=max(1, 6 - idx),
                reward_xp=getattr(mission, "xp_reward", None) or getattr(
                    mission, "reward_xp", None),
                reward_coins=getattr(mission, "coins_reward", None) or getattr(
                    mission, "reward_coins", None),
                completed_today=is_done_today,
            )
        )

    # Fallback caso o banco ainda não tenha missões cadastradas
    if not recommendations:
        fallback_title = (
            "Pausa consciente de 10 minutos"
            if level in ("high", "critical")
            else "Check-in de autocontrole do dia"
        )
        recommendations.append(
            SofiaRecommendedMission(
                mission_id=None,
                title=fallback_title,
                reason="Sugestão padrão da Sofia enquanto não há missões ativas cadastradas.",
                priority=4,
                completed_today=False,
            )
        )

    return recommendations
