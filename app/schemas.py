from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class AgeGroupBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    slug: str | None = None
    min_age: int | None = None
    max_age: int | None = None
    description: str | None = None


class AgeGroupCreate(AgeGroupBase):
    pass


class AgeGroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    min_age: int | None = None
    max_age: int | None = None
    description: str | None = None
    question_count: int = 0
    created_at: datetime


class QuestionBase(BaseModel):
    age_group_id: int
    text: str = Field(..., min_length=1)
    question_type: Literal["multiple_choice", "yes_no", "likert", "rating", "text"] = "multiple_choice"
    options: list[str] | None = None
    source_pdf: str | None = None
    ai_reasoning: str | None = None


class QuestionCreate(QuestionBase):
    pass


class QuestionBulkCreate(BaseModel):
    questions: list[QuestionCreate]


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    age_group_id: int
    age_group_name: str | None = None
    text: str
    question_type: str
    options: list[str] | None = None
    source_pdf: str | None = None
    ai_reasoning: str | None = None
    created_at: datetime


class AnalyzedQuestionItem(BaseModel):
    text: str
    question_type: Literal["multiple_choice", "yes_no", "likert", "rating", "text"] = "multiple_choice"
    options: list[str] | None = None
    age_group_id: int
    age_group_name: str
    ai_reasoning: str | None = None


class PdfAnalysisResponse(BaseModel):
    filename: str
    extracted_count: int
    saved_count: int
    auto_saved: bool
    questions: list[AnalyzedQuestionItem]


class SurveyAgeGroupInput(BaseModel):
    age_group_id: int
    target_participants: int = Field(..., ge=1, le=5000)


class SurveyCreate(BaseModel):
    title: str | None = None
    institute_name: str = Field(..., min_length=1, max_length=200)
    latitude: float | None = None
    longitude: float | None = None
    location_accuracy: float | None = None
    location_label: str | None = None
    participant_prefix: str = Field(default="OTP", min_length=1, max_length=20)
    age_groups: list[SurveyAgeGroupInput] = Field(..., min_length=1)


class SurveyAgeGroupOut(BaseModel):
    age_group_id: int
    age_group_name: str
    target_participants: int
    completed_participants: int = 0
    question_count: int = 0


class ResponseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question_id: int
    question_text: str | None = None
    answer: str
    created_at: datetime


class ParticipantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    survey_id: int
    age_group_id: int
    age_group_name: str | None = None
    participant_code: str
    sequence_number: int
    status: str
    latitude: float | None = None
    longitude: float | None = None
    completed_at: datetime | None = None
    responses: list[ResponseOut] = []


class SurveySummaryOut(BaseModel):
    id: int
    title: str
    institute_name: str
    latitude: float | None = None
    longitude: float | None = None
    location_accuracy: float | None = None
    location_label: str | None = None
    participant_prefix: str
    status: str
    total_participants: int
    completed_participants: int
    created_at: datetime
    completed_at: datetime | None = None
    age_groups: list[SurveyAgeGroupOut] = []


class SurveyDetailOut(SurveySummaryOut):
    participants: list[ParticipantOut] = []


class ResponseItemIn(BaseModel):
    question_id: int
    answer: str = Field(..., min_length=1)


class SubmitParticipantResponsesIn(BaseModel):
    responses: list[ResponseItemIn] = Field(..., min_length=1)
    latitude: float | None = None
    longitude: float | None = None


class DashboardStatsOut(BaseModel):
    active_surveys: int
    completed_surveys: int
    total_questions: int
    total_participants: int
    completed_participants: int
    total_responses: int
    age_groups_count: int
