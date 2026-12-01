from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class GamificationSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    coins: int = Field(ge=0)
    xp: int = Field(ge=0)
    level: int = Field(ge=1)
    unlocked_trophies_count: int = Field(ge=0)
    updated_at: datetime


class MissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: Optional[str] = None
    reward_coins: int = Field(ge=0)
    reward_xp: int = Field(ge=0)
    is_daily: bool
    is_active: bool
    completed_today: bool = False


class MissionCompleteResponse(BaseModel):
    message: str
    mission_id: int
    completed_date: date
    coins_earned: int = Field(ge=0)
    xp_earned: int = Field(ge=0)
    total_coins: int = Field(ge=0)
    total_xp: int = Field(ge=0)
    current_level: int = Field(ge=1)


class TrophyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: Optional[str] = None
    required_streak_days: Optional[int] = None
    unlocked: bool = False
    unlocked_at: Optional[datetime] = None


class RankingEntryResponse(BaseModel):
    position: int = Field(ge=1)
    user_id: int
    user_name: str
    streak_days: int = Field(ge=0)
    completed_missions_count: int = Field(ge=0)
    score: int = Field(ge=0)


# --- Loja Virtual (RN 08) ---


class StoreItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: Optional[str] = None
    category: str
    price_coins: int = Field(ge=0)
    icon_name: Optional[str] = None
    is_consumable: bool
    owned: bool = False


class PurchaseItemResponse(BaseModel):
    message: str
    item: StoreItemResponse
    remaining_coins: int = Field(ge=0)
    purchased_at: datetime


class UserPurchaseHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    price_paid: int = Field(ge=0)
    purchased_at: datetime
    item: StoreItemResponse
