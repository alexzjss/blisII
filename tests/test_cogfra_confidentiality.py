from datetime import datetime, timezone

import boto3
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from backend.app.agent import _citation_from_database, execute_tool
from backend.app.db import create_tables
from backend.app.models import (
    AgentTrace, Clause, DocumentFact, LawyerAssignment, Publication, Question, User,
)
from backend.app.security import create_token
from test_recursos import _login, recursos_env


def test_client_comparison_uses_published_values_and_quotes(recursos_env):
    db = recursos_env["db"]
    contract = recursos_env["ct_aur_009"]
    source = recursos_env["doc_009_shared"]
    draft = recursos_env["doc_009_internal"]
    draft.visibility = "compartilhado"
    fact = db.query(DocumentFact).filter_by(document_id=source.id).first()
    fact.value_json = {"dias": 99}
    fact.quote = "Prazo ainda não publicado."
    published = db.query(Publication).filter_by(contract_id=contract.id).one()
    db.add(Publication(
        contract_id=contract.id, category=published.category, finding_id=published.finding_id,
        value_json={"dias": 15}, evidence_json=published.evidence_json, status="historico",
        published_by=published.published_by, published_at=published.published_at,
    ))
    db.commit()

    with TestClient(recursos_env["app"]) as client:
        _login(client, "compras@aurora.demo")
        response = client.get(f"/api/contracts/{contract.id}/comparacao")
    assert response.status_code == 200
    payload = response.json()
    assert [row["document_id"] for row in payload["documentos"]] == [source.id]
    notice = payload["categorias"][0]
    assert notice["alterada"] is True
    current = next(version for version in notice["versoes"] if version["aplicada"])
    assert current["valor"] == published.value_json
    assert current["evidence"]["quote"] == recursos_env["ev_009"]["quote"]
    assert next(version for version in notice["versoes"] if not version["aplicada"])["valor"] == {
        "dias": 15
    }


def test_client_comparison_uses_visible_source_after_primary_source_is_archived(recursos_env):
    db = recursos_env["db"]
    contract = recursos_env["ct_aur_009"]
    primary = recursos_env["doc_009_internal"]
    visible = recursos_env["doc_009_shared"]
    primary.visibility = "compartilhado"
    primary.archived_at = datetime.now(timezone.utc)
    published = db.query(Publication).filter_by(contract_id=contract.id).one()
    published.evidence_json = [
        {"id": f"{primary.id}:1:Cláusula 1", "document_id": primary.id, "quote": "Fonte arquivada"},
        recursos_env["ev_009"],
    ]
    db.commit()

    with TestClient(recursos_env["app"]) as client:
        _login(client, "compras@aurora.demo")
        response = client.get(f"/api/contracts/{contract.id}/comparacao")
    assert response.status_code == 200
    payload = response.json()
    assert [row["document_id"] for row in payload["documentos"]] == [visible.id]
    version, = payload["categorias"][0]["versoes"]
    assert version["aplicada"] is True
    assert version["document_id"] == visible.id
    assert version["evidence"]["id"] == recursos_env["ev_009"]["id"]


def test_question_evidence_requires_visible_publication_on_write_and_read(recursos_env):
    db = recursos_env["db"]
    contract = recursos_env["ct_aur_009"]
    draft = recursos_env["doc_009_internal"]
    draft.visibility = "compartilhado"
    unpublished_id = f"{draft.id}:1:Cláusula 1"
    author = db.query(User).filter_by(email="compras@aurora.demo").one()
    question = Question(
        company_id=contract.company_id, contract_id=contract.id, author_id=author.id,
        text="Pergunta sintética", answer="Resposta sintética", status="respondida",
        evidence_json=[{"id": unpublished_id, "document_id": draft.id, "quote": "Não publicado"}],
    )
    db.add(question)
    db.commit()

    with TestClient(recursos_env["app"]) as client:
        _login(client, "compras@aurora.demo")
        assert client.get("/api/questions").json()[0]["evidence"] == []
        _login(client, "helena@klauz.demo")
        answer_url = f"/api/questions/{question.id}/answer"
        assert client.post(answer_url, json={
            "answer": "Resposta sintética", "evidence_ids": [unpublished_id],
        }).status_code == 400
        evidence_id = recursos_env["ev_009"]["id"]
        response = client.post(answer_url, json={
            "answer": "Resposta com publicação", "evidence_ids": [evidence_id],
        })
        assert response.status_code == 200
        _login(client, "compras@aurora.demo")
        assert client.get("/api/questions").json()[0]["evidence"][0]["id"] == evidence_id
        recursos_env["doc_009_shared"].archived_at = datetime.now(timezone.utc)
        db.commit()
        assert client.get("/api/questions").json()[0]["evidence"] == []


def test_trace_reader_needs_all_recorded_companies(recursos_env, monkeypatch):
    db = recursos_env["db"]
    contract = recursos_env["ct_aur_009"]
    other = recursos_env["ct_hor_001"]
    author = db.query(User).filter_by(email="helena@klauz.demo").one()
    peer = User(
        email="par@example.test", name="Advogada sintética", role="advogado", password_hash="unused"
    )
    db.add(peer)
    db.flush()
    db.add(LawyerAssignment(lawyer_id=peer.id, company_id=contract.company_id))
    legacy = AgentTrace(
        user_id=author.id, contract_id=contract.id, question="Traço antigo",
        answer="Contexto antigo sem escopo registrado.",
    )
    db.add(legacy)
    db.commit()

    class FakeBedrock:
        def converse(self, messages, **kwargs):
            content = [{"text": "Resposta sintética."}]
            if len(messages) == 1:
                content = [{"toolUse": {
                    "name": "listar_carteira", "input": {}, "toolUseId": "carteira",
                }}]
            return {"output": {"message": {"role": "assistant", "content": content}}}

    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: FakeBedrock())
    with TestClient(recursos_env["app"]) as client:
        _login(client, "helena@klauz.demo")
        selected_response = client.post("/api/agent/ask", json={
            "question": "Liste os contratos da empresa selecionada.", "contract_id": contract.id,
        })
        assert selected_response.status_code == 200
        selected = db.query(AgentTrace).order_by(AgentTrace.id.desc()).first()
        assert selected.scope_company_ids_json == [contract.company_id]
        companies = {row["code"] for row in selected_response.json()["trace"][0]["result"]}
        assert contract.code in companies and other.code not in companies

        portfolio_response = client.post("/api/agent/ask", json={"question": "Liste minha carteira."})
        assert portfolio_response.status_code == 200
        portfolio = db.query(AgentTrace).order_by(AgentTrace.id.desc()).first()
        assert set(portfolio.scope_company_ids_json) == {contract.company_id, other.company_id}
        assert client.get(f"/api/agent/traces/{portfolio.id}").status_code == 200

        peer_headers = {"Authorization": f"Bearer {create_token(peer)}"}
        assert client.get(f"/api/agent/traces/{selected.id}", headers=peer_headers).status_code == 200
        assert client.get(f"/api/agent/traces/{portfolio.id}", headers=peer_headers).status_code == 404
        assert client.get(f"/api/agent/traces/{legacy.id}", headers=peer_headers).status_code == 404
        audit = client.get("/api/auditoria", headers=peer_headers).json()
        assert selected.id in {row["trace_id"] for row in audit}
        assert portfolio.id not in {row["trace_id"] for row in audit}
        assert legacy.id not in {row["trace_id"] for row in audit}

        db.query(LawyerAssignment).filter_by(
            lawyer_id=author.id, company_id=other.company_id
        ).delete()
        db.commit()
        assert client.get(f"/api/agent/traces/{portfolio.id}").status_code == 404


def test_agent_trace_scope_column_is_added_for_existing_database():
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE agent_traces (id INTEGER PRIMARY KEY)")
        create_tables(engine)
        assert "scope_company_ids_json" in {
            column["name"] for column in inspect(engine).get_columns("agent_traces")
        }
    finally:
        engine.dispose()


def test_agent_fallback_does_not_cite_unverified_fact(recursos_env):
    db = recursos_env["db"]
    lawyer = db.query(User).filter_by(email="helena@klauz.demo").one()
    source = recursos_env["doc_009_shared"]
    fact = db.query(DocumentFact).filter_by(document_id=source.id).first()
    evidence_id = f"{source.id}:{fact.page}:{fact.clause_ref}"
    assert _citation_from_database(db, lawyer, evidence_id)["quote_verified"] is True
    fact.quote_verified = False
    db.commit()
    assert _citation_from_database(db, lawyer, evidence_id) is None


def test_document_search_respects_recorded_tenant_scope_and_publication(recursos_env):
    db = recursos_env["db"]
    company_id = recursos_env["ct_aur_009"].company_id
    source = recursos_env["doc_009_shared"]
    draft = recursos_env["doc_009_internal"]
    other = recursos_env["doc_hor_shared"]
    draft.visibility = "compartilhado"
    db.add_all([
        Clause(document_id=doc.id, page=1, clause_ref="Cláusula de prazo", text="aviso contratual")
        for doc in (source, draft, other)
    ])
    db.commit()
    args = {"consulta": "aviso contratual"}
    lawyer = db.query(User).filter_by(email="helena@klauz.demo").one()
    client = db.query(User).filter_by(email="compras@aurora.demo").one()

    lawyer_results = execute_tool(
        db, lawyer, "buscar_nos_documentos", args, company_ids=[company_id]
    )["resultados"]
    client_results = execute_tool(db, client, "buscar_nos_documentos", args)["resultados"]
    assert {item["evidence"]["document_id"] for item in lawyer_results} == {source.id, draft.id}
    assert [item["evidence"]["document_id"] for item in client_results] == [source.id]
