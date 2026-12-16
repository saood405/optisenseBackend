import io
import json
import time
from typing import Any

from google import genai
from google.genai import types
from pypdf import PdfReader

from app.config import settings
from app.models import AgeGroup


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    chunks: list[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            chunks.append(f"--- Page {idx} ---\n{text.strip()}")
    return "\n\n".join(chunks)


def _match_age_group(
    candidate_slug: str | None,
    candidate_name: str | None,
    age_groups: list[AgeGroup],
) -> AgeGroup:
    if not age_groups:
        raise ValueError("No age groups exist in the database.")

    slug_clean = (candidate_slug or "").strip().lower()
    name_clean = (candidate_name or "").strip().lower()

    for ag in age_groups:
        if ag.slug.lower() == slug_clean or ag.name.lower() == name_clean:
            return ag

    for ag in age_groups:
        if slug_clean and (slug_clean in ag.slug.lower() or slug_clean in ag.name.lower()):
            return ag
        if name_clean and (name_clean in ag.name.lower() or ag.name.lower() in name_clean):
            return ag

    # Default fallback to Adults or first age group
    for ag in age_groups:
        if "adult" in ag.slug.lower():
            return ag
    return age_groups[0]


def analyze_pdf_questions(
    pdf_bytes: bytes,
    filename: str,
    age_groups: list[AgeGroup],
) -> list[dict[str, Any]]:
    if not settings.gemini_api_key.strip():
        raise ValueError(
            "GEMINI_API_KEY is not configured. Add your free Gemini API key to backend/.env."
        )

    groups_desc = "\n".join(
        f'- slug: "{ag.slug}", name: "{ag.name}", age_range: {ag.min_age or "?"}-{ag.max_age or "+"}, description: {ag.description or ""}'
        for ag in age_groups
    )

    prompt = f"""You are an expert survey designer and researcher.
Analyze the attached survey questionnaire PDF ("{filename}") and extract every survey question.

For EACH question:
1. Clean up numbering (e.g. remove "Q1.", "1)") so `text` is just the clear question.
2. Determine `question_type` as one of:
   - "multiple_choice" (if specific options are listed or implied)
   - "yes_no" (if Yes/No question)
   - "likert" (Strongly Disagree -> Strongly Agree, or frequency scale)
   - "rating" (1 to 5 scale)
   - "text" (open-ended short/long answer)
3. Provide `options` as a list of strings when applicable (for "yes_no", use ["Yes", "No"]; for "likert", use ["Strongly Disagree", "Disagree", "Neutral", "Agree", "Strongly Agree"]; for "rating", use ["1", "2", "3", "4", "5"]; for "text", use null).
4. Assign the question to the MOST appropriate age group from this list based on the question's topic, reading level, or explicit age-group section header in the PDF:
{groups_desc}
5. Provide a brief 1-sentence `ai_reasoning` explaining why this age group was selected.

Return ONLY a JSON array of objects with keys:
"text", "question_type", "options", "age_group_slug", "age_group_name", "ai_reasoning".
"""

    extracted_text = ""
    try:
        extracted_text = extract_text_from_pdf(pdf_bytes)
    except Exception:
        extracted_text = ""

    client = genai.Client(api_key=settings.gemini_api_key.strip())

    contents: list[Any]
    if len(extracted_text.strip()) >= 40:
        contents = [f"{prompt}\n\nPDF EXTRACTED TEXT:\n{extracted_text}"]
    else:
        # Scanned or image-based PDF: send PDF bytes directly to Gemini
        contents = [
            types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
            prompt,
        ]

    model_name = settings.gemini_model.strip() or "gemini-3.5-flash-lite"
    response = None
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            break
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            if attempt < 2 and ("503" in msg or "UNAVAILABLE" in msg or "429" in msg):
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
    if response is None and last_exc is not None:
        raise last_exc

    raw_text = (response.text or "").strip()
    if not raw_text:
        raise ValueError("Gemini returned an empty response while analyzing the PDF.")

    parsed = json.loads(raw_text)
    if isinstance(parsed, dict) and "questions" in parsed:
        parsed = parsed["questions"]
    if not isinstance(parsed, list):
        raise ValueError("Unexpected JSON format returned by Gemini.")

    valid_types = {"multiple_choice", "yes_no", "likert", "rating", "text"}
    results: list[dict[str, Any]] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        q_text = str(item.get("text") or "").strip()
        if not q_text:
            continue
        q_type = str(item.get("question_type") or "multiple_choice").strip().lower()
        if q_type not in valid_types:
            q_type = "multiple_choice"

        options = item.get("options")
        if q_type == "yes_no" and not options:
            options = ["Yes", "No"]
        elif q_type == "likert" and not options:
            options = ["Strongly Disagree", "Disagree", "Neutral", "Agree", "Strongly Agree"]
        elif q_type == "rating" and not options:
            options = ["1", "2", "3", "4", "5"]
        elif q_type == "text":
            options = None
        elif isinstance(options, list):
            options = [str(opt).strip() for opt in options if str(opt).strip()]
            if not options:
                options = None

        matched_ag = _match_age_group(
            item.get("age_group_slug"),
            item.get("age_group_name"),
            age_groups,
        )

        results.append(
            {
                "text": q_text,
                "question_type": q_type,
                "options": options,
                "age_group_id": matched_ag.id,
                "age_group_name": matched_ag.name,
                "ai_reasoning": str(item.get("ai_reasoning") or "").strip() or None,
            }
        )

    return results
