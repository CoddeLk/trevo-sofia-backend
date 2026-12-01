from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.session import Base


class SofiaRiskAssessment(Base):
    __tablename__ = "sofia_risk_assessments"
    __table_args__ = (
        Index("ix_sofia_risk_user_created", "user_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    craving_intensity = Column(Integer, nullable=True)  # 0 a 10
    mood_score = Column(Integer, nullable=True)         # 1 a 5
    trigger_context = Column(String(120), nullable=True)
    notes = Column(Text, nullable=True)

    risk_score = Column(Integer, nullable=False)        # 0 a 100
    # low | moderate | high | critical
    risk_level = Column(String(20), nullable=False)
    factors = Column(JSON, nullable=False, default=list)
    recommended_action = Column(Text, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User", backref="sofia_risk_assessments")
    feedbacks = relationship(
        "SofiaAssessmentFeedback",
        back_populates="assessment",
        cascade="all, delete-orphan",
    )


class SofiaTriggerPattern(Base):
    __tablename__ = "sofia_trigger_patterns"
    __table_args__ = (
        UniqueConstraint("user_id", "context_key",
                         name="uq_sofia_user_context"),
        Index("ix_sofia_pattern_user", "user_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Ex.: "trigger:noite", "trigger:ansiedade", "window:late_night", "window:weekend"
    context_key = Column(String(140), nullable=False)
    display_label = Column(String(140), nullable=False)

    occurrences = Column(Integer, nullable=False, default=0)
    high_craving_count = Column(Integer, nullable=False, default=0)
    avg_craving = Column(Float, nullable=False, default=0.0)
    # multiplicador suavizado (0.7 a 1.6)
    learned_weight = Column(Float, nullable=False, default=1.0)

    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User", backref="sofia_trigger_patterns")


class SofiaAssessmentFeedback(Base):
    __tablename__ = "sofia_assessment_feedbacks"
    __table_args__ = (
        Index("ix_sofia_feedback_assessment", "assessment_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    assessment_id = Column(
        Integer,
        ForeignKey("sofia_risk_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    helped = Column(Boolean, nullable=False)
    post_craving_intensity = Column(
        Integer, nullable=True)  # 0 a 10 após a intervenção
    notes = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    assessment = relationship("SofiaRiskAssessment",
                              back_populates="feedbacks")
    user = relationship("User", backref="sofia_assessment_feedbacks")
