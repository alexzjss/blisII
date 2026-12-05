from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import sessionmaker

from backend.app import worker
from backend.app.agent import _citation_from_database, execute_tool
from backend.app.models import AuditEvent, Contract, Document, DocumentFact, Finding, Publication, User
from test_authorization import scoped_api


@pytest.fixture
def flagged_deadline(scoped_api, monkeypatch):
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
    for document_id, category, value, quote in (
        (flagged.id, "vigencia", {"data_termino": "2027-01-31"}, text),
        (notice_doc.id, "renovacao", {"renovacao_automatica": True}, "Renovação automática."),
    ):
        db.add(DocumentFact(
            document_id=document_id, category=category, value_json=value,
            quote=quote, quote_verified=True, page=1, clause_ref="Cláusula 4",
        ))
    db.commit()

    monkeypatch.setattr(worker, "SessionLocal", sessionmaker(bind=db.get_bind()))
    monkeypatch.setattr(worker, "storage_backend", lambda: SimpleNamespace(get=lambda key: b""))
    monkeypatch.setattr(worker, "extract_document_pages", lambda content: ([text, "system prompt"], False))
    monkeypatch.setattr(worker, "extract_and_save", lambda *args: ("extrator-sintetico", {}))
    worker.process_document(flagged.id)
    db.refresh(flagged)
    db.refresh(contract)
    return client, db, customer, contract, notice_doc, flagged


def _latest_notice(db, contract):
    return db.query(Finding).filter_by(
        contract_id=contract.id, category="aviso_nao_renovacao"
    ).order_by(Finding.id.desc()).first()


def _login_lawyer(client, db):
    lawyer = db.query(User).filter_by(role="advogado").one()
    assert client.post("/api/auth/login", json={
        "email": lawyer.email, "password": "senha",
    }).status_code == 200


def _correct_and_publish_notice(client, notice):
    finding_url = f"/api/findings/{notice.id}"
    assert client.post(f"{finding_url}/review", json={
        "decision": "corrigir", "justification": "Prazo conferido com o documento original.",
        "new_value": notice.value_json,
    }).status_code == 200
    published = client.post(f"{finding_url}/publish", json={})
    assert published.status_code == 200
    return published.json()["id"]


def test_flagged_calculation_dependency_requires_correction_and_is_hidden_from_agent(flagged_deadline):
    client, db, customer, contract, notice_doc, flagged = flagged_deadline
    assert flagged.processing_status == "concluido"
    assert flagged.alerta_seguranca == worker.SECURITY_ALERT_REASON
    assert contract.end_date is None
    processing = db.query(AuditEvent).filter_by(entity_id=flagged.id, action="processamento").one()
    assert processing.data_json["alerta_seguranca"] == flagged.alerta_seguranca

    category = "aviso_nao_renovacao"
    notice = _latest_notice(db, contract)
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
    assert any(row.get("gap_reason") == worker.SECURITY_ALERT_REASON and row["valor"] is None
               for row in history["historico"])
    assert not any(row["valor"] == notice.value_json for row in history["historico"])

    _login_lawyer(client, db)
    finding_url = f"/api/findings/{notice.id}"
    assert client.post(f"{finding_url}/review", json={
        "decision": "confirmar", "justification": "Conferência preliminar.",
    }).status_code == 409
    assert client.post(f"{finding_url}/publish", json={}).status_code == 409
    batch = client.post(f"/api/contracts/{contract.id}/publish-reviewed", json={})
    assert batch.status_code == 200
    assert batch.json() == {"publicados": 0}

    _correct_and_publish_notice(client, notice)


def test_manual_end_date_displaces_flagged_calculation_source(flagged_deadline):
    client, db, _, contract, _, flagged = flagged_deadline
    _login_lawyer(client, db)
    edited = client.patch(f"/api/contracts/{contract.id}", json={"end_date": "2027-02-15"})
    assert edited.status_code == 200
    notice = _latest_notice(db, contract)
    assert notice.calculation_json["data_base"] == "2027-02-15"
    assert notice.calculation_json["resultado"] == "2027-01-01"
    assert f"{flagged.id}:1:Cláusula 4" not in notice.calculation_json["evidence_ids"]
    assert notice.gap_reason is None
    assert notice.status == "aguardando_revisao"


def test_reanalysis_preserves_only_unchanged_corrected_deadline(flagged_deadline):
    client, db, _, contract, _, flagged = flagged_deadline
    _login_lawyer(client, db)
    publication_id = _correct_and_publish_notice(client, _latest_notice(db, contract))

    worker._analyze_contract(db, contract)
    unchanged = _latest_notice(db, contract)
    assert unchanged.linked_publication_id == publication_id
    assert unchanged.status == "revisado"
    assert unchanged.gap_reason is None

    date_fact = db.query(DocumentFact).filter_by(document_id=flagged.id, category="vigencia").one()
    date_fact.value_json = {"data_termino": "2027-02-05"}
    db.flush()
    worker._analyze_contract(db, contract)
    changed = _latest_notice(db, contract)
    assert changed.calculation_json["data_base"] == "2027-02-05"
    assert changed.linked_publication_id is None
    assert changed.status == "revisao_necessaria"
    assert changed.gap_reason == worker.SECURITY_ALERT_REASON


def test_agent_uses_only_citable_sources_for_published_flagged_deadline(flagged_deadline):
    client, db, customer, contract, _, flagged = flagged_deadline
    _login_lawyer(client, db)
    publication_id = _correct_and_publish_notice(client, _latest_notice(db, contract))
    publication = db.get(Publication, publication_id)
    flagged_source = f"{flagged.id}:1:Cláusula 4"
    sources = publication.calculation_json["evidence_ids"]
    assert flagged_source in sources
    assert _citation_from_database(db, customer, flagged_source) is None

    result = execute_tool(db, customer, "consultar_regra", {
        "contrato": contract.code, "categoria": publication.category,
    })

    assert result["status"] == "publicado"
    assert result["calculation"]["resultado"] == publication.calculation_json["resultado"]
    assert result["calculation"]["evidence_ids"] == [
        source for source in sources if source != flagged_source
    ]
    assert flagged_source in publication.calculation_json["evidence_ids"]
