from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.relapse_log import RelapseLog
    from app.models.sobriety_tracking import SobrietyTracking
    from app.models.gamification import (
        UserGamification,
        UserMissionCompletion,
        UserTrophy,
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(
        String(180), unique=True, index=True, nullable=False
    )
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    plan_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="free"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    reset_codes: Mapped[list["PasswordResetCode"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    sobriety_tracking: Mapped[Optional["SobrietyTracking"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    relapse_logs: Mapped[list["RelapseLog"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    gamification: Mapped[Optional["UserGamification"]] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    mission_completions: Mapped[list["UserMissionCompletion"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    trophies: Mapped[list["UserTrophy"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )



class PasswordResetCode(Base):
    __tablename__ = "password_reset_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code_hash: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    used_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="reset_codes")
