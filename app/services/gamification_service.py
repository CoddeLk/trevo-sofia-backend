from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.gamification import (
    StoreItem,
    Trophy,
    UserGamification,
    UserMissionCompletion,
    UserPurchase,
    UserTrophy,
)
from app.models.sobriety_tracking import SobrietyTracking
from app.models.user import User

MISSION_MILESTONE_RULES: dict[str, int] = {
    "FIRST_MISSION": 1,
    "MISSIONS_10": 10,
    "MISSIONS_30": 30,
}


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _calculate_days_clean(db: Session, user: User, now: datetime) -> int:
    tracking = (
        db.query(SobrietyTracking)
        .filter(SobrietyTracking.user_id == user.id)
        .first()
    )
    reference_dt = _to_utc(
        tracking.started_at if tracking and tracking.started_at else user.created_at)
    if reference_dt is None:
        return 0
    return max(0, (now - reference_dt).days)


def get_or_create_user_gamification(db: Session, user_id: int) -> UserGamification:
    profile = (
        db.query(UserGamification)
        .filter(UserGamification.user_id == user_id)
        .first()
    )
    if profile:
        return profile

    profile = UserGamification(user_id=user_id, xp=0, level=1, coins=0)
    db.add(profile)
    try:
        db.commit()
        db.refresh(profile)
    except IntegrityError:
        db.rollback()
        profile = (
            db.query(UserGamification)
            .filter(UserGamification.user_id == user_id)
            .first()
        )
        if not profile:
            raise
    return profile


def sync_user_trophies(db: Session, user: User) -> list[Trophy]:
    """
    Desbloqueia automaticamente troféus com base em dias sem apostar
    (required_streak_days) e marcos de missões concluídas.
    Retorna apenas os troféus recém-desbloqueados.
    """
    now = datetime.now(timezone.utc)
    days_clean = _calculate_days_clean(db, user, now)

    total_missions = (
        db.query(func.count(UserMissionCompletion.id))
        .filter(UserMissionCompletion.user_id == user.id)
        .scalar()
        or 0
    )

    unlocked_ids = {
        row[0]
        for row in db.query(UserTrophy.trophy_id)
        .filter(UserTrophy.user_id == user.id)
        .all()
    }

    trophies = db.query(Trophy).order_by(Trophy.id.asc()).all()
    newly_unlocked: list[Trophy] = []

    for trophy in trophies:
        if trophy.id in unlocked_ids:
            continue

        code = (trophy.code or "").upper()
        required_missions = MISSION_MILESTONE_RULES.get(code)

        unlocked_by_missions = (
            required_missions is not None and total_missions >= required_missions
        )
        unlocked_by_streak = (
            trophy.required_streak_days is not None
            and days_clean >= trophy.required_streak_days
        )

        if unlocked_by_missions or unlocked_by_streak:
            db.add(UserTrophy(user_id=user.id, trophy_id=trophy.id))
            newly_unlocked.append(trophy)

    if not newly_unlocked:
        return []

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # Em caso de corrida simultânea, reconsulta os troféus realmente inseridos agora
        current_unlocked_ids = {
            row[0]
            for row in db.query(UserTrophy.trophy_id)
            .filter(UserTrophy.user_id == user.id)
            .all()
        }
        newly_unlocked = [
            t for t in newly_unlocked if t.id in current_unlocked_ids
        ]

    return newly_unlocked


def buy_store_item(
    db: Session,
    user_id: int,
    item_id: int,
) -> tuple[UserPurchase, StoreItem, int]:
    """
    Executa a compra de um item da loja (RN 08) validando:
    - Existência e disponibilidade do item
    - Se item permanente já foi adquirido
    - Saldo suficiente de moedas
    """
    item = (
        db.query(StoreItem)
        .filter(StoreItem.id == item_id, StoreItem.is_active.is_(True))
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item não encontrado ou indisponível na loja.",
        )

    if not item.is_consumable:
        already_owned = (
            db.query(UserPurchase.id)
            .filter(
                UserPurchase.user_id == user_id,
                UserPurchase.item_id == item.id,
            )
            .first()
        )
        if already_owned:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Você já possui este item.",
            )

    profile = get_or_create_user_gamification(db, user_id)

    # Tenta bloqueio pessimista quando o banco suportar; se não, segue com a sessão atual
    dialect_name = db.get_bind().dialect.name if db.get_bind() is not None else ""
    if dialect_name == "postgresql":
        locked_profile = (
            db.query(UserGamification)
            .filter(UserGamification.id == profile.id)
            .with_for_update()
            .first()
        )
        if locked_profile:
            profile = locked_profile

    if profile.coins < item.price_coins:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Saldo insuficiente. Você tem {profile.coins} moedas "
                f"e precisa de {item.price_coins}."
            ),
        )

    profile.coins -= item.price_coins
    purchase = UserPurchase(
        user_id=user_id,
        item_id=item.id,
        price_paid=item.price_coins,
    )
    db.add(purchase)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não foi possível concluir a compra no momento. Tente novamente.",
        )

    db.refresh(purchase)
    db.refresh(profile)

    return purchase, item, profile.coins
