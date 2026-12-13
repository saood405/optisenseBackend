import re
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AgeGroup, Question
from app.schemas import AgeGroupCreate, AgeGroupOut

router = APIRouter(prefix="/api/age-groups", tags=["age-groups"])


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")
    return slug or "group"


@router.get("", response_model=list[AgeGroupOut])
def list_age_groups(db: Session = Depends(get_db)):
    rows = (
        db.query(AgeGroup, func.count(Question.id).label("q_count"))
        .outerjoin(Question, Question.age_group_id == AgeGroup.id)
        .group_by(AgeGroup.id)
        .order_by(AgeGroup.min_age.asc().nulls_last(), AgeGroup.id.asc())
        .all()
    )
    return [
        AgeGroupOut(
            id=ag.id,
            name=ag.name,
            slug=ag.slug,
            min_age=ag.min_age,
            max_age=ag.max_age,
            description=ag.description,
            question_count=q_count,
            created_at=ag.created_at,
        )
        for ag, q_count in rows
    ]


@router.post("", response_model=AgeGroupOut, status_code=status.HTTP_201_CREATED)
def create_age_group(payload: AgeGroupCreate, db: Session = Depends(get_db)):
    slug = _slugify(payload.slug or payload.name)
    existing = db.query(AgeGroup).filter((AgeGroup.name == payload.name) | (AgeGroup.slug == slug)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Age group with this name or slug already exists.")

    ag = AgeGroup(
        name=payload.name.strip(),
        slug=slug,
        min_age=payload.min_age,
        max_age=payload.max_age,
        description=payload.description,
    )
    db.add(ag)
    db.commit()
    db.refresh(ag)
    return AgeGroupOut(
        id=ag.id,
        name=ag.name,
        slug=ag.slug,
        min_age=ag.min_age,
        max_age=ag.max_age,
        description=ag.description,
        question_count=0,
        created_at=ag.created_at,
    )


@router.delete("/{age_group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_age_group(age_group_id: int, db: Session = Depends(get_db)):
    ag = db.query(AgeGroup).filter(AgeGroup.id == age_group_id).first()
    if not ag:
        raise HTTPException(status_code=404, detail="Age group not found.")
    db.delete(ag)
    db.commit()
