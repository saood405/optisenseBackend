import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import AgeGroup, Participant, Question, Response, Survey, SurveyAgeGroup
from app.schemas import (
    ParticipantOut,
    QuestionOut,
    ResponseOut,
    SubmitParticipantResponsesIn,
    SurveyAgeGroupOut,
    SurveyCreate,
    SurveyDetailOut,
    SurveySummaryOut,
)

router = APIRouter(prefix="/api/surveys", tags=["surveys"])


def _build_survey_summary(survey: Survey, db: Session) -> SurveySummaryOut:
    total_p = len(survey.participants)
    completed_p = sum(1 for p in survey.participants if p.status == "completed")

    ag_configs: list[SurveyAgeGroupOut] = []
    for cfg in survey.age_group_configs:
        ag_completed = sum(
            1 for p in survey.participants if p.age_group_id == cfg.age_group_id and p.status == "completed"
        )
        q_count = db.query(Question).filter(Question.age_group_id == cfg.age_group_id).count()
        ag_configs.append(
            SurveyAgeGroupOut(
                age_group_id=cfg.age_group_id,
                age_group_name=cfg.age_group.name if cfg.age_group else f"Group {cfg.age_group_id}",
                target_participants=cfg.target_participants,
                completed_participants=ag_completed,
                question_count=q_count,
            )
        )

    return SurveySummaryOut(
        id=survey.id,
        title=survey.title,
        institute_name=survey.institute_name,
        latitude=survey.latitude,
        longitude=survey.longitude,
        location_accuracy=survey.location_accuracy,
        location_label=survey.location_label,
        participant_prefix=survey.participant_prefix,
        status=survey.status,
        total_participants=total_p,
        completed_participants=completed_p,
        created_at=survey.created_at,
        completed_at=survey.completed_at,
        age_groups=ag_configs,
    )


def _to_participant_out(p: Participant) -> ParticipantOut:
    return ParticipantOut(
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


@router.get("", response_model=list[SurveySummaryOut])
def list_surveys(db: Session = Depends(get_db)):
    surveys = (
        db.query(Survey)
        .options(
            joinedload(Survey.participants),
            joinedload(Survey.age_group_configs).joinedload(SurveyAgeGroup.age_group),
        )
        .order_by(Survey.created_at.desc(), Survey.id.desc())
        .all()
    )
    return [_build_survey_summary(s, db) for s in surveys]


@router.post("", response_model=SurveyDetailOut, status_code=status.HTTP_201_CREATED)
def create_survey(payload: SurveyCreate, db: Session = Depends(get_db)):
    prefix = (payload.participant_prefix or "OTP").strip().upper()
    institute = payload.institute_name.strip()
    title = (payload.title or "").strip() or f"{institute} Field Survey"

    # Validate age groups
    ag_ids = [item.age_group_id for item in payload.age_groups]
    found_ags = {ag.id: ag for ag in db.query(AgeGroup).filter(AgeGroup.id.in_(ag_ids)).all()}
    for item in payload.age_groups:
        if item.age_group_id not in found_ags:
            raise HTTPException(status_code=400, detail=f"Age group {item.age_group_id} not found.")

    survey = Survey(
        title=title,
        institute_name=institute,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_accuracy=payload.location_accuracy,
        location_label=(payload.location_label or "").strip() or None,
        participant_prefix=prefix,
        status="active",
    )
    db.add(survey)
    db.flush()

    seq = 1
    for item in payload.age_groups:
        cfg = SurveyAgeGroup(
            survey_id=survey.id,
            age_group_id=item.age_group_id,
            target_participants=item.target_participants,
        )
        db.add(cfg)

        for _ in range(item.target_participants):
            code = f"{prefix}-{seq:02d}"
            participant = Participant(
                survey_id=survey.id,
                age_group_id=item.age_group_id,
                participant_code=code,
                sequence_number=seq,
                status="pending",
                latitude=payload.latitude,
                longitude=payload.longitude,
            )
            db.add(participant)
            seq += 1

    db.commit()
    return get_survey_detail(survey.id, db)


@router.get("/{survey_id}", response_model=SurveyDetailOut)
def get_survey_detail(survey_id: int, db: Session = Depends(get_db)):
    survey = (
        db.query(Survey)
        .options(
            joinedload(Survey.participants).joinedload(Participant.age_group),
            joinedload(Survey.participants).joinedload(Participant.responses).joinedload(Response.question),
            joinedload(Survey.age_group_configs).joinedload(SurveyAgeGroup.age_group),
        )
        .filter(Survey.id == survey_id)
        .first()
    )
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found.")

    summary = _build_survey_summary(survey, db)
    participants = sorted(survey.participants, key=lambda p: p.sequence_number)
    return SurveyDetailOut(
        **summary.model_dump(),
        participants=[_to_participant_out(p) for p in participants],
    )


@router.get("/{survey_id}/participants/{participant_id}/questions", response_model=list[QuestionOut])
def get_participant_questions(survey_id: int, participant_id: int, db: Session = Depends(get_db)):
    participant = (
        db.query(Participant)
        .filter(Participant.id == participant_id, Participant.survey_id == survey_id)
        .first()
    )
    if not participant:
        raise HTTPException(status_code=404, detail="Participant not found in this survey.")

    questions = (
        db.query(Question)
        .filter(Question.age_group_id == participant.age_group_id)
        .order_by(Question.id.asc())
        .all()
    )
    return [
        QuestionOut(
            id=q.id,
            age_group_id=q.age_group_id,
            age_group_name=participant.age_group.name if participant.age_group else None,
            text=q.text,
            question_type=q.question_type,
            options=q.options,
            source_pdf=q.source_pdf,
            ai_reasoning=q.ai_reasoning,
            created_at=q.created_at,
        )
        for q in questions
    ]


@router.post("/{survey_id}/participants/{participant_id}/responses", response_model=ParticipantOut)
def submit_participant_responses(
    survey_id: int,
    participant_id: int,
    payload: SubmitParticipantResponsesIn,
    db: Session = Depends(get_db),
):
    participant = (
        db.query(Participant)
        .options(joinedload(Participant.responses))
        .filter(Participant.id == participant_id, Participant.survey_id == survey_id)
        .first()
    )
    if not participant:
        raise HTTPException(status_code=404, detail="Participant not found in this survey.")

    existing_by_q = {r.question_id: r for r in participant.responses}
    for item in payload.responses:
        ans = item.answer.strip()
        if not ans:
            continue
        if item.question_id in existing_by_q:
            existing_by_q[item.question_id].answer = ans
        else:
            db.add(
                Response(
                    participant_id=participant.id,
                    question_id=item.question_id,
                    answer=ans,
                )
            )

    participant.status = "completed"
    participant.completed_at = datetime.now(timezone.utc)
    if payload.latitude is not None:
        participant.latitude = payload.latitude
    if payload.longitude is not None:
        participant.longitude = payload.longitude

    db.flush()

    # Check if entire survey is now complete
    remaining = (
        db.query(Participant)
        .filter(Participant.survey_id == survey_id, Participant.status != "completed")
        .count()
    )
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if survey and remaining == 0:
        survey.status = "completed"
        survey.completed_at = datetime.now(timezone.utc)

    db.commit()

    refreshed = (
        db.query(Participant)
        .options(
            joinedload(Participant.age_group),
            joinedload(Participant.responses).joinedload(Response.question),
        )
        .filter(Participant.id == participant_id)
        .first()
    )
    return _to_participant_out(refreshed)


@router.get("/{survey_id}/export")
def export_survey_csv(survey_id: int, db: Session = Depends(get_db)):
    survey = (
        db.query(Survey)
        .options(
            joinedload(Survey.participants).joinedload(Participant.age_group),
            joinedload(Survey.participants).joinedload(Participant.responses).joinedload(Response.question),
        )
        .filter(Survey.id == survey_id)
        .first()
    )
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found.")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Survey ID",
            "Survey Title",
            "Institute",
            "Latitude",
            "Longitude",
            "Participant Code",
            "Age Group",
            "Participant Status",
            "Question ID",
            "Question",
            "Answer",
            "Completed At",
        ]
    )

    for p in sorted(survey.participants, key=lambda x: x.sequence_number):
        ag_name = p.age_group.name if p.age_group else ""
        if not p.responses:
            writer.writerow(
                [
                    survey.id,
                    survey.title,
                    survey.institute_name,
                    p.latitude or survey.latitude or "",
                    p.longitude or survey.longitude or "",
                    p.participant_code,
                    ag_name,
                    p.status,
                    "",
                    "",
                    "",
                    p.completed_at.isoformat() if p.completed_at else "",
                ]
            )
        else:
            for r in p.responses:
                writer.writerow(
                    [
                        survey.id,
                        survey.title,
                        survey.institute_name,
                        p.latitude or survey.latitude or "",
                        p.longitude or survey.longitude or "",
                        p.participant_code,
                        ag_name,
                        p.status,
                        r.question_id,
                        r.question.text if r.question else "",
                        r.answer,
                        p.completed_at.isoformat() if p.completed_at else "",
                    ]
                )

    output.seek(0)
    filename = f"survey_{survey.id}_{survey.participant_prefix.lower()}_responses.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{survey_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_survey(survey_id: int, db: Session = Depends(get_db)):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found.")
    db.delete(survey)
    db.commit()
