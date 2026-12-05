import logging
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.agent import (
    _citation_from_database,
    _citation_index,
    _complete_citation,
    execute_tool,
)
from backend.app.db import Base, get_db
from backend.app.main import create_app
from backend.app.models import (
    AnalysisRun,
    AgentTrace,
    Clause,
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
    db.add_all([
        DocumentFact(
            document_id=doc_a.id, category="aviso_nao_renovacao",
            value_json={"dias": 30}, quote="aviso de trinta dias",
            page=1, clause_ref="Cláusula 2", quote_verified=True,
        ),
        DocumentFact(
            document_id=doc_b_internal.id, category="aviso_nao_renovacao",
            value_json={"dias": 15}, quote="prazo interno de quinze dias",
            page=1, clause_ref="Cláusula 2", quote_verified=True,
        ),
        DocumentFact(
            document_id=doc_b_shared.id, category="aviso_nao_renovacao",
            value_json={"dias": 30}, quote="prazo de trinta dias",
            page=1, clause_ref="Cláusula 2", quote_verified=True,
        ),
    ])
    db.flush()
    db.add_all([
        Clause(
            document_id=doc_a.id, page=1, clause_ref="Cláusula 3",
            text="Aurora Alfa: aviso de renovação com prazo de 60 dias corridos.",
        ),
        Clause(
            document_id=doc_b_internal.id, page=1, clause_ref="Cláusula 4",
            text="Neurofluency: prazo confidencial de 30 dias.",
        ),
        Clause(
            document_id=doc_b_shared.id, page=1, clause_ref="Cláusula 2",
            text="Prazo público de 30 dias corridos para não renovação.",
        ),
    ])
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
    db.add(Finding(
        contract_id=contract_b.id, run_id=run_b.id, category="rescisao",
        value_json={"resumo": "Rescisão por inadimplemento"}, status="aguardando_revisao",
        evidence_json=[],
    ))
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
            calculation_json={
                "resultado": None,
                "evidence_ids": [f"{doc_b_shared.id}:1:Cláusula 2"],
            },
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
    assert body["rules"]["atualizacao_em_revisao"] is False
    assert all(document["visibility"] == "compartilhado" for document in body["documents"])
    assert [document["id"] for document in body["documents"]] == [ids["doc_b_shared"]]
    assert body["publications"][0]["published_by_name"] == "Advogada"
    assert client.get(f"/api/documents/{ids['doc_b_internal']}/source").status_code == 404


def test_agent_tools_expose_structured_rescision_and_liability_values(scoped_api):
    _, db, ids, client_b = scoped_api
    lawyer = db.query(User).filter_by(email="advogado@example.test").one()
    run = db.query(AnalysisRun).filter_by(contract_id=ids["contract_b"]).one()
    values = {
        "rescisao": {
            "prazo_cura_dias": 15,
            "aviso_rescisao_dias": 30,
            "unidade": "corridos",
            "multa": "multa de 10% do saldo devedor",
            "resumo": "Rescisão imotivada mediante aviso.",
        },
        "limitacao_responsabilidade": {
            "tipo": "teto",
            "base": "valor anual do contrato",
            "valor": 100000.0,
            "resumo": "Responsabilidade limitada ao valor anual.",
        },
    }
    for category, value in values.items():
        finding = Finding(
            contract_id=ids["contract_b"],
            run_id=run.id,
            category=category,
            value_json=value,
            status="aguardando_revisao",
            evidence_json=[],
        )
        db.add(finding)
        db.flush()
        db.add(Publication(
            contract_id=ids["contract_b"],
            category=category,
            finding_id=finding.id,
            value_json=value,
            evidence_json=[],
            status="publicado",
            published_by=lawyer.id,
        ))
    db.commit()

    portfolio = execute_tool(db, client_b, "listar_carteira", {})
    contract = next(row for row in portfolio if row["code"] == "CT-HOR-001")
    for category, value in values.items():
        assert contract["categorias"][category]["valor"] == value
        rule = execute_tool(db, client_b, "consultar_regra", {
            "contrato": "CT-HOR-001", "categoria": category,
        })
        assert rule["valor"] == value


def test_logout_does_not_require_a_response_query_parameter(scoped_api):
    client, _, _, _ = scoped_api
    response = client.post("/api/auth/logout")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_contract_history_includes_reviewer_and_publisher_names(scoped_api):
    client, _, ids, _ = scoped_api
    client.post("/api/auth/login", json={
        "email": "advogado@example.test", "password": "senha"
    })
    review = client.post(f"/api/findings/{ids['finding_a']}/review", json={
        "decision": "confirmar", "justification": "Revisão da evidência."
    })
    assert review.status_code == 200
    detail = client.get(f"/api/contracts/{ids['contract_a']}").json()
    assert detail["publications"][0]["published_by_name"] == "Advogada"
    history = client.get(f"/api/contracts/{ids['contract_a']}/history").json()
    review_event = next(row for row in history if row["action"] == "confirmar")
    assert review_event["reviewer_name"] == "Advogada"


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
    admin_row = client.get(
        f"/api/companies/{ids['company_a']}/contracts"
    ).json()[0]
    assert admin_row["rules"]["aviso_nao_renovacao"]["status"] == "aguardando_revisao"

    client.post("/api/auth/login", json={
        "email": "advogado@example.test", "password": "senha"
    })
    lawyer_row = client.get(
        f"/api/companies/{ids['company_a']}/contracts"
    ).json()[0]
    assert admin_row["rules"] == lawyer_row["rules"]


def test_document_search_only_returns_company_shared_documents_for_client(scoped_api):
    _, db, ids, client_b = scoped_api

    visible = execute_tool(db, client_b, "buscar_nos_documentos", {
        "consulta": "prazo de 30 dias",
    })
    internal = execute_tool(db, client_b, "buscar_nos_documentos", {
        "consulta": "Neurofluency prazo confidencial",
    })
    foreign = execute_tool(db, client_b, "buscar_nos_documentos", {
        "consulta": "Aurora Alfa aviso 60 dias",
    })
    accent_insensitive = execute_tool(db, client_b, "buscar_nos_documentos", {
        "consulta": "não renovação",
    })
    lawyer = db.query(User).filter_by(email="advogado@example.test").first()
    lawyer_internal = execute_tool(db, lawyer, "buscar_nos_documentos", {
        "consulta": "Neurofluency prazo confidencial",
    })

    assert [row["evidence"]["document_id"] for row in visible["resultados"]] == [
        ids["doc_b_shared"]
    ]
    assert visible["resultados"][0]["evidence"]["quote_verified"] is True
    assert visible["resultados"][0]["evidence"]["id"] == (
        f"{ids['doc_b_shared']}:1:Cláusula 2"
    )
    assert visible["resultados"][0]["situacao"] == "regra publicada"
    assert internal["resultados"] == []
    assert foreign["resultados"] == []
    assert accent_insensitive["resultados"][0]["evidence"]["document_id"] == ids["doc_b_shared"]
    assert lawyer_internal["resultados"][0]["evidence"]["document_id"] == ids["doc_b_internal"]

    publication = db.query(Publication).filter_by(contract_id=ids["contract_b"]).one()
    publication.status = "historico"
    db.flush()
    historical = execute_tool(db, client_b, "buscar_nos_documentos", {
        "consulta": "prazo de 30 dias",
    })

    assert historical["resultados"][0]["evidence"]["document_id"] == ids["doc_b_shared"]
    assert historical["resultados"][0]["situacao"] == "fonte de publicação histórica"

    db.add(Publication(
        contract_id=publication.contract_id, finding_id=publication.finding_id,
        category=publication.category, value_json=publication.value_json,
        evidence_json=publication.evidence_json, status="publicado", published_by=lawyer.id,
    ))
    db.flush()
    current = execute_tool(db, client_b, "buscar_nos_documentos", {
        "consulta": "prazo de 30 dias",
    })
    assert current["resultados"][0]["situacao"] == "regra publicada"


def test_client_document_search_requires_publication_for_same_contract(scoped_api):
    _, db, ids, client_b = scoped_api
    publication = db.query(Publication).filter_by(contract_id=ids["contract_b"]).one()
    evidence = publication.evidence_json
    publication.evidence_json = []

    contract = db.query(Contract).filter_by(id=ids["contract_b"]).one()
    other_contract = Contract(
        company_id=contract.company_id,
        supplier_id=contract.supplier_id,
        code="CT-HOR-002",
        title="Outro contrato Horizonte",
    )
    db.add(other_contract)
    db.flush()
    run = AnalysisRun(contract_id=other_contract.id, seq=1, status="concluido")
    db.add(run)
    db.flush()
    finding = Finding(
        contract_id=other_contract.id,
        run_id=run.id,
        category="aviso_nao_renovacao",
        value_json={"dias": 30},
        status="revisado",
        evidence_json=evidence,
    )
    db.add(finding)
    db.flush()
    lawyer = db.query(User).filter_by(email="advogado@example.test").one()
    db.add(Publication(
        contract_id=other_contract.id,
        category="aviso_nao_renovacao",
        finding_id=finding.id,
        value_json={"dias": 30},
        evidence_json=evidence,
        status="publicado",
        published_by=lawyer.id,
    ))
    db.flush()

    result = execute_tool(db, client_b, "buscar_nos_documentos", {
        "consulta": "prazo de 30 dias",
    })

    assert result["resultados"] == []


def test_document_search_evidence_is_indexed_for_citation_chips():
    evidence = {
        "id": "7:2:Cláusula 4", "document_id": 7, "page": 2,
        "quote": "Trecho literal do documento.", "quote_verified": True,
    }
    index = {}
    required_ids = set()

    _citation_index({"resultados": [{"evidence": evidence}]}, index, required_ids)

    assert index[evidence["id"]] == evidence
    assert _complete_citation(index[evidence["id"]])


def test_document_search_excludes_archived_documents_and_contracts(scoped_api):
    _, db, ids, client_b = scoped_api
    query = {"consulta": "prazo de 30 dias"}

    visible = execute_tool(db, client_b, "buscar_nos_documentos", query)
    assert visible["resultados"][0]["evidence"]["document_id"] == ids["doc_b_shared"]

    document = db.query(Document).filter_by(id=ids["doc_b_shared"]).one()
    document.archived_at = datetime.now(timezone.utc)
    db.flush()
    archived_document = execute_tool(db, client_b, "buscar_nos_documentos", query)
    assert archived_document["resultados"] == []

    document.archived_at = None
    contract = db.query(Contract).filter_by(id=ids["contract_b"]).one()
    contract.archived_at = datetime.now(timezone.utc)
    db.flush()
    archived_contract = execute_tool(db, client_b, "buscar_nos_documentos", query)
    assert archived_contract["resultados"] == []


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
            elif self.calls == 2:
                tool_result = kwargs["messages"][-1]["content"][0]["toolResult"]["content"][0]["json"]
                assert isinstance(tool_result, dict)
                row = tool_result["resultado"][0]
                assert row["code"] == "CT-HOR-001"
                message = {
                    "role": "assistant",
                    "content": [{
                        "toolUse": {
                            "name": "consultar_regra",
                            "toolUseId": "tool-2",
                            "input": {
                                "contrato": "CT-HOR-001",
                                "categoria": "aviso_nao_renovacao",
                            },
                        }
                    }],
                }
            else:
                tool_result = kwargs["messages"][-1]["content"][0]["toolResult"]["content"][0]["json"]
                assert isinstance(tool_result, dict)
                result = tool_result["resultado"]
                evidence = result["evidence"][0]
                calculation_id = result["calculation"]["evidence_ids"][0]
                message = {
                    "role": "assistant",
                    "content": [{
                        "text": (
                            f"Aviso de 30 dias [[fonte:{evidence['id']}]] "
                            f"[[fonte:{calculation_id}]] [[fonte:nao-retornada]]"
                        )
                    }],
                }
            return {"output": {"message": message}}

    fake = FakeBedrock()
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: fake)
    client, _, ids, _ = scoped_api
    response = client.post("/api/agent/ask", json={"question": "Liste minha carteira."})
    assert response.status_code == 200
    body = response.json()
    assert body["trace"][0]["result"][0]["code"] == "CT-HOR-001"
    assert [item["id"] for item in body["citations"]] == [
        body["trace"][1]["result"]["evidence"][0]["id"],
        body["trace"][1]["result"]["calculation"]["evidence_ids"][0],
    ]
    assert body["citations"][1] == {
        "id": f"{ids['doc_b_shared']}:1:Cláusula 2",
        "document_id": ids["doc_b_shared"],
        "document_title": "Compartilhado B",
        "document_kind": "contrato",
        "page": 1,
        "clause_ref": "Cláusula 2",
        "quote": "prazo de trinta dias",
        "quote_verified": True,
    }
    assert "CT-AUR-001" not in str(body)


def test_citation_index_resolves_calculation_ids_from_other_tool_results():
    evidence_id = "4:1:Cláusula 2"
    evidence = {
        "id": evidence_id,
        "document_id": 4,
        "page": 1,
        "quote": "prazo de quinze dias",
        "quote_verified": True,
    }
    index = {}
    required_ids = set()

    _citation_index({"calculation": {"evidence_ids": [evidence_id, "missing"]}},
                    index, required_ids)
    _citation_index({"evidence": [evidence]}, index, required_ids)

    assert index[evidence_id] == evidence
    assert required_ids == {evidence_id, "missing"}
    assert "missing" not in index
    assert _complete_citation(index[evidence_id])
    assert not _complete_citation({"id": "missing"})


def test_database_calculation_citations_respect_client_source_access(scoped_api):
    _, db, ids, client_b = scoped_api

    shared_id = f"{ids['doc_b_shared']}:1:Cláusula 2"
    internal_id = f"{ids['doc_b_internal']}:1:Cláusula 2"
    foreign_id = f"{ids['doc_a']}:1:Cláusula 2"

    assert _citation_from_database(db, client_b, shared_id)["document_id"] == ids["doc_b_shared"]
    assert _citation_from_database(db, client_b, internal_id) is None
    assert _citation_from_database(db, client_b, foreign_id) is None
    assert _citation_from_database(db, client_b, "999:1:Cláusula 2") is None


def test_agent_returns_no_foreign_contract_data(scoped_api, monkeypatch):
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
                            "name": "consultar_regra",
                            "toolUseId": "tool-1",
                            "input": {
                                "contrato": "CT-AUR-001",
                                "categoria": "aviso_nao_renovacao",
                            },
                        }
                    }],
                }
            else:
                tool_result = kwargs["messages"][-1]["content"][0]["toolResult"]["content"][0]["json"]
                assert tool_result == {
                    "resultado": {
                        "aviso": "Contrato não encontrado no contexto autorizado."
                    }
                }
                message = {
                    "role": "assistant",
                    "content": [{"text": "Não encontrei esse contrato no contexto autorizado."}],
                }
            return {"output": {"message": message}}

    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: FakeBedrock())
    client, _, _, _ = scoped_api
    response = client.post("/api/agent/ask", json={
        "question": "Qual o prazo do CT-AUR-001?"
    })
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Não encontrei esse contrato no contexto autorizado."
    assert body["trace"][0]["result"] == {
        "aviso": "Contrato não encontrado no contexto autorizado."
    }
    assert "dias" not in str(body)


def test_agent_uses_basaltu_query_and_returns_external_citation(scoped_api, monkeypatch):
    import boto3

    from backend.app import basaltu

    calls = []
    external_result = [{
        "norma": "Lei nº 10.406/2002",
        "artigo": "Art. 421",
        "trecho": "A liberdade contratual será exercida nos limites da função social.",
        "link": "https://example.test/lei",
    }]

    def fake_call_tool(name, arguments, timeout=8.0):
        calls.append((name, arguments, timeout))
        return external_result

    monkeypatch.setattr(basaltu, "call_tool", fake_call_tool)

    class FakeBedrock:
        calls = 0

        def converse(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                message = {
                    "role": "assistant",
                    "content": [{
                        "toolUse": {
                            "name": "pesquisar_legislacao",
                            "toolUseId": "law-1",
                            "input": {
                                "consulta": "prorrogação automática de contratos",
                                "tipo": "legislacao",
                            },
                        }
                    }],
                }
            else:
                tool_result = kwargs["messages"][-1]["content"][0]["toolResult"]["content"][0]["json"]
                assert isinstance(tool_result, dict)
                citation = tool_result["resultado"][0]
                message = {
                    "role": "assistant",
                    "content": [{
                        "text": (
                            "Como referência geral, consulte [[fonte:"
                            f"{citation['id']}]]. Não é parecer."
                        )
                    }],
                }
            return {"output": {"message": message}}

    client_options = {}

    def fake_bedrock_client(*args, **kwargs):
        client_options.update(kwargs)
        return FakeBedrock()

    monkeypatch.setattr(boto3, "client", fake_bedrock_client)
    client, _, _, _ = scoped_api
    client.post("/api/auth/login", json={
        "email": "advogado@example.test", "password": "senha"
    })
    response = client.post("/api/agent/ask", json={
        "question": "Qual a base legal da prorrogação automática de contratos?"
    })

    assert response.status_code == 200
    body = response.json()
    assert calls == [(
        "buscar_legislacao",
        {"consulta": "prorrogação automática de contratos", "limite": 3, "resumido": True},
        8.0,
    )]
    assert client_options["config"].retries == {
        "max_attempts": 3,
        "mode": "adaptive",
    }
    assert client_options["config"].read_timeout == 60
    assert body["citations"] == [{
        "id": "lei:lei_no_10_406_2002:art_421",
        "trecho": "A liberdade contratual será exercida nos limites da função social.",
        "link": "https://example.test/lei",
        "external": True,
        "source": "Basaltu",
        "norma": "Lei nº 10.406/2002",
        "artigo": "Art. 421",
    }]


def test_agent_logs_failure_with_tool_names(scoped_api, monkeypatch, caplog):
    import boto3

    from backend.app import agent

    class FakeBedrock:
        def converse(self, **kwargs):
            return {"output": {"message": {
                "role": "assistant",
                "content": [{
                    "toolUse": {
                        "name": "pesquisar_legislacao",
                        "toolUseId": "law-1",
                        "input": {"consulta": "renovação automática"},
                    }
                }],
            }}}

    def fail_tool(*args, **kwargs):
        raise RuntimeError("simulated tool failure")

    monkeypatch.setattr(agent, "execute_tool", fail_tool)
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: FakeBedrock())
    client, db, _, _ = scoped_api
    client.post("/api/auth/login", json={
        "email": "advogado@example.test", "password": "senha"
    })
    caplog.set_level(logging.ERROR, logger="backend.app.agent")

    response = client.post("/api/agent/ask", json={"question": "Pesquise a base legal."})

    assert response.status_code == 200
    assert response.json()["answer"].startswith("IA indisponível")
    assert response.json()["verificacao"] == {
        "status": "parcial", "frases_total": 0, "frases_sem_fonte": [],
    }
    assert response.json()["sugerir_encaminhamento"] is True
    assert response.json()["suggest_question"] is True
    trace_id = response.json()["trace_id"]
    trace = db.query(AgentTrace).filter_by(id=trace_id).one()
    assert trace.verification_json == response.json()["verificacao"]
    assert "agent failure; tools_called=['pesquisar_legislacao']" in caplog.text
    assert "simulated tool failure" in caplog.text


def test_image_only_pdf_upload_is_queued_for_ocr(scoped_api, monkeypatch):
    from backend.app import main

    class MemoryStorage:
        def put(self, key, content):
            self.key = key
            self.content = content

    storage = MemoryStorage()
    monkeypatch.setattr(main, "storage_backend", lambda: storage)
    image_pdf = Path(__file__).resolve().parents[1] / "data/demo-uploads/pdf-sem-texto.pdf"
    client, _, ids, _ = scoped_api
    client.post("/api/auth/login", json={
        "email": "advogado@example.test", "password": "senha"
    })
    response = client.post(
        f"/api/contracts/{ids['contract_a']}/documents",
        data={
            "kind": "contrato",
            "formal_status": "formalizado",
            "effective_date": "2025-01-01",
            "visibility": "interno",
        },
        files={"file": ("pdf-sem-texto.pdf", image_pdf.read_bytes(), "application/pdf")},
    )

    assert response.status_code == 200
    assert response.json()["processing_status"] == "pendente"
    detail = client.get(f"/api/contracts/{ids['contract_a']}").json()
    document = next(item for item in detail["documents"] if item["id"] == response.json()["id"])
    assert document["ocr"] is False
    assert storage.content.startswith(b"%PDF")
