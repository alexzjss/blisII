from sqlalchemy import create_engine, inspect

from backend.app.db import create_tables


def test_create_tables_migrates_document_security_columns():
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE documents (id INTEGER PRIMARY KEY)")

        create_tables(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("documents")}
        assert "ocr" in columns
        assert "alerta_seguranca" in columns
        assert "effective_date_override" in columns
    finally:
        engine.dispose()


def test_create_tables_migrates_verification_for_existing_traces():
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE agent_traces (id INTEGER PRIMARY KEY)")

        create_tables(engine)

        trace_columns = {column["name"] for column in inspect(engine).get_columns("agent_traces")}
        assert "verification_json" in trace_columns
    finally:
        engine.dispose()


def test_create_tables_creates_negotiation_records():
    engine = create_engine("sqlite://")
    try:
        create_tables(engine)
        assert "negotiation_records" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_create_tables_migrates_cnpj_for_existing_suppliers():
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE suppliers (id INTEGER PRIMARY KEY, name VARCHAR(180))")
            connection.exec_driver_sql("INSERT INTO suppliers (name) VALUES ('Fornecedor sintético')")

        create_tables(engine)

        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT name, cnpj FROM suppliers").one() == (
                "Fornecedor sintético", None,
            )
    finally:
        engine.dispose()
