import io
from datetime import date

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.db import Base, create_tables, get_db
from backend.app.main import create_app
from backend.app.models import (
    AgentTrace,
    AnalysisRun,
    AuditEvent,
    Company,
    Contract,
    Document,
    DocumentFact,
    Finding,
    LawyerAssignment,
    Publication,
    Supplier,
    User,
)
from backend.app.security import hash_password


def _login(client: TestClient, email: str, password: str = "senha"):
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text


@pytest.fixture
def recursos_env(monkeypatch):
    monkeypatch.setenv("KLAUZ_HOJE", "2026-12-05")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()

    aurora = Company(name="Aurora Varejo S.A.", cnpj="11.111.111/0001-11")
    horizonte = Company(name="Construtora Horizonte Ltda.", cnpj="22.222.222/0001-22")
    outra = Company(name="Empresa Externa S.A.", cnpj="33.333.333/0001-33")
    sup_a = Supplier(name="Iota Cloud")
    sup_b = Supplier(name="Epsilon Energia")
    db.add_all([aurora, horizonte, outra, sup_a, sup_b])
    db.flush()

    lawyer = User(
        email="helena@klauz.demo", name="Dra. Helena Prado", role="advogado",
        password_hash=hash_password("senha"), company_id=None,
    )
    client_aur = User(
        email="compras@aurora.demo", name="Mariana Costa", role="cliente",
        password_hash=hash_password("senha"), company_id=aurora.id,
    )
    client_hor = User(
        email="juridico@horizonte.demo", name="Rafael Mendes", role="cliente",
        password_hash=hash_password("senha"), company_id=horizonte.id,
    )
    admin = User(
        email="admin@klauz.demo", name="Admin Klauz", role="admin",
        password_hash=hash_password("senha"), company_id=None,
    )
    db.add_all([lawyer, client_aur, client_hor, admin])
    db.flush()

    # Lawyer is assigned to Aurora and Horizonte, NOT to `outra`
    db.add_all([
        LawyerAssignment(lawyer_id=lawyer.id, company_id=aurora.id),
        LawyerAssignment(lawyer_id=lawyer.id, company_id=horizonte.id),
    ])

    # CT-AUR-009: deadline 2027-01-01 (27d from 2026-12-05 -> faixa 30) + pending finding
    ct_aur_009 = Contract(
        company_id=aurora.id, supplier_id=sup_a.id, code="CT-AUR-009",
        title="Plataforma de RH em nuvem", start_date=date(2026, 2, 1), end_date=date(2027, 1, 31),
    )
    # CT-AUR-005: contrato 30 dias -> aditivo 45 dias (deadline 2027-03-16 -> 101d, outside 90d)
    ct_aur_005 = Contract(
        company_id=aurora.id, supplier_id=sup_b.id, code="CT-AUR-005",
        title="Fornecimento de energia", start_date=date(2026, 5, 1), end_date=date(2027, 4, 30),
    )
    # CT-AUR-007: contrato 30 dias + ignored minuta 15 dias (deadline 2027-02-01 -> 58d, faixa 60)
    ct_aur_007 = Contract(
        company_id=aurora.id, supplier_id=sup_b.id, code="CT-AUR-007",
        title="Refeições corporativas", start_date=date(2026, 6, 1), end_date=date(2027, 3, 3),
    )
    # CT-AUR-004: sem data (dias úteis -> revisão necessária)
    ct_aur_004 = Contract(
        company_id=aurora.id, supplier_id=sup_a.id, code="CT-AUR-004",
        title="Vigilância patrimonial", start_date=date(2026, 3, 1), end_date=date(2027, 2, 28),
    )
    # CT-HOR-001: Horizonte contract (deadline 2026-12-01 -> vencido)
    ct_hor_001 = Contract(
        company_id=horizonte.id, supplier_id=sup_a.id, code="CT-HOR-001",
        title="Transporte de obra", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31),
    )
    # CT-EXT-001: Unassigned company contract
    ct_ext_001 = Contract(
        company_id=outra.id, supplier_id=sup_a.id, code="CT-EXT-001",
        title="Contrato Externo", start_date=date(2026, 1, 1), end_date=date(2027, 1, 10),
    )
    db.add_all([ct_aur_009, ct_aur_005, ct_aur_007, ct_aur_004, ct_hor_001, ct_ext_001])
    db.flush()

    # Documents
    doc_009_shared = Document(
        contract_id=ct_aur_009.id, company_id=aurora.id, kind="contrato",
        title="Contrato CT-AUR-009", formal_status="formalizado", effective_date=date(2026, 2, 1),
        sha256="1" * 64, storage_key="009.pdf", filename="009.pdf", pages=3,
        visibility="compartilhado", uploaded_by=lawyer.id, processing_status="concluido",
    )
    doc_009_internal = Document(
        contract_id=ct_aur_009.id, company_id=aurora.id, kind="minuta",
        title="Minuta Interna Secreta 009", formal_status="minuta", effective_date=None,
        sha256="2" * 64, storage_key="009-int.pdf", filename="009-int.pdf", pages=1,
        visibility="interno", uploaded_by=lawyer.id, processing_status="concluido",
    )
    doc_005_base = Document(
        contract_id=ct_aur_005.id, company_id=aurora.id, kind="contrato",
        title="Contrato Base CT-AUR-005", formal_status="formalizado", effective_date=date(2026, 5, 1),
        sha256="3" * 64, storage_key="005-base.pdf", filename="005-base.pdf", pages=4,
        visibility="compartilhado", uploaded_by=lawyer.id, processing_status="concluido",
    )
    doc_005_aditivo = Document(
        contract_id=ct_aur_005.id, company_id=aurora.id, kind="aditivo",
        title="Aditivo nº 1", formal_status="formalizado", effective_date=date(2026, 8, 1),
        sha256="4" * 64, storage_key="005-ad1.pdf", filename="005-ad1.pdf", pages=2,
        visibility="compartilhado", uploaded_by=lawyer.id, processing_status="concluido",
    )
    doc_007_base = Document(
        contract_id=ct_aur_007.id, company_id=aurora.id, kind="contrato",
        title="Contrato Base CT-AUR-007", formal_status="formalizado", effective_date=date(2026, 6, 1),
        sha256="5" * 64, storage_key="007-base.pdf", filename="007-base.pdf", pages=3,
        visibility="compartilhado", uploaded_by=lawyer.id, processing_status="concluido",
    )
    doc_007_minuta = Document(
        contract_id=ct_aur_007.id, company_id=aurora.id, kind="minuta",
        title="Minuta de Aditivo 15 dias", formal_status="minuta", effective_date=None,
        sha256="6" * 64, storage_key="007-min.pdf", filename="007-min.pdf", pages=1,
        visibility="interno", uploaded_by=lawyer.id, processing_status="concluido",
    )
    doc_hor_shared = Document(
        contract_id=ct_hor_001.id, company_id=horizonte.id, kind="contrato",
        title="Contrato CT-HOR-001", formal_status="formalizado", effective_date=date(2026, 1, 1),
        sha256="7" * 64, storage_key="hor.pdf", filename="hor.pdf", pages=2,
        visibility="compartilhado", uploaded_by=lawyer.id, processing_status="concluido",
    )
    db.add_all([
        doc_009_shared, doc_009_internal, doc_005_base, doc_005_aditivo,
        doc_007_base, doc_007_minuta, doc_hor_shared,
    ])
    db.flush()

    # DocumentFacts
    db.add_all([
        DocumentFact(
            document_id=doc_009_shared.id, category="aviso_nao_renovacao",
            value_json={"dias": 30, "unidade": "corridos"},
            quote="aviso prévio de 30 dias corridos antes do término",
            page=2, clause_ref="Cláusula 6.2", quote_verified=True,
        ),
        DocumentFact(
            document_id=doc_009_internal.id, category="aviso_nao_renovacao",
            value_json={"dias": 90, "unidade": "corridos"},
            quote="proposta interna confidencial de 90 dias",
            page=1, clause_ref="Cláusula 1", quote_verified=True,
        ),
        DocumentFact(
            document_id=doc_005_base.id, category="aviso_nao_renovacao",
            value_json={"dias": 30, "unidade": "corridos"},
            quote="notificação com 30 dias corridos",
            page=2, clause_ref="Cláusula 4", quote_verified=True,
        ),
        DocumentFact(
            document_id=doc_005_aditivo.id, category="aviso_nao_renovacao",
            value_json={"dias": 45, "unidade": "corridos"},
            quote="altera-se o prazo de aviso para 45 dias corridos",
            page=1, clause_ref="Cláusula 2", quote_verified=True,
        ),
        DocumentFact(
            document_id=doc_007_base.id, category="aviso_nao_renovacao",
            value_json={"dias": 30, "unidade": "corridos"},
            quote="aviso mínimo de 30 dias corridos",
            page=2, clause_ref="Cláusula 5", quote_verified=True,
        ),
        DocumentFact(
            document_id=doc_007_minuta.id, category="aviso_nao_renovacao",
            value_json={"dias": 15, "unidade": "corridos"},
            quote="minuta propõe reduzir para 15 dias corridos",
            page=1, clause_ref="Cláusula 1", quote_verified=True,
        ),
        DocumentFact(
            document_id=doc_hor_shared.id, category="aviso_nao_renovacao",
            value_json={"dias": 30, "unidade": "corridos"},
            quote="aviso de 30 dias corridos Horizonte",
            page=1, clause_ref="Cláusula 3", quote_verified=True,
        ),
    ])
    db.flush()

    # AnalysisRuns & Findings & Publications
    run_009 = AnalysisRun(contract_id=ct_aur_009.id, seq=1, status="concluido")
    run_007 = AnalysisRun(contract_id=ct_aur_007.id, seq=1, status="concluido")
    run_004 = AnalysisRun(contract_id=ct_aur_004.id, seq=1, status="concluido")
    run_hor = AnalysisRun(contract_id=ct_hor_001.id, seq=1, status="concluido")
    db.add_all([run_009, run_007, run_004, run_hor])
    db.flush()

    ev_009 = {
        "id": f"{doc_009_shared.id}:2:Cláusula 6.2",
        "document_id": doc_009_shared.id,
        "document_title": doc_009_shared.title,
        "document_kind": "contrato",
        "page": 2,
        "clause_ref": "Cláusula 6.2",
        "quote": "aviso prévio de 30 dias corridos antes do término",
        "quote_verified": True,
    }
    ev_007 = {
        "id": f"{doc_007_base.id}:2:Cláusula 5",
        "document_id": doc_007_base.id,
        "document_title": doc_007_base.title,
        "document_kind": "contrato",
        "page": 2,
        "clause_ref": "Cláusula 5",
        "quote": "aviso mínimo de 30 dias corridos",
        "quote_verified": True,
    }
    ev_hor = {
        "id": f"{doc_hor_shared.id}:1:Cláusula 3",
        "document_id": doc_hor_shared.id,
        "document_title": doc_hor_shared.title,
        "document_kind": "contrato",
        "page": 1,
        "clause_ref": "Cláusula 3",
        "quote": "aviso de 30 dias corridos Horizonte",
        "quote_verified": True,
    }

    f_009 = Finding(
        contract_id=ct_aur_009.id, run_id=run_009.id, category="aviso_nao_renovacao",
        value_json={"dias": 30, "unidade": "corridos"}, status="aguardando_revisao",
        evidence_json=[ev_009],
        calculation_json={"data_base": "2027-01-31", "antecedencia": 30, "unidade": "corridos",
                          "resultado": "2027-01-01", "evidence_ids": [ev_009["id"]]},
    )
    f_007 = Finding(
        contract_id=ct_aur_007.id, run_id=run_007.id, category="aviso_nao_renovacao",
        value_json={"dias": 30, "unidade": "corridos"}, status="revisado",
        evidence_json=[ev_007],
        calculation_json={"data_base": "2027-03-03", "antecedencia": 30, "unidade": "corridos",
                          "resultado": "2027-02-01", "evidence_ids": [ev_007["id"]]},
    )
    f_004 = Finding(
        contract_id=ct_aur_004.id, run_id=run_004.id, category="aviso_nao_renovacao",
        value_json={"dias": 15, "unidade": "uteis"}, status="revisao_necessaria",
        gap_reason="dias úteis exigem revisão manual", evidence_json=[],
    )
    f_hor = Finding(
        contract_id=ct_hor_001.id, run_id=run_hor.id, category="aviso_nao_renovacao",
        value_json={"dias": 30, "unidade": "corridos"}, status="revisado",
        evidence_json=[ev_hor],
        calculation_json={"data_base": "2026-12-31", "antecedencia": 30, "unidade": "corridos",
                          "resultado": "2026-12-01", "evidence_ids": [ev_hor["id"]]},
    )
    db.add_all([f_009, f_007, f_004, f_hor])
    db.flush()

    pub_009 = Publication(
        contract_id=ct_aur_009.id, category="aviso_nao_renovacao", finding_id=f_009.id,
        value_json={"dias": 30, "unidade": "corridos"}, evidence_json=[ev_009],
        calculation_json={"data_base": "2027-01-31", "antecedencia": 30, "unidade": "corridos",
                          "resultado": "2027-01-01", "evidence_ids": [ev_009["id"]]},
        status="publicado", published_by=lawyer.id,
    )
    pub_007 = Publication(
        contract_id=ct_aur_007.id, category="aviso_nao_renovacao", finding_id=f_007.id,
        value_json={"dias": 30, "unidade": "corridos"}, evidence_json=[ev_007],
        calculation_json={"data_base": "2027-03-03", "antecedencia": 30, "unidade": "corridos",
                          "resultado": "2027-02-01", "evidence_ids": [ev_007["id"]]},
        status="publicado", published_by=lawyer.id,
    )
    pub_hor = Publication(
        contract_id=ct_hor_001.id, category="aviso_nao_renovacao", finding_id=f_hor.id,
        value_json={"dias": 30, "unidade": "corridos"}, evidence_json=[ev_hor],
        calculation_json={"data_base": "2026-12-31", "antecedencia": 30, "unidade": "corridos",
                          "resultado": "2026-12-01", "evidence_ids": [ev_hor["id"]]},
        status="publicado", published_by=lawyer.id,
    )
    db.add_all([pub_009, pub_007, pub_hor])
    db.flush()

    # Traces and AuditEvents
    trace_aur = AgentTrace(
        user_id=client_aur.id, company_id=aurora.id, contract_id=ct_aur_009.id,
        question="Qual o prazo do CT-AUR-009?",
        tool_calls_json=[{
            "name": "consultar_regra",
            "args": {"contract_code": "CT-AUR-009"},
            "result": {"evidence": [ev_009]},
        }],
        answer=f"O prazo é de 30 dias corridos [[fonte:{ev_009['id']}]].",
        model_id="claude-test", duration_ms=1250,
    )
    trace_hor = AgentTrace(
        user_id=client_hor.id, company_id=horizonte.id, contract_id=ct_hor_001.id,
        question="Qual o prazo do CT-HOR-001?",
        tool_calls_json=[], answer="30 dias.", model_id="claude-test", duration_ms=800,
    )
    trace_ext = AgentTrace(
        user_id=admin.id, company_id=outra.id, contract_id=ct_ext_001.id,
        question="Pergunta externa", tool_calls_json=[], answer="Resposta externa.",
        model_id="claude-test", duration_ms=500,
    )
    db.add_all([trace_aur, trace_hor, trace_ext])
    db.add(AuditEvent(
        entity="publication", entity_id=pub_009.id, action="published",
        actor_id=lawyer.id, data_json={"contract_id": ct_aur_009.id, "finding_id": f_009.id},
    ))
    db.add(AuditEvent(
        entity="document", entity_id=1, action="uploaded",
        actor_id=admin.id, data_json={"contract_id": ct_ext_001.id, "filename": "ext.pdf"},
    ))
    db.commit()

    app = create_app(start_worker=False, initialize_db=False)

    def override_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    yield {
        "app": app,
        "db": db,
        "ct_aur_009": ct_aur_009,
        "ct_aur_005": ct_aur_005,
        "ct_aur_007": ct_aur_007,
        "ct_aur_004": ct_aur_004,
        "ct_hor_001": ct_hor_001,
        "ct_ext_001": ct_ext_001,
        "doc_009_shared": doc_009_shared,
        "doc_009_internal": doc_009_internal,
        "doc_hor_shared": doc_hor_shared,
        "ev_009": ev_009,
        "ev_hor": ev_hor,
        "trace_aur": trace_aur,
        "trace_hor": trace_hor,
        "trace_ext": trace_ext,
    }
    db.close()
    engine.dispose()


def test_questions_db_migration_adds_new_columns():
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE documents (id INTEGER PRIMARY KEY)")
            conn.exec_driver_sql("CREATE TABLE questions (id INTEGER PRIMARY KEY, text TEXT)")
        create_tables(engine)
        q_cols = {c["name"] for c in inspect(engine).get_columns("questions")}
        assert {"evidence_json", "agent_trace_id", "created_at"}.issubset(q_cols)
    finally:
        engine.dispose()


def test_prazos_faixas_status_and_isolation(recursos_env):
    app = recursos_env["app"]

    # Lawyer sees Aurora + Horizonte, NOT Externa; CT-AUR-009 is faixa 30 & atualizacao_em_revisao
    with TestClient(app) as client:
        _login(client, "helena@klauz.demo")
        res = client.get("/api/prazos?horizonte=90")
        assert res.status_code == 200
        body = res.json()
        assert body["hoje"] == "2026-12-05"
        by_code = {item["code"]: item for item in body["itens"]}
        assert set(by_code.keys()) == {"CT-HOR-001", "CT-AUR-009", "CT-AUR-007"}
        assert by_code["CT-HOR-001"]["faixa"] == "vencido"
        assert by_code["CT-AUR-009"]["data_limite"] == "2027-01-01"
        assert by_code["CT-AUR-009"]["dias_restantes"] == 27
        assert by_code["CT-AUR-009"]["faixa"] == "30"
        assert by_code["CT-AUR-009"]["status"] == "atualizacao_em_revisao"
        assert by_code["CT-AUR-009"]["aviso"] == {"dias": 30, "unidade": "corridos"}
        assert by_code["CT-AUR-007"]["faixa"] == "60"
        assert by_code["CT-AUR-007"]["status"] == "publicado"
        sem_by_code = {item["code"]: item for item in body["sem_data"]}
        assert "CT-AUR-004" in sem_by_code
        assert "dias úteis" in sem_by_code["CT-AUR-004"]["motivo"]
        assert "CT-EXT-001" not in by_code and "CT-EXT-001" not in sem_by_code

        # Horizonte=30 filters out CT-AUR-007 (58d)
        res30 = client.get("/api/prazos?horizonte=30")
        assert {i["code"] for i in res30.json()["itens"]} == {"CT-HOR-001", "CT-AUR-009"}

    # Aurora client sees only Aurora, status stays "publicado", no internal gap_reason leak
    with TestClient(app) as client:
        _login(client, "compras@aurora.demo")
        res = client.get("/api/prazos?horizonte=90")
        assert res.status_code == 200
        body = res.json()
        codes = {item["code"] for item in body["itens"]}
        assert codes == {"CT-AUR-009", "CT-AUR-007"}
        aur009 = next(i for i in body["itens"] if i["code"] == "CT-AUR-009")
        assert aur009["status"] == "publicado"
        sem_004 = next(i for i in body["sem_data"] if i["code"] == "CT-AUR-004")
        assert "dias úteis" not in sem_004["motivo"]

    # Horizonte client never sees Aurora contracts
    with TestClient(app) as client:
        _login(client, "juridico@horizonte.demo")
        res = client.get("/api/prazos?horizonte=90")
        assert {i["code"] for i in res.json()["itens"]} == {"CT-HOR-001"}


def test_simular_alertas_and_audit(recursos_env):
    app = recursos_env["app"]

    with TestClient(app) as client:
        _login(client, "compras@aurora.demo")
        assert client.post("/api/prazos/alertas/simular", json={"horizonte": 30}).status_code == 403

    with TestClient(app) as client:
        _login(client, "helena@klauz.demo")
        res = client.post("/api/prazos/alertas/simular", json={"horizonte": 30})
        assert res.status_code == 200
        enviados = res.json()["enviados"]
        assert len(enviados) == 2
        by_code = {e["contract_code"]: e for e in enviados}
        assert by_code["CT-AUR-009"]["para"] == "compras@aurora.demo"
        assert by_code["CT-HOR-001"]["para"] == "juridico@horizonte.demo"

        aud = client.get("/api/auditoria?limite=20")
        assert aud.status_code == 200
        tipos = [row["tipo"] for row in aud.json()]
        assert "alerta_simulado" in tipos


def test_relatorio_pdf_content_and_isolation(recursos_env):
    app = recursos_env["app"]
    ct_aur_009 = recursos_env["ct_aur_009"]

    # Aurora client gets PDF with published rule & footer, WITHOUT internal doc
    with TestClient(app) as client:
        _login(client, "compras@aurora.demo")
        res = client.get(f"/api/contracts/{ct_aur_009.id}/relatorio.pdf")
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("application/pdf")
        reader = PdfReader(io.BytesIO(res.content))
        full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
        assert "CT-AUR-009" in full_text
        assert "2027-01-01" in full_text
        assert "aviso prévio de 30 dias corridos" in full_text
        assert "Gerado pelo Klauz" in full_text
        assert "Minuta Interna Secreta 009" not in full_text

    # Horizonte client gets 404 on Aurora PDF
    with TestClient(app) as client:
        _login(client, "juridico@horizonte.demo")
        assert client.get(f"/api/contracts/{ct_aur_009.id}/relatorio.pdf").status_code == 404


def test_comparacao_versions_and_client_filtering(recursos_env):
    app = recursos_env["app"]
    ct_aur_005 = recursos_env["ct_aur_005"]
    ct_aur_007 = recursos_env["ct_aur_007"]

    # CT-AUR-005: contrato 30 -> aditivo 45
    with TestClient(app) as client:
        _login(client, "helena@klauz.demo")
        res = client.get(f"/api/contracts/{ct_aur_005.id}/comparacao")
        assert res.status_code == 200
        data = res.json()
        assert len(data["documentos"]) == 2
        assert all(d["aplicado"] for d in data["documentos"])
        aviso = next(c for c in data["categorias"] if c["categoria"] == "aviso_nao_renovacao")
        assert aviso["alterada"] is True
        assert len(aviso["versoes"]) == 2
        assert aviso["versoes"][0]["valor"]["dias"] == 30
        assert aviso["versoes"][0]["aplicada"] is False
        assert "Aditivo" in (aviso["versoes"][0]["motivo"] or "")
        assert aviso["versoes"][1]["valor"]["dias"] == 45
        assert aviso["versoes"][1]["aplicada"] is True
        assert aviso["versoes"][1]["motivo"] is None

        # CT-AUR-007: contrato 30 + ignored minuta 15
        res7 = client.get(f"/api/contracts/{ct_aur_007.id}/comparacao")
        assert res7.status_code == 200
        d7 = res7.json()
        minuta_doc = next(d for d in d7["documentos"] if d["kind"] == "minuta")
        assert minuta_doc["aplicado"] is False
        assert "Minuta" in (minuta_doc["motivo"] or "")
        aviso7 = next(c for c in d7["categorias"] if c["categoria"] == "aviso_nao_renovacao")
        assert aviso7["alterada"] is False
        assert len(aviso7["versoes"]) == 2
        assert aviso7["versoes"][0]["valor"]["dias"] == 30
        assert aviso7["versoes"][0]["aplicada"] is True
        assert aviso7["versoes"][1]["valor"]["dias"] == 15
        assert aviso7["versoes"][1]["aplicada"] is False
        assert "Minuta" in (aviso7["versoes"][1]["motivo"] or "")

    # Client on CT-AUR-007 does NOT see internal minuta and only sees published categories
    with TestClient(app) as client:
        _login(client, "compras@aurora.demo")
        res7_cli = client.get(f"/api/contracts/{ct_aur_007.id}/comparacao")
        assert res7_cli.status_code == 200
        d7c = res7_cli.json()
        assert all(d["kind"] != "minuta" for d in d7c["documentos"])
        assert [c["categoria"] for c in d7c["categorias"]] == ["aviso_nao_renovacao"]

    # Horizonte client gets 404 on Aurora comparacao
    with TestClient(app) as client:
        _login(client, "juridico@horizonte.demo")
        assert client.get(f"/api/contracts/{ct_aur_005.id}/comparacao").status_code == 404


def test_auditoria_and_agent_trace_detail_and_isolation(recursos_env):
    app = recursos_env["app"]
    ct_aur_009 = recursos_env["ct_aur_009"]
    ct_ext_001 = recursos_env["ct_ext_001"]
    trace_aur = recursos_env["trace_aur"]
    trace_hor = recursos_env["trace_hor"]
    trace_ext = recursos_env["trace_ext"]

    # Client blocked from /api/auditoria
    with TestClient(app) as client:
        _login(client, "compras@aurora.demo")
        assert client.get("/api/auditoria").status_code == 403
        # Client can view own trace
        tr = client.get(f"/api/agent/traces/{trace_aur.id}")
        assert tr.status_code == 200
        body = tr.json()
        assert body["id"] == trace_aur.id
        assert body["pergunta"] == "Qual o prazo do CT-AUR-009?"
        assert body["duracao_s"] == 1.25
        assert len(body["ferramentas"]) == 1
        assert body["ferramentas"][0]["nome"] == "consultar_regra"
        assert len(body["citacoes"]) == 1
        assert "verificacao" in body
        # Client cannot view Horizonte trace
        assert client.get(f"/api/agent/traces/{trace_hor.id}").status_code == 404

    # Lawyer sees auditoria scoped to assigned companies (no CT-EXT-001)
    with TestClient(app) as client:
        _login(client, "helena@klauz.demo")
        res = client.get("/api/auditoria?limite=50")
        assert res.status_code == 200
        rows = res.json()
        assert any(r["tipo"] == "pergunta_ia" and r["trace_id"] == trace_aur.id for r in rows)
        assert any(r["tipo"] == "publicacao" and r["contrato"] == "CT-AUR-009" for r in rows)
        assert all(r["contrato"] != "CT-EXT-001" for r in rows)
        # Filter by contract_id
        filtered = client.get(f"/api/auditoria?contract_id={ct_aur_009.id}")
        assert filtered.status_code == 200
        assert all(r["contrato"] == "CT-AUR-009" for r in filtered.json())
        # Filter by unassigned contract -> 404
        assert client.get(f"/api/auditoria?contract_id={ct_ext_001.id}").status_code == 404
        # Trace access: Aurora OK, Externa 404
        assert client.get(f"/api/agent/traces/{trace_aur.id}").status_code == 200
        assert client.get(f"/api/agent/traces/{trace_ext.id}").status_code == 404


def test_questions_workflow_evidence_validation_and_isolation(recursos_env):
    app = recursos_env["app"]
    ct_aur_009 = recursos_env["ct_aur_009"]
    ct_hor_001 = recursos_env["ct_hor_001"]
    doc_009_internal = recursos_env["doc_009_internal"]
    ev_009 = recursos_env["ev_009"]
    ev_hor = recursos_env["ev_hor"]
    trace_aur = recursos_env["trace_aur"]
    trace_hor = recursos_env["trace_hor"]

    # Aurora client creates question linked to own trace
    with TestClient(app) as client:
        _login(client, "compras@aurora.demo")
        # Cannot link Horizonte contract or Horizonte trace
        assert client.post("/api/questions", json={
            "text": "Tentativa cruzada", "contract_id": ct_hor_001.id,
        }).status_code == 404
        assert client.post("/api/questions", json={
            "text": "Trace cruzado", "contract_id": ct_aur_009.id, "agent_trace_id": trace_hor.id,
        }).status_code == 404

        created = client.post("/api/questions", json={
            "text": "Podemos renovar automaticamente o CT-AUR-009?",
            "contract_id": ct_aur_009.id,
            "from_chat": True,
            "agent_trace_id": trace_aur.id,
        })
        assert created.status_code == 200
        qid = created.json()["id"]

        # Client cannot answer
        assert client.post(f"/api/questions/{qid}/answer", json={"answer": "oi"}).status_code == 403

    # Horizonte client cannot see Aurora question
    with TestClient(app) as client:
        _login(client, "juridico@horizonte.demo")
        assert client.get("/api/questions").json() == []

    # Lawyer tries invalid/internal/cross-company evidence_ids -> 400, then valid shared -> 200
    with TestClient(app) as client:
        _login(client, "helena@klauz.demo")
        internal_ev_id = f"{doc_009_internal.id}:1:Cláusula 1"
        assert client.post(f"/api/questions/{qid}/answer", json={
            "answer": "Com doc interno", "evidence_ids": [internal_ev_id],
        }).status_code == 400
        assert client.post(f"/api/questions/{qid}/answer", json={
            "answer": "Com doc de outra empresa", "evidence_ids": [ev_hor["id"]],
        }).status_code == 400
        assert client.post(f"/api/questions/{qid}/answer", json={
            "answer": "Com id inexistente", "evidence_ids": ["999:1:Cláusula X"],
        }).status_code == 400

        ok = client.post(f"/api/questions/{qid}/answer", json={
            "answer": "Sim, mas observe o aviso prévio de 30 dias corridos.",
            "evidence_ids": [ev_009["id"]],
        })
        assert ok.status_code == 200
        assert ok.json()["status"] == "respondida"
        assert len(ok.json()["evidence"]) == 1

        # Filter by status
        assert len(client.get("/api/questions?status=aberta").json()) == 0
        resp_list = client.get("/api/questions?status=respondida").json()
        assert len(resp_list) == 1
        row = resp_list[0]
        assert row["contract_code"] == "CT-AUR-009"
        assert row["company"] == "Aurora Varejo S.A."
        assert row["autor"] == "Mariana Costa"
        assert row["answered_by_name"] == "Dra. Helena Prado"
        assert row["agent_trace_id"] == trace_aur.id
        assert row["evidence"][0]["id"] == ev_009["id"]
        assert row["criada_em"] is not None
        assert row["answered_at"] is not None

        # Audit event recorded
        aud = client.get(f"/api/auditoria?contract_id={ct_aur_009.id}").json()
        assert any(a["tipo"] == "resposta_escritorio" for a in aud)

    # Aurora client sees answered question with evidence chips
    with TestClient(app) as client:
        _login(client, "compras@aurora.demo")
        rows = client.get("/api/questions").json()
        assert len(rows) == 1
        assert rows[0]["status"] == "respondida"
        assert rows[0]["evidence"][0]["document_id"] == recursos_env["doc_009_shared"].id
