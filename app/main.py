from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import DATABASE_BACKEND, Base, SessionLocal, engine
from app.models import AgeGroup
from app.routers import age_groups, dashboard, questions, surveys

DEFAULT_AGE_GROUPS = [
    {
        "name": "Children (5-12)",
        "slug": "children",
        "min_age": 5,
        "max_age": 12,
        "description": "Primary school children, simple language and school/play topics.",
    },
    {
        "name": "Youth (13-17)",
        "slug": "youth",
        "min_age": 13,
        "max_age": 17,
        "description": "Teenagers and secondary school students.",
    },
    {
        "name": "Young Adults (18-25)",
        "slug": "young_adults",
        "min_age": 18,
        "max_age": 25,
        "description": "College, university students, and early-career young adults.",
    },
    {
        "name": "Adults (26-59)",
        "slug": "adults",
        "min_age": 26,
        "max_age": 59,
        "description": "Working-age adults, parents, and professionals.",
    },
    {
        "name": "Seniors (60+)",
        "slug": "seniors",
        "min_age": 60,
        "max_age": None,
        "description": "Older adults and retired community members.",
    },
]


def _seed_age_groups() -> None:
    db = SessionLocal()
    try:
        if db.query(AgeGroup).count() == 0:
            for item in DEFAULT_AGE_GROUPS:
                db.add(AgeGroup(**item))
            db.commit()
    finally:
        db.close()


_startup_db_error: str | None = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _startup_db_error
    try:
        Base.metadata.create_all(bind=engine)
        _seed_age_groups()
        _startup_db_error = None
    except Exception as exc:
        _startup_db_error = str(exc)
        print(f"[STARTUP DB ERROR] {exc}", flush=True)
    yield


app = FastAPI(
    title="FieldPulse Survey API",
    description="Simple Field Survey Tool with Gemini PDF Question Analysis & Neon PostgreSQL",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(age_groups.router)
app.include_router(questions.router)
app.include_router(surveys.router)
app.include_router(dashboard.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "database_backend": DATABASE_BACKEND,
        "database_error": _startup_db_error,
        "gemini_configured": bool(settings.gemini_api_key.strip()),
        "gemini_model": settings.gemini_model,
    }
