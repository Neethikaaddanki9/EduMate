"""Database engine, session management, and initialization helpers."""

from __future__ import annotations

from contextlib import contextmanager
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

from app.config import settings


class Base(DeclarativeBase):
    """Base declarative class for all EduMate SQLAlchemy ORM models."""


connect_args = {}
engine_kwargs: dict = {"future": True, "echo": False}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
else:
    engine_kwargs["pool_pre_ping"] = True
    engine_kwargs["pool_recycle"] = 300

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    **engine_kwargs,
)

if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def init_db() -> None:
    """Create all database tables and apply non-destructive schema migrations."""
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)

    # Safe, non-destructive column migration for existing SQLite databases
    if settings.DATABASE_URL.startswith("sqlite"):
        with engine.begin() as conn:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(knowledge_base_articles)")).fetchall()}
            for col_name, col_type in [
                ("title_ta", "VARCHAR(220)"),
                ("title_kn", "VARCHAR(220)"),
                ("title_ml", "VARCHAR(220)"),
                ("title_mr", "VARCHAR(220)"),
                ("content_ta", "TEXT"),
                ("content_kn", "TEXT"),
                ("content_ml", "TEXT"),
                ("content_mr", "TEXT"),
            ]:
                if col_name not in cols:
                    conn.execute(text(f"ALTER TABLE knowledge_base_articles ADD COLUMN {col_name} {col_type}"))

            att_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(attachments)")).fetchall()}
            if "file_data" not in att_cols:
                conn.execute(text("ALTER TABLE attachments ADD COLUMN file_data BLOB"))
    elif settings.DATABASE_URL.startswith("postgresql"):
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE attachments ADD COLUMN IF NOT EXISTS file_data BYTEA"))


@contextmanager
def get_db_context():
    """Context manager yielding a transactional database session."""
    db: Session = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
