import boto3
import pytest

from backend.app.models import AgentTrace, DocumentFact, Publication
from test_authorization import scoped_api


@pytest.mark.parametrize("quote_state", ["missing", "unverified", "blank", "verified"])
def test_agent_verifies_calculation_citation_only_when_quote_resolves(scoped_api, monkeypatch, quote_state):
    client, db, ids, _ = scoped_api
    document_id = ids["doc_b_shared"]
    fact = db.query(DocumentFact).filter_by(document_id=document_id).one()
    publication = db.query(Publication).filter_by(contract_id=ids["contract_b"]).one()
    evidence_id, = publication.calculation_json["evidence_ids"]
    if quote_state == "missing":
        db.delete(fact)
    elif quote_state == "unverified":
        fact.quote_verified = False
    elif quote_state == "blank":
        fact.quote = " "
    db.commit()

    marker = f"[[FONTE:{evidence_id}]]"
    answer = f"O aviso é de 30 dias {marker}."

    class BedrockStub:
        def converse(self, messages, **kwargs):
            if len(messages) == 1:
                content = [{"toolUse": {
                    "toolUseId": "regra", "name": "consultar_regra",
                    "input": {"contrato": "CT-HOR-001", "categoria": "aviso_nao_renovacao"},
                }}]
            else:
                content = [{"text": answer}]
            return {"output": {"message": {"role": "assistant", "content": content}}}

    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: BedrockStub())
    response = client.post("/api/agent/ask", json={"question": "Qual é o aviso?"})
    assert response.status_code == 200
    result = response.json()
    assert result["trace"][0]["result"]["calculation"]["evidence_ids"] == [evidence_id]
    assert db.get(AgentTrace, result["trace_id"]).verification_json == result["verificacao"]
    if quote_state == "verified":
        assert result["answer"] == f"O aviso é de 30 dias [[fonte:{evidence_id}]]."
        assert [item["id"] for item in result["citations"]] == [evidence_id]
        assert result["verificacao"]["status"] == "verificada"
        assert result["sugerir_encaminhamento"] is False
    else:
        assert result["answer"] == "O aviso é de 30 dias."
        assert result["citations"] == []
        assert result["verificacao"]["status"] == "parcial"
        assert result["verificacao"]["frases_sem_fonte"] == [{
            "texto": result["answer"], "motivo": "fonte inexistente",
        }]
        assert result["verificacao"]["frases_sem_fonte"][0]["texto"] in result["answer"]
        assert result["sugerir_encaminhamento"] is True


def test_verified_search_excerpt_replaces_incomplete_rule_citation(scoped_api, monkeypatch):
    client, db, ids, _ = scoped_api
    publication = db.query(Publication).filter_by(contract_id=ids["contract_b"]).one()
    evidence_id, = publication.calculation_json["evidence_ids"]
    publication.evidence_json = [{
        **publication.evidence_json[0], "id": evidence_id, "clause_ref": "Cláusula 2",
        "quote": "", "quote_verified": False,
    }]
    db.commit()
    answer = f"O aviso é de 30 dias [[fonte:{evidence_id}]]."

    class BedrockStub:
        def converse(self, messages, **kwargs):
            if len(messages) == 1:
                content = [
                    {"toolUse": {"toolUseId": "regra", "name": "consultar_regra", "input": {
                        "contrato": "CT-HOR-001", "categoria": "aviso_nao_renovacao",
                    }}},
                    {"toolUse": {"toolUseId": "busca", "name": "buscar_nos_documentos", "input": {
                        "contrato": "CT-HOR-001", "consulta": "prazo público",
                    }}},
                ]
            else:
                content = [{"text": answer}]
            return {"output": {"message": {"role": "assistant", "content": content}}}

    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: BedrockStub())
    response = client.post("/api/agent/ask", json={"question": "Qual é o aviso?"})
    assert response.status_code == 200
    result = response.json()
    rule, search = [call["result"] for call in result["trace"]]
    assert rule["evidence"][0]["id"] == evidence_id
    assert not rule["evidence"][0]["quote_verified"]
    search_evidence = search["resultados"][0]["evidence"]
    assert search_evidence["id"] == evidence_id
    assert search_evidence["quote_verified"]
    assert result["citations"] == [search_evidence]
    assert result["verificacao"]["status"] == "verificada"
