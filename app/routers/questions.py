from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AgeGroup, Question
from app.schemas import (
    AnalyzedQuestionItem,
    PdfAnalysisResponse,
    QuestionBulkCreate,
    QuestionCreate,
    QuestionOut,
)
from app.services.gemini_pdf import analyze_pdf_questions

router = APIRouter(prefix="/api/questions", tags=["questions"])


def _to_question_out(q: Question) -> QuestionOut:
    return QuestionOut(
        id=q.id,
        age_group_id=q.age_group_id,
        age_group_name=q.age_group.name if q.age_group else None,
        text=q.text,
        question_type=q.question_type,
        options=q.options,
        source_pdf=q.source_pdf,
        ai_reasoning=q.ai_reasoning,
        created_at=q.created_at,
    )


@router.get("", response_model=list[QuestionOut])
def list_questions(
    age_group_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(Question).join(AgeGroup, Question.age_group_id == AgeGroup.id)
    if age_group_id is not None:
        query = query.filter(Question.age_group_id == age_group_id)
    items = query.order_by(Question.created_at.desc(), Question.id.desc()).all()
    return [_to_question_out(item) for item in items]


@router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(payload: QuestionCreate, db: Session = Depends(get_db)):
    ag = db.query(AgeGroup).filter(AgeGroup.id == payload.age_group_id).first()
    if not ag:
        raise HTTPException(status_code=404, detail="Age group not found.")

    q = Question(
        age_group_id=payload.age_group_id,
        text=payload.text.strip(),
        question_type=payload.question_type,
        options=payload.options,
        source_pdf=payload.source_pdf,
        ai_reasoning=payload.ai_reasoning,
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return _to_question_out(q)


@router.post("/bulk", response_model=list[QuestionOut], status_code=status.HTTP_201_CREATED)
def bulk_create_questions(payload: QuestionBulkCreate, db: Session = Depends(get_db)):
    created: list[Question] = []
    valid_ag_ids = {ag.id for ag in db.query(AgeGroup.id).all()}
    for item in payload.questions:
        if item.age_group_id not in valid_ag_ids:
            raise HTTPException(status_code=400, detail=f"Invalid age_group_id: {item.age_group_id}")
        q = Question(
            age_group_id=item.age_group_id,
            text=item.text.strip(),
            question_type=item.question_type,
            options=item.options,
            source_pdf=item.source_pdf,
            ai_reasoning=item.ai_reasoning,
        )
        db.add(q)
        created.append(q)
    db.commit()
    for q in created:
        db.refresh(q)
    return [_to_question_out(q) for q in created]


@router.post("/analyze-pdf", response_model=PdfAnalysisResponse)
async def analyze_pdf(
    file: UploadFile = File(...),
    auto_save: bool = Form(default=True),
    db: Session = Depends(get_db),
):
    filename = file.filename or "questions.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a valid .pdf file.")

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")

    age_groups = db.query(AgeGroup).order_by(AgeGroup.id.asc()).all()
    if not age_groups:
        raise HTTPException(status_code=400, detail="No age groups configured in database.")

    try:
        analyzed = analyze_pdf_questions(pdf_bytes=pdf_bytes, filename=filename, age_groups=age_groups)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gemini PDF analysis failed: {exc}") from exc

    saved_count = 0
    if auto_save and analyzed:
        for item in analyzed:
            q = Question(
                age_group_id=item["age_group_id"],
                text=item["text"],
                question_type=item["question_type"],
                options=item["options"],
                source_pdf=filename,
                ai_reasoning=item["ai_reasoning"],
            )
            db.add(q)
            saved_count += 1
        db.commit()

    return PdfAnalysisResponse(
        filename=filename,
        extracted_count=len(analyzed),
        saved_count=saved_count,
        auto_saved=auto_save,
        questions=[AnalyzedQuestionItem(**item) for item in analyzed],
    )


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(question_id: int, db: Session = Depends(get_db)):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")
    db.delete(q)
    db.commit()
