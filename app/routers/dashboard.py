from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import AgeGroup, Participant, Question, Response, Survey
from app.schemas import DashboardStatsOut, ParticipantOut, ResponseOut

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard/stats", response_model=DashboardStatsOut)
def get_dashboard_stats(db: Session = Depends(get_db)):
    active_surveys = db.query(Survey).filter(Survey.status == "active").count()
    completed_surveys = db.query(Survey).filter(Survey.status == "completed").count()
    total_questions = db.query(Question).count()
    total_participants = db.query(Participant).count()
    completed_participants = db.query(Participant).filter(Participant.status == "completed").count()
    total_responses = db.query(Response).count()
    age_groups_count = db.query(AgeGroup).count()

    return DashboardStatsOut(
        active_surveys=active_surveys,
        completed_surveys=completed_surveys,
        total_questions=total_questions,
        total_participants=total_participants,
        completed_participants=completed_participants,
        total_responses=total_responses,
        age_groups_count=age_groups_count,
    )


@router.get("/participants", response_model=list[ParticipantOut])
def list_all_participants(
    survey_id: int | None = Query(default=None),
    age_group_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(Participant).options(
        joinedload(Participant.age_group),
        joinedload(Participant.responses).joinedload(Response.question),
    )
    if survey_id is not None:
        query = query.filter(Participant.survey_id == survey_id)
    if age_group_id is not None:
        query = query.filter(Participant.age_group_id == age_group_id)

    participants = query.order_by(Participant.survey_id.desc(), Participant.sequence_number.asc()).all()
    return [
        ParticipantOut(
            id=p.id,
            survey_id=p.survey_id,
            age_group_id=p.age_group_id,
            age_group_name=p.age_group.name if p.age_group else None,
            participant_code=p.participant_code,
            sequence_number=p.sequence_number,
            status=p.status,
            latitude=p.latitude,
            longitude=p.longitude,
            completed_at=p.completed_at,
            responses=[
                ResponseOut(
                    id=r.id,
                    question_id=r.question_id,
                    question_text=r.question.text if r.question else None,
                    answer=r.answer,
                    created_at=r.created_at,
                )
                for r in p.responses
            ],
        )
        for p in participants
    ]
