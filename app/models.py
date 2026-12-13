from datetime import datetime, timezone
from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AgeGroup(Base):
    __tablename__ = "age_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    min_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    questions: Mapped[list["Question"]] = relationship(
        "Question", back_populates="age_group", cascade="all, delete-orphan"
    )


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    age_group_id: Mapped[int] = mapped_column(ForeignKey("age_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    question_type: Mapped[str] = mapped_column(String(50), default="multiple_choice", nullable=False)
    options: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    source_pdf: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ai_reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    age_group: Mapped["AgeGroup"] = relationship("AgeGroup", back_populates="questions")
    responses: Mapped[list["Response"]] = relationship(
        "Response", back_populates="question", cascade="all, delete-orphan"
    )


class Survey(Base):
    __tablename__ = "surveys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    institute_name: Mapped[str] = mapped_column(String(200), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    participant_prefix: Mapped[str] = mapped_column(String(20), default="OTP", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    age_group_configs: Mapped[list["SurveyAgeGroup"]] = relationship(
        "SurveyAgeGroup", back_populates="survey", cascade="all, delete-orphan"
    )
    participants: Mapped[list["Participant"]] = relationship(
        "Participant", back_populates="survey", cascade="all, delete-orphan", order_by="Participant.sequence_number"
    )


class SurveyAgeGroup(Base):
    __tablename__ = "survey_age_groups"
    __table_args__ = (UniqueConstraint("survey_id", "age_group_id", name="uq_survey_age_group"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False, index=True)
    age_group_id: Mapped[int] = mapped_column(ForeignKey("age_groups.id", ondelete="CASCADE"), nullable=False)
    target_participants: Mapped[int] = mapped_column(Integer, nullable=False)

    survey: Mapped["Survey"] = relationship("Survey", back_populates="age_group_configs")
    age_group: Mapped["AgeGroup"] = relationship("AgeGroup")


class Participant(Base):
    __tablename__ = "participants"
    __table_args__ = (UniqueConstraint("survey_id", "participant_code", name="uq_survey_participant_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False, index=True)
    age_group_id: Mapped[int] = mapped_column(ForeignKey("age_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    participant_code: Mapped[str] = mapped_column(String(40), nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    survey: Mapped["Survey"] = relationship("Survey", back_populates="participants")
    age_group: Mapped["AgeGroup"] = relationship("AgeGroup")
    responses: Mapped[list["Response"]] = relationship(
        "Response", back_populates="participant", cascade="all, delete-orphan"
    )


class Response(Base):
    __tablename__ = "responses"
    __table_args__ = (UniqueConstraint("participant_id", "question_id", name="uq_participant_question"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    participant_id: Mapped[int] = mapped_column(ForeignKey("participants.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    participant: Mapped["Participant"] = relationship("Participant", back_populates="responses")
    question: Mapped["Question"] = relationship("Question", back_populates="responses")
