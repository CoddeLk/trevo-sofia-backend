from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

RiskLevel = Literal["low", "moderate", "high", "critical"]
AlertSeverity = Literal["info", "warning", "urgent"]


class SofiaRiskAssessmentRequest(BaseModel):
    craving_intensity: Optional[int] = Field(default=None, ge=0, le=10)
    mood_score: Optional[int] = Field(default=None, ge=1, le=5)
    trigger_context: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=1000)


class SofiaRiskFactor(BaseModel):
    code: str
    label: str
    impact: int
    detail: str


class SofiaAlert(BaseModel):
    code: str
    severity: AlertSeverity
    title: str
    message: str
    trigger_context: Optional[str] = None
    action_label: str


class SofiaRecommendedMission(BaseModel):
    mission_id: Optional[int] = None
    title: str
    reason: str
    priority: int = Field(ge=1, le=5)
    reward_xp: Optional[int] = None
    reward_coins: Optional[int] = None
    completed_today: bool = False


class SofiaRiskAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    risk_score: int = Field(ge=0, le=100)
    risk_level: RiskLevel
    factors: list[SofiaRiskFactor]
    recommended_action: str
    alerts: list[SofiaAlert] = Field(default_factory=list)
    recommended_missions: list[SofiaRecommendedMission] = Field(
        default_factory=list)
    craving_intensity: Optional[int] = None
    mood_score: Optional[int] = None
    trigger_context: Optional[str] = None
    created_at: datetime


class SofiaRiskStatusResponse(BaseModel):
    current_risk_score: int = Field(ge=0, le=100)
    current_risk_level: RiskLevel
    days_clean: int = Field(ge=0)
    recent_relapses_30d: int = Field(ge=0)
    last_assessment_at: Optional[datetime] = None
    factors: list[SofiaRiskFactor]
    recommended_action: str
    alerts: list[SofiaAlert] = Field(default_factory=list)
    recommended_missions: list[SofiaRecommendedMission] = Field(
        default_factory=list)


class SofiaFeedbackRequest(BaseModel):
    helped: bool
    post_craving_intensity: Optional[int] = Field(default=None, ge=0, le=10)
    notes: Optional[str] = Field(default=None, max_length=1000)


class SofiaFeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    assessment_id: int
    user_id: int
    helped: bool
    post_craving_intensity: Optional[int] = None
    notes: Optional[str] = None
    created_at: datetime


class SofiaTriggerPatternResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    context_key: str
    display_label: str
    occurrences: int
    high_craving_count: int
    avg_craving: float
    learned_weight: float
    updated_at: datetime
