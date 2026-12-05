import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.agent import execute_tool
from backend.app.db import Base, get_db
from backend.app.main import create_app
from backend.app.models import (
    AnalysisRun,
    Company,
    Contract,
    Document,
    Finding,
    LawyerAssignment,
    Publication,
    Supplier,
    User,
)
from backend.app.security import hash_password


@pytest.fixture
def scoped_api():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    company_a = Company(name="Aurora", cnpj="00.000.001/0001-91")
    company_b = Company(name="Horizonte", cnpj="00.000.002/0001-72")
    supplier = Supplier(name="Alfa Logística")
    db.add_all([company_a, company_b, supplier])
    db.flush()
    lawyer = User(email="advogado@example.test", name="Advogada", role="advogado",
                  password_hash=hash_password("senha"), company_id=None)
    client_a = User(email="a@example.test", name="Cliente A", role="cliente",
                    password_hash=hash_password("senha"), company_id=company_a.id)
    client_b = User(email="b@example.test", name="Cliente B", role="cliente",
                    password_hash=hash_password("senha"), company_id=company_b.id)
    admin = User(email="admin@example.test", name="Admin", role="admin",
                 password_hash=hash_password("senha"), company_id=None)
    db.add_all([lawyer, client_a, client_b, admin])
    db.flush()
    db.add_all([
        LawyerAssignment(lawyer_id=lawyer.id, company_id=company_a.id),
        LawyerAssignment(lawyer_id=lawyer.id, company_id=company_b.id),
    ])
    contract_a = Contract(company_id=company_a.id, supplier_id=supplier.id, code="CT-AUR-001",
                          title="Contrato Aurora")
    contract_b = Contract(company_id=company_b.id, supplier_id=supplier.id, code="CT-HOR-001",
                          title="Contrato Horizonte")
    db.add_all([contract_a, contract_b])
    db.flush()
    doc_a = Document(
        contract_id=contract_a.id, company_id=company_a.id, kind="contrato",
        title="Contrato Aurora", formal_status="formalizado", sha256="a" * 64,
        storage_key="a.pdf", filename="a.pdf", pages=1, visibility="compartilhado",
        uploaded_by=lawyer.id, processing_status="concluido",
    )
    doc_b_internal = Document(
        contract_id=contract_b.id, company_id=company_b.id, kind="contrato",
        title="Interno B", formal_status="formalizado", sha256="b" * 64,
        storage_key="b.pdf", filename="b.pdf", pages=1, visibility="interno",
        uploaded_by=lawyer.id, processing_status="concluido",
    )
    doc_b_shared = Document(
        contract_id=contract_b.id, company_id=company_b.id, kind="contrato",
        title="Compartilhado B", formal_status="formalizado", sha256="c" * 64,
        storage_key="c.pdf", filename="c.pdf", pages=1, visibility="compartilhado",
        uploaded_by=lawyer.id, processing_status="concluido",
    )
    db.add_all([doc_a, doc_b_internal, doc_b_shared])
    db.flush()
    run_a = AnalysisRun(contract_id=contract_a.id, seq=1, status="concluido")
    run_b = AnalysisRun(contract_id=contract_b.id, seq=1, status="concluido")
    db.add_all([run_a, run_b])
    db.flush()
    finding_a = Finding(
        contract_id=contract_a.id, run_id=run_a.id, category="aviso_nao_renovacao",
        value_json={"dias": 30}, status="aguardando_revisao", evidence_json=[],
    )
    finding_b = Finding(
        contract_id=contract_b.id, run_id=run_b.id, category="aviso_nao_renovacao",
        value_json={"dias": 30}, status="revisado",
        evidence_json=[{
            "id": f"{doc_b_shared.id}:1:Cláusula 3",
            "document_id": doc_b_shared.id, "document_title": "Compartilhado B",
            "document_kind": "contrato", "page": 1, "clause_ref": "Cláusula 3",
            "quote": "aviso de trinta dias", "quote_verified": True,
        }],
    )
    db.add_all([finding_a, finding_b])
    db.flush()
    db.add_all([
        Publication(
            contract_id=contract_a.id, category="aviso_nao_renovacao", finding_id=finding_a.id,
            value_json={"dias": 30}, evidence_json=[{
                "id": f"{doc_a.id}:1:Cláusula 3", "document_id": doc_a.id,
                "document_title": "Contrato Aurora", "document_kind": "contrato",
                "page": 1, "clause_ref": "Cláusula 3", "quote": "aviso de trinta dias",
                "quote_verified": True,
            }], status="publicado", published_by=lawyer.id,
        ),
        Publication(
            contract_id=contract_b.id, category="aviso_nao_renovacao", finding_id=finding_b.id,
            value_json={"dias": 30}, evidence_json=finding_b.evidence_json,
            status="publicado", published_by=lawyer.id,
        ),
    ])
    db.commit()
    ids = {
        "company_a": company_a.id, "company_b": company_b.id,
        "contract_a": contract_a.id, "contract_b": contract_b.id,
        "doc_a": doc_a.id, "doc_b_internal": doc_b_internal.id,
        "doc_b_shared": doc_b_shared.id, "finding_a": finding_a.id,
    }

    def override_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app = create_app(start_worker=False, initialize_db=False)
    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    client.post("/api/auth/login", json={"email": "b@example.test", "password": "senha"})
    yield client, db, ids, client_b
    client.close()
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_client_company_b_cannot_access_company_a_contract_documents_or_findings(scoped_api):
    client, _, ids, _ = scoped_api
    assert client.get(f"/api/companies/{ids['company_a']}/contracts").status_code == 404
    assert client.get(f"/api/contracts/{ids['contract_a']}").status_code == 404
    assert client.get(f"/api/contracts/{ids['contract_a']}/history").status_code == 404
    assert client.get(f"/api/documents/{ids['doc_a']}/source").status_code == 404
    assert client.get(f"/api/documents/{ids['doc_a']}/file").status_code == 404
    assert client.get(f"/api/findings/{ids['finding_a']}").status_code == 404


def test_client_only_gets_published_data_and_cannot_view_internal_company_docs(scoped_api):
    client, _, ids, _ = scoped_api
    detail = client.get(f"/api/contracts/{ids['contract_b']}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["findings"] == []
    assert all(document["visibility"] == "compartilhado" for document in body["documents"])
    assert [document["id"] for document in body["documents"]] == [ids["doc_b_shared"]]
    assert client.get(f"/api/documents/{ids['doc_b_internal']}/source").status_code == 404


def test_agent_tools_are_scoped_to_jwt_company(scoped_api):
    _, db, _, client_b = scoped_api
    carteira = execute_tool(db, client_b, "listar_carteira", {})
    assert [row["code"] for row in carteira] == ["CT-HOR-001"]
    with pytest.raises(Exception) as exc:
        execute_tool(db, client_b, "consultar_regra", {
            "contrato": "CT-AUR-001", "categoria": "aviso_nao_renovacao"
        })
    assert getattr(exc.value, "status_code", None) == 404


def test_admin_login_can_access_all_companies(scoped_api):
    client, _, ids, _ = scoped_api
    response = client.post("/api/auth/login", json={
        "email": "admin@example.test", "password": "senha"
    })
    assert response.status_code == 200
    companies = client.get("/api/companies")
    assert {row["id"] for row in companies.json()} == {ids["company_a"], ids["company_b"]}


def test_agent_api_uses_authenticated_company_scope(scoped_api, monkeypatch):
    import boto3

    class FakeBedrock:
        calls = 0

        def converse(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                message = {
                    "role": "assistant",
                    "content": [{
                        "toolUse": {
                            "name": "listar_carteira",
                            "toolUseId": "tool-1",
                            "input": {},
                        }
                    }],
                }
            else:
                message = {"role": "assistant", "content": [{"text": "Carteira consultada."}]}
            return {"output": {"message": message}}

    fake = FakeBedrock()
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: fake)
    client, _, _, _ = scoped_api
    response = client.post("/api/agent/ask", json={"question": "Liste minha carteira."})
    assert response.status_code == 200
    body = response.json()
    assert body["trace"][0]["result"][0]["code"] == "CT-HOR-001"
    assert "CT-AUR-001" not in str(body)
