import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.app import routes_avaliacao, seed, worker
from backend.app.db import create_tables, get_db
from backend.app.main import create_app
from backend.app.models import AuditEvent, Company, Contract, User
from backend.app.seed import _load_dataset, reset_demo
from backend.app.security import decode_mcp_token


@pytest.fixture
def seeded_api(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'demo.db'}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(seed, "create_tables", lambda: create_tables(engine))
    monkeypatch.setattr(worker, "SessionLocal", factory)
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("S3_BUCKET", "")
    monkeypatch.setenv("KLAUZ_HOJE", "2026-12-05")
    with factory() as db:
        reset_demo(db)

    def get_test_db():
        with factory() as db:
            yield db

    app = create_app(start_worker=False, initialize_db=False)
    app.dependency_overrides[get_db] = get_test_db
    try:
        yield app, factory
    finally:
        engine.dispose()


def login(client, email, password=None):
    if password is None:
        password = next(entry["password"] for entry in _load_dataset()["users"] if entry["email"] == email)
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_admin_routes_forbid_nonadmins(seeded_api):
    app, _ = seeded_api
    routes = [
        ("GET", "empresas", None),
        ("POST", "empresas", {"nome": "Empresa Demo", "cnpj": "33"}),
        ("PATCH", "empresas/1", {"ativa": False}),
        ("GET", "usuarios", None),
        ("POST", "usuarios", {"nome": "Usuário Demo", "email": "teste@example.test", "perfil": "advogado"}),
        ("PATCH", "usuarios/1", {"ativo": False}),
        ("POST", "usuarios/1/redefinir-senha", None),
        ("GET", "atribuicoes", None),
        ("PUT", "atribuicoes/1", {"empresa_ids": []}),
    ]
    for email in ("helena@klauz.demo", "juridico@horizonte.demo"):
        with TestClient(app) as client:
            assert login(client, email).status_code == 200
            for method, path, payload in routes:
                assert client.request(method, f"/api/admin/{path}", json=payload).status_code == 403


def test_user_lifecycle_and_no_password_in_responses_or_audit(seeded_api):
    app, factory = seeded_api
    with TestClient(app) as admin, TestClient(app) as auth:
        admin_id = login(admin, "admin@klauz.demo").json()["id"]
        assert admin.patch(f"/api/admin/usuarios/{admin_id}", json={"ativo": False}).status_code == 400
        assert admin.patch(f"/api/admin/usuarios/{admin_id}", json={"perfil": "advogado"}).status_code == 400
        payload = {"nome": "Pessoa Demo", "email": "nova@example.test", "perfil": "advogado"}
        custom = "senha-ficticia-valida"
        bad = admin.post("/api/admin/usuarios", json={"senha": custom, **payload, "perfil": "invalido"})
        assert bad.status_code == 422 and custom not in bad.text
        short = admin.post("/api/admin/usuarios", json={**payload, "senha": "curta"})
        assert short.status_code == 422 and "curta" not in short.text
        assert admin.post("/api/admin/usuarios", json={**payload, "perfil": "cliente"}).status_code == 400
        assert admin.post("/api/admin/usuarios", json={**payload, "empresa_id": 1}).status_code == 400
        assert admin.post("/api/admin/usuarios", json={**payload, "empresa_id": None}).status_code == 400

        created = admin.post("/api/admin/usuarios", json=payload)
        assert created.status_code == 201
        assert "password_hash" not in created.json()
        password = created.json()["senha_temporaria"]
        user_id = created.json()["id"]
        duplicate = admin.post("/api/admin/usuarios", json={**payload, "email": payload["email"].upper()})
        assert duplicate.status_code == 409
        assert login(auth, payload["email"], password).status_code == 200
        mcp_token = auth.post("/api/mcp/token").json()["token"]
        with factory() as db:
            assert decode_mcp_token(mcp_token, db).id == user_id
        path = f"/api/admin/usuarios/{user_id}"
        updated = admin.post(f"{path}/redefinir-senha")
        assert updated.status_code == 200 and updated.json().keys() == {"senha_temporaria"}
        temporary = updated.json()["senha_temporaria"]
        assert len(temporary) >= 8 and temporary != password
        assert auth.get("/api/me").status_code == 401
        with factory() as db:
            assert decode_mcp_token(mcp_token, db) is None
        assert login(auth, payload["email"], password).status_code == 401
        assert login(auth, payload["email"], temporary).status_code == 200
        mcp_token = auth.post("/api/mcp/token").json()["token"]
        assert admin.patch(path, json={"perfil": "admin"}).status_code == 200
        assert auth.get("/api/me").status_code == 401
        with factory() as db:
            assert decode_mcp_token(mcp_token, db) is None
        assert login(auth, payload["email"], temporary).status_code == 200
        assert admin.patch(path, json={"ativo": False}).json()["ativo"] is False
        assert login(auth, payload["email"], temporary).status_code == 401
        assert auth.get("/api/me").status_code == 401

        explicitly_supplied = admin.post("/api/admin/usuarios", json={**payload, "email": "outra@example.test", "senha": custom})
        assert explicitly_supplied.status_code == 201
        for response in (explicitly_supplied, admin.get("/api/admin/usuarios"), admin.get("/api/auditoria")):
            assert not any(secret in response.text for secret in (custom, password, temporary, "senha_temporaria", "password_hash"))
    with factory() as db:
        events = db.query(AuditEvent).filter(AuditEvent.action.in_(("usuario_criado", "usuario_alterado", "senha_redefinida"))).all()
        assert {row.action for row in events} == {"usuario_criado", "usuario_alterado", "senha_redefinida"}
        assert all("senha" not in str(row.data_json) and "password" not in str(row.data_json) for row in events)


def test_company_assignment_and_seed_reset(seeded_api):
    app, factory = seeded_api
    with TestClient(app) as admin, TestClient(app) as lawyer, TestClient(app) as client:
        assert login(admin, "admin@klauz.demo").status_code == 200
        lawyer_id = login(lawyer, "helena@klauz.demo").json()["id"]
        client_auth = login(client, "compras@aurora.demo")
        aurora = client_auth.json()["company_id"]
        horizonte = next(row["id"] for row in admin.get("/api/admin/empresas").json() if row["id"] != aurora)
        company = admin.post("/api/admin/empresas", json={"nome": "Empresa Demo", "cnpj": "33"})
        assert company.status_code == 201
        assert admin.post("/api/admin/empresas", json={"nome": "Outra Demo", "cnpj": "33"}).status_code == 409
        assert admin.patch(f"/api/admin/empresas/{aurora}", json={"cnpj": "33"}).status_code == 409

        before = {row["id"] for row in lawyer.get("/api/companies").json()}
        assert before == {aurora, horizonte}
        assignment = admin.put(f"/api/admin/atribuicoes/{lawyer_id}", json={"empresa_ids": [horizonte, horizonte]})
        assert assignment.status_code == 200 and assignment.json()["empresa_ids"] == [horizonte]
        assert {row["id"] for row in lawyer.get("/api/companies").json()} == {horizonte}
        assert admin.put(f"/api/admin/atribuicoes/{client_auth.json()['id']}", json={"empresa_ids": []}).status_code == 400
        assert admin.patch(f"/api/admin/usuarios/{lawyer_id}", json={"ativo": False}).status_code == 200
        row = admin.patch(f"/api/admin/empresas/{aurora}",
                          json={"ativa": False, "nome": "Outro nome", "cnpj": "44"}).json()
        assert row["ativa"] is False and row["contratos"] > 0
        assert login(client, "compras@aurora.demo").status_code == 401
        assert client.get("/api/me").status_code == 401
        with factory() as db:
            assert db.query(Contract).filter_by(company_id=aurora).count() == row["contratos"]
            assert {ev.action for ev in db.query(AuditEvent)} >= {"empresa_criada", "empresa_alterada", "atribuicao_alterada"}

        claimant = admin.post("/api/admin/empresas", json={"nome": "Outra Empresa Demo", "cnpj": "00.000.001/0001-91"})
        assert claimant.status_code == 201
        assert admin.post("/api/admin/reset-demo").status_code == 409
        current = {item["id"]: item for item in admin.get("/api/admin/empresas").json()}
        assert current[claimant.json()["id"]] == claimant.json()
        assert current[aurora]["cnpj"] == "44"
        assert admin.patch(f"/api/admin/empresas/{claimant.json()['id']}", json={"cnpj": "55"}).status_code == 200
        assert admin.post("/api/admin/reset-demo").status_code == 200
        assert login(client, "compras@aurora.demo").status_code == 200
        assert login(lawyer, "helena@klauz.demo").status_code == 200
        assert {item["id"] for item in lawyer.get("/api/companies").json()} == before
        with factory() as db:
            assert db.get(Company, aurora).name == "Aurora Varejo S.A."
            assert db.get(Company, aurora).cnpj == "00.000.001/0001-91"
            assert db.get(User, lawyer_id).active is True


def test_active_migration_marks_existing_records_active():
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            for table in ("companies", "users"):
                connection.exec_driver_sql(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
                connection.exec_driver_sql(f"INSERT INTO {table} (id) VALUES (1)")
        create_tables(engine)
        with engine.connect() as connection:
            for table in ("companies", "users"):
                assert connection.exec_driver_sql(f"SELECT active FROM {table}").scalar_one() == 1
            assert connection.exec_driver_sql("SELECT token_version FROM users").scalar_one() == 0
    finally:
        engine.dispose()


def test_evaluation_scope_does_not_change_when_seed_cnpj_changes(seeded_api, monkeypatch):
    app, _ = seeded_api
    monkeypatch.setattr(routes_avaliacao.evaluation, "latest", lambda: {"status": "concluida"})
    with TestClient(app) as admin, TestClient(app) as lawyer:
        assert login(admin, "admin@klauz.demo").status_code == 200
        lawyer_id = login(lawyer, "helena@klauz.demo").json()["id"]
        companies = admin.get("/api/admin/empresas").json()
        aurora = next(row["id"] for row in companies if "Aurora" in row["nome"])
        horizonte = next(row["id"] for row in companies if "Horizonte" in row["nome"])
        assert lawyer.get("/api/avaliacao/ultima").status_code == 200
        assert admin.patch(f"/api/admin/empresas/{aurora}", json={"cnpj": "44"}).status_code == 200
        assert lawyer.get("/api/avaliacao/ultima").status_code == 200
        assert admin.put(f"/api/admin/atribuicoes/{lawyer_id}", json={"empresa_ids": [horizonte]}).status_code == 200
        assert lawyer.get("/api/avaliacao/ultima").status_code == 403
        assert lawyer.post("/api/avaliacao/executar").status_code == 403
