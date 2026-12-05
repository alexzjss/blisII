from sqlalchemy import create_engine, inspect

from backend.app.db import create_tables


def test_create_tables_migrates_ocr_flag_for_existing_database():
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE documents (id INTEGER PRIMARY KEY)")

        create_tables(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("documents")}
        assert "ocr" in columns
    finally:
        engine.dispose()
