from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.gamification import (
    Mission,
    StoreItem,
    Trophy,
    UserGamification,
    UserMissionCompletion,
    UserPurchase,
    UserTrophy,
)
from app.models.sobriety_tracking import SobrietyTracking
from app.models.user import User
from app.schemas.gamification import (
    GamificationSummaryResponse,
    MissionCompleteResponse,
    MissionResponse,
    PurchaseItemResponse,
    RankingEntryResponse,
    StoreItemResponse,
    TrophyResponse,
    UserPurchaseHistoryResponse,
)
from app.services.gamification_service import buy_store_item, sync_user_trophies

router = APIRouter(prefix="/gamification", tags=["Gamification"])

XP_PER_LEVEL = 100


def _calculate_level(xp: int) -> int:
    return max(1, (xp // XP_PER_LEVEL) + 1)


def _get_or_create_gamification(db: Session, user_id: int) -> UserGamification:
    profile = (
        db.query(UserGamification)
        .filter(UserGamification.user_id == user_id)
        .first()
    )
    if not profile:
        profile = UserGamification(user_id=user_id, coins=0, xp=0, level=1)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def _calculate_streak_days(tracking: SobrietyTracking | None, now: datetime) -> int:
    if not tracking or not tracking.started_at:
        return 0
    started_at = tracking.started_at
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)
    delta_days = (now - started_at).days
    return max(0, delta_days)


@router.get("/summary", response_model=GamificationSummaryResponse)
def get_gamification_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = _get_or_create_gamification(db, current_user.id)
    sync_user_trophies(db, current_user)

    unlocked_count = (
        db.query(func.count(UserTrophy.id))
        .filter(UserTrophy.user_id == current_user.id)
        .scalar()
        or 0
    )
    return GamificationSummaryResponse(
        user_id=current_user.id,
        coins=profile.coins,
        xp=profile.xp,
        level=profile.level,
        unlocked_trophies_count=unlocked_count,
        updated_at=profile.updated_at,
    )


@router.get("/missions", response_model=list[MissionResponse])
def list_missions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    today = datetime.now(timezone.utc).date()
    missions = (
        db.query(Mission)
        .filter(Mission.is_active.is_(True))
        .order_by(Mission.id.asc())
        .all()
    )

    completed_today_ids = {
        row[0]
        for row in db.query(UserMissionCompletion.mission_id)
        .filter(
            UserMissionCompletion.user_id == current_user.id,
            UserMissionCompletion.completed_date == today,
        )
        .all()
    }

    return [
        MissionResponse(
            id=mission.id,
            title=mission.title,
            description=mission.description,
            reward_coins=mission.reward_coins,
            reward_xp=mission.reward_xp,
            is_daily=mission.is_daily,
            is_active=mission.is_active,
            completed_today=mission.id in completed_today_ids,
        )
        for mission in missions
    ]


@router.post("/missions/{mission_id}/complete", response_model=MissionCompleteResponse)
def complete_mission(
    mission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mission = (
        db.query(Mission)
        .filter(Mission.id == mission_id, Mission.is_active.is_(True))
        .first()
    )
    if not mission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Missão não encontrada ou inativa.",
        )

    now = datetime.now(timezone.utc)
    today = now.date()

    already_completed = (
        db.query(UserMissionCompletion)
        .filter(
            UserMissionCompletion.user_id == current_user.id,
            UserMissionCompletion.mission_id == mission.id,
            UserMissionCompletion.completed_date == today,
        )
        .first()
    )
    if already_completed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Esta missão já foi concluída hoje.",
        )

    profile = _get_or_create_gamification(db, current_user.id)

    completion = UserMissionCompletion(
        user_id=current_user.id,
        mission_id=mission.id,
        completed_date=today,
        completed_at=now,
    )
    db.add(completion)

    profile.coins += mission.reward_coins
    profile.xp += mission.reward_xp
    profile.level = _calculate_level(profile.xp)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Esta missão já foi concluída hoje.",
        )

    sync_user_trophies(db, current_user)
    db.refresh(profile)

    return MissionCompleteResponse(
        message="Missão concluída com sucesso!",
        mission_id=mission.id,
        completed_date=today,
        coins_earned=mission.reward_coins,
        xp_earned=mission.reward_xp,
        total_coins=profile.coins,
        total_xp=profile.xp,
        current_level=profile.level,
    )


@router.get("/trophies", response_model=list[TrophyResponse])
def list_trophies(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sync_user_trophies(db, current_user)

    trophies = db.query(Trophy).order_by(Trophy.id.asc()).all()
    unlocked_rows = (
        db.query(UserTrophy)
        .filter(UserTrophy.user_id == current_user.id)
        .all()
    )
    unlocked_map = {row.trophy_id: row.unlocked_at for row in unlocked_rows}

    return [
        TrophyResponse(
            id=trophy.id,
            code=trophy.code,
            name=trophy.name,
            description=trophy.description,
            required_streak_days=trophy.required_streak_days,
            unlocked=trophy.id in unlocked_map,
            unlocked_at=unlocked_map.get(trophy.id),
        )
        for trophy in trophies
    ]


@router.get("/ranking", response_model=list[RankingEntryResponse])
def get_ranking(
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    now = datetime.now(timezone.utc)

    users = db.query(User).filter(User.is_active.is_(True)).all()
    trackings = {
        row.user_id: row for row in db.query(SobrietyTracking).all()
    }
    mission_counts = dict(
        db.query(
            UserMissionCompletion.user_id,
            func.count(UserMissionCompletion.id),
        )
        .group_by(UserMissionCompletion.user_id)
        .all()
    )

    entries = []
    for user in users:
        streak_days = _calculate_streak_days(trackings.get(user.id), now)
        completed_missions_count = int(mission_counts.get(user.id, 0))
        score = (streak_days * 10) + (completed_missions_count * 5)
        entries.append(
            {
                "user_id": user.id,
                "user_name": user.name,
                "streak_days": streak_days,
                "completed_missions_count": completed_missions_count,
                "score": score,
            }
        )

    entries.sort(
        key=lambda item: (
            item["score"],
            item["streak_days"],
            item["completed_missions_count"],
        ),
        reverse=True,
    )

    safe_limit = max(1, min(limit, 100))
    return [
        RankingEntryResponse(
            position=idx + 1,
            user_id=item["user_id"],
            user_name=item["user_name"],
            streak_days=item["streak_days"],
            completed_missions_count=item["completed_missions_count"],
            score=item["score"],
        )
        for idx, item in enumerate(entries[:safe_limit])
    ]


# --- Loja Virtual (RN 08) ---


@router.get("/store", response_model=list[StoreItemResponse])
def list_store_items(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items = (
        db.query(StoreItem)
        .filter(StoreItem.is_active.is_(True))
        .order_by(StoreItem.price_coins.asc(), StoreItem.id.asc())
        .all()
    )
    owned_ids = {
        row.item_id
        for row in db.query(UserPurchase.item_id)
        .filter(UserPurchase.user_id == current_user.id)
        .all()
    }

    result: list[StoreItemResponse] = []
    for item in items:
        item_resp = StoreItemResponse.model_validate(item)
        item_resp.owned = item.id in owned_ids
        result.append(item_resp)
    return result


@router.post(
    "/store/buy/{item_id}",
    response_model=PurchaseItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def purchase_store_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    purchase, item, remaining_coins = buy_store_item(
        db, current_user.id, item_id)
    item_resp = StoreItemResponse.model_validate(item)
    item_resp.owned = True

    return PurchaseItemResponse(
        message=f"Item '{item.name}' adquirido com sucesso!",
        item=item_resp,
        remaining_coins=remaining_coins,
        purchased_at=purchase.purchased_at,
    )


@router.get("/store/my-items", response_model=list[UserPurchaseHistoryResponse])
def list_my_purchased_items(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    purchases = (
        db.query(UserPurchase)
        .filter(UserPurchase.user_id == current_user.id)
        .order_by(UserPurchase.purchased_at.desc())
        .all()
    )
    response: list[UserPurchaseHistoryResponse] = []
    for purchase in purchases:
        item_resp = StoreItemResponse.model_validate(purchase.item)
        item_resp.owned = True
        response.append(
            UserPurchaseHistoryResponse(
                id=purchase.id,
                price_paid=purchase.price_paid,
                purchased_at=purchase.purchased_at,
                item=item_resp,
            )
        )
    return response
