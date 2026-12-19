
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.core.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()

if not settings.database_url:
    raise RuntimeError("DATABASE_URL is not configured in .env")

# Administrative connection: migrations and controlled administration.
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    pool_timeout=30,
)

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    expire_on_commit=False,
)

# Restricted connection: normal application requests.
runtime_engine = None
RuntimeSessionLocal = None

if settings.database_runtime_url:
    runtime_engine = create_engine(
        settings.database_runtime_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=30,
    )

    RuntimeSessionLocal = sessionmaker(
        bind=runtime_engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    if RuntimeSessionLocal is None:
        raise RuntimeError(
            "DATABASE_RUNTIME_URL is not configured. "
            "Application queries must use the restricted runtime role."
        )

    db = RuntimeSessionLocal()

    try:
        yield db
    finally:
        db.close()
