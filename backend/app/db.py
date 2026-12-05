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
