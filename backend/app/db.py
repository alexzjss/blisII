import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.schema import CreateIndex, CreateTable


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
    postgres = target_engine.dialect.name == "postgresql"
    timestamp = "TIMESTAMP WITH TIME ZONE" if postgres else "DATETIME"
    with target_engine.begin() as connection:
        inspector = inspect(connection)
        for table in ("companies", "users"):
            if "active" not in {column["name"] for column in inspector.get_columns(table)}:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN active BOOLEAN NOT NULL DEFAULT TRUE"))
        if "token_version" not in {column["name"] for column in inspector.get_columns("users")}:
            connection.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"))

        suppliers = {column["name"] for column in inspector.get_columns("suppliers")}
        if "cnpj" not in suppliers:
            connection.execute(text("ALTER TABLE suppliers ADD COLUMN cnpj VARCHAR(32)"))

        documents = {column["name"] for column in inspector.get_columns("documents")}
        for name, definition in {
            "ocr": f"BOOLEAN NOT NULL DEFAULT {'FALSE' if postgres else '0'}",
            "alerta_seguranca": "TEXT",
            "archived_at": timestamp,
            "populate_contract": "BOOLEAN",
            "effective_date_override": f"BOOLEAN NOT NULL DEFAULT {'FALSE' if postgres else '0'}",
        }.items():
            if name not in documents:
                connection.execute(text(f"ALTER TABLE documents ADD COLUMN {name} {definition}"))

        contracts = {column["name"] for column in inspector.get_columns("contracts")}
        if "archived_at" not in contracts:
            if postgres:
                connection.execute(text("ALTER TABLE contracts DROP CONSTRAINT contracts_code_key"))
                connection.execute(text(
                    "ALTER TABLE contracts ALTER COLUMN supplier_id DROP NOT NULL, "
                    "ALTER COLUMN title DROP NOT NULL, ADD UNIQUE (company_id, code), "
                    "ADD COLUMN archived_at TIMESTAMP WITH TIME ZONE, ADD COLUMN metadata_pending JSON, "
                    "ADD COLUMN date_overrides JSON, ADD COLUMN previous_codes JSON"
                ))
            else:
                table = models.Contract.__table__
                columns = ", ".join(column.name for column in table.columns if column.name in contracts)
                connection.exec_driver_sql("PRAGMA legacy_alter_table = ON")
                try:
                    connection.exec_driver_sql("ALTER TABLE contracts RENAME TO contracts_old")
                    connection.execute(CreateTable(table))
                    connection.exec_driver_sql(f"INSERT INTO contracts ({columns}) SELECT {columns} FROM contracts_old")
                    connection.exec_driver_sql("DROP TABLE contracts_old")
                    for index in table.indexes:
                        connection.execute(CreateIndex(index))
                finally:
                    connection.exec_driver_sql("PRAGMA legacy_alter_table = OFF")

        q_columns = {column["name"] for column in inspector.get_columns("questions")}
        if "evidence_json" not in q_columns:
            connection.execute(text(
                "ALTER TABLE questions ADD COLUMN evidence_json JSON DEFAULT '[]'"
            ))
        if "agent_trace_id" not in q_columns:
            connection.execute(text(
                "ALTER TABLE questions ADD COLUMN agent_trace_id INTEGER"
            ))
        if "created_at" not in q_columns:
            ts_type = "TIMESTAMPTZ DEFAULT NOW()" if postgres else "DATETIME DEFAULT CURRENT_TIMESTAMP"
            connection.execute(text(
                f"ALTER TABLE questions ADD COLUMN created_at {ts_type}"
            ))
        trace_columns = {column["name"] for column in inspector.get_columns("agent_traces")}
        if "verification_json" not in trace_columns:
            connection.execute(text(
                "ALTER TABLE agent_traces ADD COLUMN verification_json JSON"
            ))
        if "scope_company_ids_json" not in trace_columns:
            connection.execute(text(
                "ALTER TABLE agent_traces ADD COLUMN scope_company_ids_json JSON"
            ))
