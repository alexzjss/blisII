import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None):
    url = url or os.getenv("DATABASE_URL", "sqlite:///./klauz.db")
    options = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, future=True, pool_pre_ping=True, connect_args=options)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables(target_engine=None):
    from . import models  # noqa: F401

    target_engine = target_engine or engine
    Base.metadata.create_all(target_engine)
    columns = {column["name"] for column in inspect(target_engine).get_columns("documents")}
    if "ocr" not in columns:
        default = "FALSE" if target_engine.dialect.name == "postgresql" else "0"
        with target_engine.begin() as connection:
            connection.execute(text(
                f"ALTER TABLE documents ADD COLUMN ocr BOOLEAN NOT NULL DEFAULT {default}"
            ))
    q_columns = {column["name"] for column in inspect(target_engine).get_columns("questions")}
    with target_engine.begin() as connection:
        if "evidence_json" not in q_columns:
            connection.execute(text(
                "ALTER TABLE questions ADD COLUMN evidence_json JSON DEFAULT '[]'"
            ))
        if "agent_trace_id" not in q_columns:
            connection.execute(text(
                "ALTER TABLE questions ADD COLUMN agent_trace_id INTEGER"
            ))
        if "created_at" not in q_columns:
            ts_type = "TIMESTAMPTZ DEFAULT NOW()" if target_engine.dialect.name == "postgresql" else "DATETIME DEFAULT CURRENT_TIMESTAMP"
            connection.execute(text(
                f"ALTER TABLE questions ADD COLUMN created_at {ts_type}"
            ))
