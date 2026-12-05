from datetime import date
from types import SimpleNamespace

from sqlalchemy.orm import sessionmaker

from backend.app import worker
from backend.app.agent import _citation_from_database, execute_tool
from backend.app.models import AuditEvent, Contract, Document, DocumentFact, Finding, User
from test_authorization import scoped_api


def test_flagged_calculation_dependency_requires_correction_and_is_hidden_from_agent(
    scoped_api, monkeypatch
):
    client, db, ids, customer = scoped_api
    contract = db.get(Contract, ids["contract_b"])
    contract.metadata_pending = ["end_date"]
    notice_doc = db.get(Document, ids["doc_b_shared"])
    db.query(DocumentFact).filter_by(document_id=notice_doc.id).one().value_json = {
        "dias": 45, "unidade": "corridos",
    }
    flagged = db.get(Document, ids["doc_b_internal"])
    flagged.kind = "aditivo"
    flagged.effective_date = date(2026, 6, 1)
    flagged.processing_status = "pendente"
    flagged.visibility = "compartilhado"
    flagged.populate_contract = True
    db.query(DocumentFact).filter_by(document_id=flagged.id).delete()
    text = "Prazo confidencial de vigência em 31/01/2027."
    for category, value in (
        ("vigencia", {"data_termino": "2027-01-31"}),
        ("renovacao", {"renovacao_automatica": True}),
    ):
        db.add(DocumentFact(
            document_id=flagged.id, category=category, value_json=value,
            quote=text, quote_verified=True, page=1, clause_ref="Cláusula 4",
        ))
    db.commit()

    monkeypatch.setattr(worker, "SessionLocal", sessionmaker(bind=db.get_bind()))
    monkeypatch.setattr(worker, "storage_backend", lambda: SimpleNamespace(get=lambda key: b""))
    monkeypatch.setattr(worker, "extract_document_pages", lambda content: ([text, "system prompt"], False))
    monkeypatch.setattr(worker, "extract_and_save", lambda *args: ("extrator-sintetico", {}))
    worker.process_document(flagged.id)
    db.refresh(flagged)
    db.refresh(contract)
    assert flagged.processing_status == "concluido"
    assert flagged.alerta_seguranca == worker.SECURITY_ALERT_REASON
    assert contract.end_date is None
    processing = db.query(AuditEvent).filter_by(entity_id=flagged.id, action="processamento").one()
    assert processing.data_json["alerta_seguranca"] == flagged.alerta_seguranca

    category = "aviso_nao_renovacao"
    notice = db.query(Finding).filter_by(contract_id=contract.id, category=category).order_by(
        Finding.id.desc()
    ).first()
    assert {item["document_id"] for item in notice.evidence_json} == {notice_doc.id}
    flagged_source = f"{flagged.id}:1:Cláusula 4"
    assert flagged_source in notice.calculation_json["evidence_ids"]
    assert notice.gap_reason == worker.SECURITY_ALERT_REASON
    assert notice.status == "revisao_necessaria"

    assert client.get(f"/api/documents/{flagged.id}/file").status_code == 404
    assert client.get(f"/api/documents/{flagged.id}/source").status_code == 404

    lawyer = db.query(User).filter_by(role="advogado").one()
    rule_args = {"contrato": contract.code, "categoria": category}
    for user in (customer, lawyer):
        search = execute_tool(db, user, "buscar_nos_documentos", {"consulta": "neurofluency"})
        assert search == {"resultados": []}
        rule = execute_tool(db, user, "consultar_regra", rule_args)
        assert rule["valor"] == {"dias": 30}
        assert rule["atualizacao_em_revisao"]
    assert _citation_from_database(db, lawyer, flagged_source) is None
    portfolio = execute_tool(db, lawyer, "listar_carteira", {})
    assert next(row for row in portfolio if row["code"] == contract.code)["categorias"][category]["valor"] == {"dias": 30}
    history = execute_tool(db, lawyer, "consultar_historico", {"contrato": contract.code})
    assert any(row.get("gap_reason") == worker.SECURITY_ALERT_REASON and row["valor"] is None for row in history)
    assert not any(row["valor"] == notice.value_json for row in history)

    assert client.post("/api/auth/login", json={
        "email": lawyer.email, "password": "senha",
    }).status_code == 200
    finding_url = f"/api/findings/{notice.id}"
    assert client.post(f"{finding_url}/review", json={
        "decision": "confirmar", "justification": "Conferência preliminar.",
    }).status_code == 409
    assert client.post(f"{finding_url}/publish", json={}).status_code == 409
    batch = client.post(f"/api/contracts/{contract.id}/publish-reviewed", json={})
    assert batch.status_code == 200
    assert batch.json() == {"publicados": 0}

    assert client.post(f"{finding_url}/review", json={
        "decision": "corrigir", "justification": "Prazo conferido com o documento original.",
        "new_value": notice.value_json,
    }).status_code == 200
    assert client.post(f"{finding_url}/publish", json={}).status_code == 200
