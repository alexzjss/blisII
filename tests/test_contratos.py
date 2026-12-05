from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from backend.app import seed, worker
from backend.app.agent import execute_tool
from backend.app.db import create_tables, get_db, make_engine
from backend.app.main import create_app
from backend.app.models import AnalysisRun, AuditEvent, Company, Contract, Document, LawyerAssignment, NegotiationRecord, Supplier, User
from backend.app.security import create_token


PDF_DIR = Path(__file__).resolve().parents[1] / "data" / "seed" / "pdfs"


@pytest.fixture
def demo(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'database.db'}")
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    create_tables(engine)
    monkeypatch.setattr(worker, "SessionLocal", factory)
    monkeypatch.setattr(seed, "create_tables", lambda: create_tables(engine))
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.delenv("S3_BUCKET", raising=False)

    with factory() as db:
        aurora = Company(name="Áurora", cnpj="001")
        horizonte = Company(name="Horizonte", cnpj="002")
        lawyer = User(email="lawyer@test.demo", role="advogado", name="Advogada", password_hash="-")
        admin = User(email="admin@test.demo", role="admin", name="Admin", password_hash="-")
        db.add_all([aurora, horizonte, lawyer, admin])
        db.flush()
        client_user = User(email="client@test.demo", role="cliente", name="Cliente", password_hash="-",
                           company_id=aurora.id)
        db.add_all([client_user, LawyerAssignment(lawyer_id=lawyer.id, company_id=aurora.id)])
        db.commit()

    def get_test_db():
        with factory() as db:
            yield db

    app = create_app(start_worker=False, initialize_db=False)
    app.dependency_overrides[get_db] = get_test_db
    with TestClient(app) as api:
        yield api, factory, aurora, horizonte, lawyer, admin, client_user
    engine.dispose()


def auth(user):
    return {"Authorization": f"Bearer {create_token(user)}"}


def create_with_pdf(api, user, company_id, name="beta-contrato.pdf", **fields):
    return api.post("/api/contracts", headers=auth(user), data={"company_id": company_id, **fields},
                    files={"file": (name, (PDF_DIR / name).read_bytes(), "application/pdf")})


def test_create_edit_and_archive_respect_roles_and_company(demo):
    api, factory, aurora, horizonte, lawyer, admin, client_user = demo
    assert api.post("/api/contracts", headers=auth(client_user), data={"company_id": aurora.id}).status_code == 403
    assert api.post("/api/contracts", headers=auth(lawyer), data={"company_id": horizonte.id}).status_code == 404
    first = api.post("/api/contracts", headers=auth(lawyer),
                     data={"company_id": aurora.id, "supplier": "Beta Tecnologia S.A."})
    assert first.status_code == 201
    contract = first.json()
    assert contract["code"] == "CT-AUR-001"
    assert contract["documents"] == []
    assert contract["stage"] == "cadastro"
    second = api.post("/api/contracts", headers=auth(lawyer), data={"company_id": aurora.id}).json()
    assert second["code"] == "CT-AUR-002"
    duplicate = api.post("/api/contracts", headers=auth(lawyer),
                         data={"company_id": aurora.id, "code": contract["code"]})
    assert duplicate.status_code == 409
    other = create_with_pdf(api, admin, horizonte.id, code=contract["code"], supplier=contract["supplier"])
    assert other.status_code == 201
    assert other.json()["stage"] == "vigente"
    other_id = other.json()["id"]
    other_doc_id = other.json()["documents"][0]["id"]
    path = f"/api/contracts/{contract['id']}"
    assert api.patch(path, headers=auth(client_user), json={"title": "Cliente"}).status_code == 403
    assert api.delete(path, headers=auth(client_user)).status_code == 403
    assert api.delete(f"/api/documents/{other_doc_id}", headers=auth(client_user)).status_code == 403
    assert api.patch(f"/api/contracts/{other_id}", headers=auth(lawyer), json={"code": "X"}).status_code == 404
    assert api.delete(f"/api/contracts/{other_id}", headers=auth(lawyer)).status_code == 404
    assert api.delete(f"/api/documents/{other_doc_id}", headers=auth(lawyer)).status_code == 404
    assert api.patch(path, headers=auth(lawyer), json={"code": second["code"]}).status_code == 409
    edited = api.patch(path, headers=auth(lawyer), json={"title": "Revisado", "code": "NOVO"})
    assert edited.status_code == 200
    assert edited.json()["title"] == "Revisado"
    assert api.delete(path, headers=auth(lawyer)).status_code == 204
    assert api.get(path, headers=auth(lawyer)).status_code == 404
    assert api.patch(path, headers=auth(lawyer), json={"title": "Inativo"}).status_code == 404
    assert api.delete(path, headers=auth(lawyer)).status_code == 404
    assert api.get(f"/api/companies/{aurora.id}/contracts", headers=auth(client_user)).json()[0]["id"] == second["id"]
    with factory() as db:
        assert db.get(Contract, contract["id"]).archived_at
        assert db.query(Supplier).filter_by(name=contract["supplier"]).count() == 1
        assert [row["code"] for row in execute_tool(db, lawyer, "listar_carteira", {})] == [second["code"]]
        events = db.query(AuditEvent).filter_by(entity="contract", entity_id=contract["id"]).order_by(AuditEvent.id).all()
        assert [event.action for event in events] == ["contrato_criado", "contrato_editado", "contrato_removido"]
        assert events[1].data_json["before"]["code"] == contract["code"]
        assert events[1].data_json["after"]["code"] == "NOVO"


def test_pdf_autofills_metadata_and_removal_reanalyzes(demo):
    api, factory, aurora, _, lawyer, _, _ = demo
    response = create_with_pdf(api, lawyer, aurora.id, title="Título escolhido", start_date="2025-01-01")
    assert response.status_code == 201
    contract = response.json()
    path = f"/api/contracts/{contract['id']}"
    doc = contract["documents"][0]
    assert (doc["kind"], doc["formal_status"], doc["visibility"], doc["processing_status"]) == (
        "contrato", "formalizado", "compartilhado", "pendente",
    )
    worker.process_document(doc["id"])
    detail = api.get(path, headers=auth(lawyer)).json()
    assert detail["documents"][0]["processing_status"] == "concluido"
    assert detail["title"] == "Título escolhido"
    assert detail["supplier"] == "Beta Tecnologia S.A."
    assert detail["start_date"] == "2025-01-01"
    assert detail["end_date"]

    assert api.delete(f"/api/documents/{doc['id']}", headers=auth(lawyer)).status_code == 204
    assert api.get(f"/api/documents/{doc['id']}/file", headers=auth(lawyer)).status_code == 404
    assert api.get(f"/api/documents/{doc['id']}/source", headers=auth(lawyer)).status_code == 404
    detail = api.get(path, headers=auth(lawyer)).json()
    assert detail["documents"] == []
    assert not any(finding["evidence"] for finding in detail["findings"])
    with factory() as db:
        assert db.get(Document, doc["id"]).archived_at
        assert db.query(AnalysisRun).filter_by(contract_id=contract["id"]).count() == 2
        assert db.query(AuditEvent).filter_by(entity="document", entity_id=doc["id"], action="documento_removido").count() == 1


def test_date_edit_recomputes_seed_deadlines_and_reset_restores_archived_rows(demo, monkeypatch):
    api, factory, _, _, _, admin, _ = demo
    reset = api.post("/api/admin/reset-demo", headers=auth(admin))
    assert reset.status_code == 200, reset.text
    with factory() as db:
        lawyer = db.query(User).filter_by(email="helena@klauz.demo").one()
        aurora = db.query(Company).filter(Company.name.like("Aurora%")).one()
        original = db.query(Contract).filter_by(company_id=aurora.id, code="CT-AUR-001").one()
    path = f"/api/contracts/{original.id}"
    monkeypatch.setenv("KLAUZ_HOJE", "2027-01-01")
    prazo = "/api/prazos?horizonte=365"
    assert original.id in {item["contract_id"] for item in api.get(prazo, headers=auth(lawyer)).json()["itens"]}
    before = api.get(path, headers=auth(lawyer)).json()
    edited = api.patch(path, headers=auth(lawyer),
                       json={"code": "ALFA-RENOMEADO", "end_date": "2028-04-01"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["deadline"] == "2028-03-02"
    assert edited.json()["rules"]["aviso_nao_renovacao"]["status"] == "aguardando_revisao"
    assert edited.json()["deadline"] != before["deadline"]
    original_document = before["documents"][0]["id"]
    assert api.delete(f"/api/documents/{original_document}", headers=auth(lawyer)).status_code == 204
    comparison = api.get(f"{path}/comparacao", headers=auth(lawyer)).json()
    assert original_document not in {item["document_id"] for item in comparison["documentos"]}
    assert api.delete(path, headers=auth(lawyer)).status_code == 204
    assert original.id not in {item["contract_id"] for item in api.get(prazo, headers=auth(lawyer)).json()["itens"]}
    replacement = api.post("/api/contracts", headers=auth(lawyer),
                           data={"company_id": aurora.id, "code": original.code})
    assert replacement.status_code == 201
    assert api.post("/api/admin/reset-demo", headers=auth(admin)).status_code == 200
    restored = api.get(path, headers=auth(lawyer)).json()
    assert restored["code"] == original.code
    assert restored["deadline"] == before["deadline"]
    assert original_document in {doc["id"] for doc in restored["documents"]}
    with factory() as db:
        assert db.get(Contract, replacement.json()["id"]) is None


def test_seed_dashboard_value_stages_negotiations_and_timeline(demo):
    api, factory, _, _, _, admin, _ = demo
    assert api.post("/api/admin/reset-demo", headers=auth(admin)).status_code == 200
    with factory() as db:
        lawyer = db.query(User).filter_by(email="helena@klauz.demo").one()
        aurora_client = db.query(User).filter_by(email="compras@aurora.demo").one()
        horizon_client = db.query(User).filter_by(email="juridico@horizonte.demo").one()
        alfa = db.query(Contract).filter_by(code="CT-AUR-001", archived_at=None).one()
        zeta = db.query(Contract).filter_by(code="CT-AUR-006", archived_at=None).one()
        teta = db.query(Contract).filter_by(code="CT-AUR-008", archived_at=None).one()
        alfa_doc = db.query(Document).filter_by(contract_id=alfa.id, archived_at=None).first()
        horizon_doc = db.query(Document).join(Contract).filter(
            Contract.code == "CT-HOR-001", Document.archived_at.is_(None)
        ).first()
        analysis_run_id = db.query(AnalysisRun.id).filter_by(
            contract_id=alfa.id, status="concluido"
        ).first()[0]
        assert db.query(NegotiationRecord).filter_by(contract_id=alfa.id).count() == 3
        alfa_id, alfa_doc_id = alfa.id, alfa_doc.id
        zeta_id, teta_id, horizon_doc_id = zeta.id, teta.id, horizon_doc.id
    panel = api.get("/api/painel", headers=auth(lawyer))
    assert panel.status_code == 200
    assert {row["nome"] for row in panel.json()["empresas"]} == {"Aurora Varejo S.A.", "Construtora Horizonte Ltda."}
    assert api.get("/api/painel", headers=auth(aurora_client)).status_code == 403
    metrics = api.get("/api/valor", headers=auth(lawyer)).json()
    assert metrics["contratos_monitorados"] == 11
    assert metrics["documentos_analisados"] == 14
    assert metrics["citacoes_verificadas"] > 0
    assert metrics["tempo_medio_analise_s"] is None
    assert metrics["estimativa"]["horas_klauz"] is None
    assert metrics["estimativa"]["horas_economizadas"] == metrics["estimativa"]["horas_manuais"]
    assert metrics["estimativa"]["premissa"].endswith(" Tempo do Klauz ainda não medido nesta carteira.")
    with factory() as db:
        run = db.get(AnalysisRun, analysis_run_id)
        run.started_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
        run.finished_at = run.started_at + timedelta(seconds=60)
        db.commit()
    measured_metrics = api.get("/api/valor", headers=auth(lawyer)).json()
    assert measured_metrics["tempo_medio_analise_s"] == 60.0
    assert measured_metrics["estimativa"]["horas_klauz"] > 0
    client_metrics = api.get("/api/valor", headers=auth(aurora_client)).json()
    assert client_metrics["contratos_monitorados"] < metrics["contratos_monitorados"]
    timeline = api.get(f"/api/contracts/{alfa_id}/linha-do-tempo", headers=auth(lawyer)).json()
    dates = [event["data"] for event in timeline["eventos"]]
    assert dates == sorted(dates)
    labels = {
        event["kind"]: event["titulo"]
        for event in timeline["eventos"] if event["tipo"] == "negociacao"
    }
    assert labels == {
        "proposta": "Proposta", "reuniao": "Reunião", "aprovacao": "Aprovação",
    }
    client_timeline = api.get(f"/api/contracts/{alfa_id}/linha-do-tempo", headers=auth(aurora_client)).json()
    client_records = [event for event in client_timeline["eventos"] if event["tipo"] == "negociacao"]
    assert len(client_records) == 2
    assert all(event["visibilidade"] == "compartilhado" for event in client_records)
    assert api.get(f"/api/contracts/{alfa_id}/linha-do-tempo", headers=auth(horizon_client)).status_code == 404
    invalid_document = api.post(f"/api/contracts/{alfa_id}/negociacoes", headers=auth(lawyer), json={
        "occurred_on": "2026-12-01", "kind": "registro", "content": "Documento externo",
        "visibility": "interno", "document_id": horizon_doc_id,
    })
    assert invalid_document.status_code == 422
    created = api.post(f"/api/contracts/{alfa_id}/negociacoes", headers=auth(lawyer), json={
        "occurred_on": "2026-12-01", "kind": "registro", "content": "Registro sintético",
        "visibility": "interno", "document_id": alfa_doc_id,
    })
    assert created.status_code == 201, created.text
    created_timeline = api.get(
        f"/api/contracts/{alfa_id}/linha-do-tempo", headers=auth(lawyer)
    ).json()
    assert next(event for event in created_timeline["eventos"]
                if event["id"] == f"neg-{created.json()['id']}")["titulo"] == "Registro"
    assert api.delete(f"/api/negociacoes/{created.json()['id']}", headers=auth(lawyer)).status_code == 204
    with factory() as db:
        assert db.get(NegotiationRecord, created.json()["id"]).archived_at is not None
    assert api.delete(f"/api/documents/{alfa_doc_id}", headers=auth(lawyer)).status_code == 204
    archived_doc_timeline = api.get(
        f"/api/contracts/{alfa_id}/linha-do-tempo", headers=auth(lawyer)
    ).json()
    assert not any(event["id"] == f"doc-{alfa_doc_id}" for event in archived_doc_timeline["eventos"])
    assert api.patch(f"/api/contracts/{teta_id}", headers=auth(lawyer), json={"stage": "encerrado"}).status_code == 200
    assert api.patch(f"/api/contracts/{teta_id}", headers=auth(lawyer), json={"stage": "invalida"}).status_code == 422
    audit = api.get(f"/api/auditoria?contract_id={teta_id}", headers=auth(lawyer)).json()
    assert any(row["tipo"] == "etapa" and row["resumo"] == "Etapa: negociacao → encerrado" for row in audit)
    with factory() as db:
        from backend.app.agent import execute_tool

        history = execute_tool(db, lawyer, "consultar_historico", {"contrato": "CT-AUR-001"})
        assert history["negociacao"]
        assert all(row["formalizado"] is False for row in history["negociacao"])
        assert db.get(Contract, zeta_id).stage == "aguardando_formalizacao"
    assert api.delete(f"/api/contracts/{zeta_id}", headers=auth(lawyer)).status_code == 204
    assert api.get(f"/api/contracts/{zeta_id}/linha-do-tempo", headers=auth(lawyer)).status_code == 404
    assert api.get("/api/valor", headers=auth(lawyer)).json()["contratos_monitorados"] == 10


def test_legacy_sqlite_rebuild_preserves_contracts_and_document_foreign_key(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE contracts (id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL, "
            "supplier_id INTEGER NOT NULL, code VARCHAR(80) UNIQUE NOT NULL, title VARCHAR(240) NOT NULL, "
            "start_date DATE, end_date DATE, stage VARCHAR(30) NOT NULL)"
        )
        connection.exec_driver_sql(
            "INSERT INTO contracts VALUES (1, 1, 1, 'LEGACY', 'Antigo', '2026-01-01', NULL, 'vigente')"
        )
    create_tables(engine)
    create_tables(engine)
    assert "contracts" in {key["referred_table"] for key in inspect(engine).get_foreign_keys("documents")}
    with sessionmaker(bind=engine)() as db:
        assert db.get(Contract, 1).start_date == date(2026, 1, 1)
        db.add(Contract(company_id=2, code="LEGACY"))
        db.commit()
    engine.dispose()
