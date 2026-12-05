from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app import worker
from backend.app.models import AuditEvent, DocumentFact
from test_recursos import _login, recursos_env


@pytest.mark.parametrize("status", ["concluido", "erro"])
def test_worker_processing_outcome_is_audited(recursos_env, monkeypatch, status):
    db = recursos_env["db"]
    document = recursos_env["doc_009_internal"]
    document.processing_status = "pendente"
    db.query(DocumentFact).filter_by(document_id=document.id).delete()
    db.commit()

    success = status == "concluido"
    alert = "Possível instrução maliciosa no documento"
    processing_time = datetime(2027, 1, 30, 12, 30, 45, 123456, tzinfo=timezone.utc)

    class ProcessingClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return processing_time.astimezone(tz) if tz else processing_time.replace(tzinfo=None)

    monkeypatch.setattr(worker, "datetime", ProcessingClock)
    monkeypatch.setattr(worker, "SessionLocal", sessionmaker(bind=db.get_bind(), autoflush=False))
    monkeypatch.setattr(
        worker, "storage_backend", lambda: SimpleNamespace(get=lambda key: b"PDF sintetico")
    )

    def read_pages(content):
        if not success:
            raise ValueError("PDF inválido para o teste")
        return ["Aviso prévio de 30 dias."], True

    def extract(session, doc, pages):
        doc.alerta_seguranca = alert
        session.add(DocumentFact(
            document_id=doc.id, category="aviso_nao_renovacao", value_json={"dias": 30},
            page=1, clause_ref="Cláusula 1", quote=pages[0], quote_verified=True,
        ))
        return "extrator-sintetico", {}

    monkeypatch.setattr(worker, "extract_document_pages", read_pages)
    monkeypatch.setattr(worker, "extract_and_save", extract)
    worker.process_document(document.id)
    db.refresh(document)
    assert document.processing_status == status

    event = db.query(AuditEvent).filter_by(
        entity="document", entity_id=document.id, action="processamento"
    ).one()
    assert event.actor_id is None
    assert event.created_at.replace(tzinfo=timezone.utc) == processing_time
    expected = {
        "contract_id": document.contract_id, "status": status, "facts": int(success), "ocr": success,
    }
    if success:
        expected["alerta_seguranca"] = alert
    assert event.data_json == expected

    with TestClient(recursos_env["app"]) as client:
        _login(client, "helena@klauz.demo")
        response = client.get(f"/api/auditoria?contract_id={document.contract_id}")
    assert response.status_code == 200
    row = next(entry for entry in response.json() if entry["id"] == f"audit-{event.id}")
    assert row["tipo"] == "processamento"
    assert row["detalhes"] == expected
    assert row["resumo"] == (
        f"Processou documento #{document.id} · 1 fato(s)"
        if success else f"Falha ao processar documento #{document.id}"
    )
