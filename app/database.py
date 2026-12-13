from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


def _normalize_database_url(raw_url: str) -> tuple[str, str]:
    url = raw_url.strip()
    if url.lower().startswith("psql "):
        url = url[5:].strip()
    url = url.strip('"').strip("'").strip()
    if not url:
        return "sqlite:///./local_survey.db", "sqlite_fallback"

    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://") and "+psycopg" not in url:
        url = "postgresql+psycopg://" + url[len("postgresql://"):]

    return url, "neon_postgres"


DATABASE_URL, DATABASE_BACKEND = _normalize_database_url(settings.database_url)

if DATABASE_BACKEND == "sqlite_fallback":
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
    )
else:
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        pool_recycle=300,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
