from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class OnboardingQuestionnaireRequest(BaseModel):
    weekly_bet_days_initial: int = Field(..., ge=0, le=7)


class RelapseRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)


class SobrietyStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    weekly_bet_days_initial: Optional[int] = None
    days_without_betting: int
    streak_started_at: datetime
    last_relapse_at: Optional[datetime] = None
    relapse_count: int
