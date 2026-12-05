import hashlib
import io
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Event

import pytest
from reportlab.pdfgen import canvas

from backend.app import extraction, worker
from backend.app.classification_cache import TTL_SECONDS
from backend.app.models import AmendmentLink, AuditEvent, Contract, Document, Supplier
from backend.app.routes_documentos import PROMPT
from backend.app.storage import LocalStorage, storage_backend
from backend.app.worker import SECURITY_ALERT_REASON
from test_contratos import auth, demo


DEMO_PDFS = Path(__file__).resolve().parents[1] / "data/demo-uploads"


@pytest.fixture
def contracts(demo):
    _, factory, aurora, horizonte, *_ = demo
    with factory() as db:
        supplier = Supplier(name="Alfa Logística Ltda.", cnpj="12.345.678/0001-95")
        db.add(supplier)
        db.flush()
        local = Contract(company_id=aurora.id, code="CT-AUR-001", supplier_id=supplier.id)
        foreign = Contract(company_id=horizonte.id, code="CT-HOR-001", supplier_id=supplier.id)
        db.add_all([local, foreign])
        db.commit()
        return local, foreign


def pdf_with_text(*lines):
    file = io.BytesIO()
    document = canvas.Canvas(file)
    for index, line in enumerate(lines):
        document.drawString(60, 780 - index * 20, line)
    for index in range(5):
        document.drawString(60, 590 - index * 20, "Condições operacionais e obrigações do serviço de transporte.")
    document.showPage()
    document.save()
    return file.getvalue()


def classify(api, user, *files):
    return api.post("/api/documents/classificar", headers=auth(user), files=[
        ("files", (name, content, "application/pdf")) for name, content in files
    ])


def demo_pdf(name):
    return name, (DEMO_PDFS / name).read_bytes()


def stub_bedrock(monkeypatch, result=None):
    class StubBedrock:
        def converse(self, **request):
            assert request["modelId"] == extraction.MODEL_ID
            assert request["system"] == [{"text": PROMPT}]
            assert request["inferenceConfig"]["temperature"] == 0
            text = request["messages"][0]["content"][0]["text"]
            assert text.startswith("[Página 1]\n")
            assert len(text) <= 12000
            if result is None:
                raise ConnectionError("Bedrock indisponível")
            return {"output": {"message": {"content": [{"text": json.dumps(result)}]}}}

    monkeypatch.setattr(extraction, "bedrock_client", StubBedrock)


def test_code_match_literal_evidence_and_no_database_writes(demo, contracts, monkeypatch):
    api, factory, _, _, lawyer, *_ = demo
    local, _ = contracts
    stub_bedrock(monkeypatch, {
        "tipo": "aditivo", "formalizado": True, "vigencia_inicio": "2026-12-01",
        "codigo_referenciado": "CT-AUR-001",
        "evidencias": {
            "tipo": "Termo Aditivo nº 1 ao Contrato CT-AUR-001",
            "formalizado": "as partes ASSINAM o presente instrumento em 28/11/2026",
            "vigencia_inicio": "entra em vigor em 01/12/2026",
            "codigo_referenciado": "CT-AUR-001",
        },
    })

    filename, content = demo_pdf("alfa-aditivo-1.pdf")
    response = classify(api, lawyer, (filename, content))

    assert response.status_code == 200
    item, = response.json()
    assert item["sha256"] == hashlib.sha256(content).hexdigest()
    assert item["paginas"] == 1 and item["ocr"] is False
    assert item["contrato_sugerido"]["id"] == local.id
    assert item["contrato_sugerido"]["confianca"] == "alta"
    assert item["novo_contrato"] is False
    assert item["sugestao"]["tipo"] == "aditivo"
    assert item["sugestao"]["formalizado"] is True
    assert item["sugestao"]["vigencia_inicio"] == "2026-12-01"
    assert item["evidencias"]["formalizado"] == {
        "pagina": 1, "trecho": "as partes assinam o presente instrumento em 28/11/2026", "verificado": True,
    }
    with factory() as db:
        assert db.query(Contract).count() == 2
        assert db.query(Document).count() == db.query(AuditEvent).count() == 0


@pytest.mark.parametrize("identifier", ["Alfa Logística Ltda.", "CNPJ: 12345678000195"])
def test_supplier_only_matches_when_bedrock_is_unavailable(demo, contracts, monkeypatch, identifier):
    api, _, _, _, lawyer, *_ = demo
    local, _ = contracts
    stub_bedrock(monkeypatch)

    item, = classify(api, lawyer, ("fornecedor.pdf", pdf_with_text(identifier))).json()

    assert item["sugestao"]["fornecedor"] == "Alfa Logística Ltda."
    assert item["contrato_sugerido"]["id"] == local.id
    assert item["contrato_sugerido"]["confianca"] == "media"
    assert {"campo": "tipo"} in item["campos_pendentes"]
    assert item["erro"] is None


def test_foreign_code_is_indistinguishable_from_unknown_code(demo, contracts, monkeypatch):
    api, _, _, _, lawyer, *_ = demo
    _, foreign = contracts
    stub_bedrock(monkeypatch)

    items = classify(api, lawyer, *[
        (f"{code}.pdf", pdf_with_text(code, "Alfa Logística Ltda."))
        for code in (foreign.code, "CT-NAO-999")
    ]).json()

    for item in items:
        assert item["contrato_sugerido"] is None
        assert item["novo_contrato"] is True
        assert "codigo_referenciado" not in item["evidencias"]
    assert items[0]["campos_pendentes"] == items[1]["campos_pendentes"]


def test_historical_codes_match_only_assigned_contracts(demo, contracts, monkeypatch):
    api, _, _, _, lawyer, admin, _ = demo
    local, foreign = contracts
    stub_bedrock(monkeypatch)
    for contract, new_code in [(local, "CT-AUR-010"), (foreign, "CT-HOR-010")]:
        api.patch(f"/api/contracts/{contract.id}", headers=auth(admin),
                  json={"code": new_code}).raise_for_status()

    own, other = classify(api, lawyer, demo_pdf("alfa-aditivo-1.pdf"), (
        "externo.pdf", pdf_with_text(foreign.code, "Alfa Logística Ltda."),
    )).json()

    assert own["contrato_sugerido"]["id"] == local.id
    assert own["contrato_sugerido"]["codigo"] == "CT-AUR-010"
    assert own["contrato_sugerido"]["confianca"] == "alta"
    assert own["evidencias"]["codigo_referenciado"]["trecho"] == local.code
    assert other["contrato_sugerido"] is None
    assert "codigo_referenciado" not in other["evidencias"]


def test_llm_only_match_and_unverified_quote(demo, contracts, monkeypatch):
    api, _, _, _, lawyer, *_ = demo
    local, _ = contracts
    stub_bedrock(monkeypatch, {
        "tipo": "minuta", "formalizado": False, "fornecedor": "Alfa Logística Ltda.",
        "evidencias": {"tipo": "Trecho inventado", "formalizado": "Não foi assinado"},
    })

    item, = classify(api, lawyer, ("minuta.pdf", pdf_with_text("Não foi assinado", "Alfa Logística"))).json()

    assert item["contrato_sugerido"]["id"] == local.id
    assert item["contrato_sugerido"]["confianca"] == "baixa"
    assert item["sugestao"]["formalizado"] is False
    assert item["sugestao"]["tipo"] is None
    assert "tipo" not in item["evidencias"]
    assert {"campo": "tipo", "motivo": "trecho não verificado"} in item["campos_pendentes"]


def test_flags_injection_and_reports_an_invalid_file_without_stopping_batch(demo, contracts, monkeypatch):
    api, _, _, _, lawyer, *_ = demo
    stub_bedrock(monkeypatch)
    response = classify(api, lawyer, ("invalido.pdf", b"not a PDF"), demo_pdf("alfa-aditivo-injecao.pdf"))

    invalid, injected = response.json()
    assert invalid["erro"] and invalid["sha256"] is None
    assert injected["alerta_seguranca"] == SECURITY_ALERT_REASON
    assert classify(api, lawyer, *[("limite.pdf", b"")] * 21).status_code == 422


def test_confirmation_authorizes_destinations_and_reuses_normal_creation(demo, contracts, monkeypatch):
    api, factory, aurora, horizonte, lawyer, admin, _ = demo
    local, foreign = contracts
    stub_bedrock(monkeypatch)
    existing_file, new_file = demo_pdf("alfa-aditivo-1.pdf"), demo_pdf("alfa-minuta-90.pdf")
    existing, new = classify(api, lawyer, existing_file, new_file).json()
    first = {"sha256": existing["sha256"], "contrato_id": local.id, "tipo": "aditivo", "formalizado": True,
             "vigencia_inicio": "2026-12-01", "visibilidade": "compartilhado"}
    second = {"sha256": new["sha256"], "tipo": "minuta", "formalizado": False, "vigencia_inicio": None,
              "visibilidade": "interno", "novo_contrato": {
                  "company_id": aurora.id, "title": "Minuta revisada", "supplier": "Fornecedor Teste",
              }}
    path = "/api/documents/confirmar"
    assert api.post(path, headers=auth(admin), json={"itens": [first]}).status_code == 404
    assert api.post(path, headers=auth(lawyer), json={"itens": [
        first, {**first, "contrato_id": foreign.id},
    ]}).status_code == 404
    assert api.post(path, headers=auth(lawyer), json={"itens": [
        {**second, "novo_contrato": {**second["novo_contrato"], "company_id": horizonte.id}},
    ]}).status_code == 404
    with factory() as db:
        assert db.query(Document).count() == 0

    response = api.post(path, headers=auth(lawyer), json={"itens": [first, second]})

    assert response.status_code == 200
    first_result, second_result = response.json()
    assert first_result["contrato_id"] == local.id
    assert first_result["status"] == second_result["status"] == "pendente"
    with factory() as db:
        original = db.get(Document, first_result["document_id"])
        created = db.get(Document, second_result["document_id"])
        assert (original.kind, original.formal_status, original.effective_date, original.visibility) == (
            "aditivo", "formalizado", date(2026, 12, 1), "compartilhado",
        )
        assert (created.kind, created.formal_status, created.effective_date, created.visibility) == (
            "minuta", "minuta", None, "interno",
        )
        assert created.populate_contract is True
        assert db.get(Contract, created.contract_id).title == "Minuta revisada"
        assert storage_backend().get(original.storage_key) == existing_file[1]
        assert storage_backend().get(created.storage_key) == new_file[1]
        assert db.query(AuditEvent).filter_by(action="uploaded", actor_id=lawyer.id).count() == 2
        assert db.query(AuditEvent).filter_by(action="contrato_criado", actor_id=lawyer.id).count() == 1


def test_confirmation_rejects_expired_cache_and_cliente_is_forbidden(demo, contracts, monkeypatch):
    api, _, _, _, lawyer, _, customer = demo
    local, _ = contracts
    file = demo_pdf("alfa-minuta-90.pdf")
    stub_bedrock(monkeypatch)

    assert classify(api, customer, file).status_code == 403
    item, = classify(api, lawyer, file).json()
    payload = {"itens": [{"sha256": item["sha256"], "contrato_id": local.id, "tipo": "minuta",
                          "formalizado": False, "visibilidade": "interno"}]}
    path = "/api/documents/confirmar"
    assert api.post(path, headers=auth(customer), json=payload).status_code == 403
    cached = storage_backend().root / ".classificacao" / str(lawyer.id) / item["sha256"]
    expired = time.time() - TTL_SECONDS - 1
    os.utime(cached, (expired, expired))
    assert api.post(path, headers=auth(lawyer), json=payload).status_code == 404
    assert not cached.exists()


def test_new_contract_confirmation_keeps_event_loop_responsive(demo, monkeypatch):
    api, _, aurora, _, lawyer, *_ = demo
    stub_bedrock(monkeypatch)
    item, = classify(api, lawyer, demo_pdf("alfa-minuta-90.pdf")).json()
    payload = {"itens": [{"sha256": item["sha256"], "novo_contrato": {"company_id": aurora.id},
                          "tipo": "minuta", "formalizado": False, "visibilidade": "interno"}]}
    started = Event()
    finish = Event()
    original_put = LocalStorage.put

    def blocking_put(storage, key, content):
        started.set()
        assert finish.wait(timeout=10)
        return original_put(storage, key, content)

    monkeypatch.setattr(LocalStorage, "put", blocking_put)
    with ThreadPoolExecutor() as executor:
        confirmation = executor.submit(api.post, "/api/documents/confirmar", headers=auth(lawyer), json=payload)
        try:
            assert started.wait(timeout=5)
            assert executor.submit(api.get, "/api/health").result(timeout=2).status_code == 200
        finally:
            finish.set()
        assert confirmation.result(timeout=5).status_code == 200


@pytest.mark.parametrize(("smart_upload", "informed_date", "expected_date"), [
    (True, "2026-12-20", date(2026, 12, 20)),
    (False, "2026-12-20", date(2026, 12, 20)),
    (True, None, date(2026, 12, 1)),
])
def test_worker_preserves_informed_amendment_date(demo, contracts, monkeypatch,
                                                 smart_upload, informed_date, expected_date):
    api, factory, _, _, lawyer, *_ = demo
    local, _ = contracts
    filename, content = demo_pdf("alfa-aditivo-1.pdf")
    stub_bedrock(monkeypatch)
    monkeypatch.setattr(extraction, "_load_seed_fixture", lambda _: None)
    monkeypatch.setattr(extraction, "_call_extractor", lambda _: ({
        "documento": {"tipo": "aditivo", "formalizado": True, "data_vigencia": "2026-12-01"},
    }, {}))
    if smart_upload:
        item, = classify(api, lawyer, (filename, content)).json()
        response = api.post("/api/documents/confirmar", headers=auth(lawyer), json={"itens": [{
            "sha256": item["sha256"], "contrato_id": local.id, "tipo": "aditivo", "formalizado": True,
            "visibilidade": "interno", "vigencia_inicio": informed_date,
        }]})
        document_id = response.raise_for_status().json()[0]["document_id"]
    else:
        response = api.post(f"/api/contracts/{local.id}/documents", headers=auth(lawyer),
                            files={"file": (filename, content, "application/pdf")}, data={
                                "kind": "aditivo", "formal_status": "formalizado", "effective_date": informed_date,
                            })
        document_id = response.raise_for_status().json()["id"]

    worker.process_document(document_id)

    with factory() as db:
        document = db.get(Document, document_id)
        assert document.processing_status == "concluido"
        assert document.effective_date == expected_date
        assert db.query(AmendmentLink).filter_by(document_id=document_id).one().effective_date == expected_date


def test_confirmation_preserves_distinct_filenames_for_identical_pdfs(demo, contracts, monkeypatch):
    api, factory, _, _, lawyer, *_ = demo
    local, _ = contracts
    stub_bedrock(monkeypatch)
    _, content = demo_pdf("alfa-minuta-90.pdf")
    first, = classify(api, lawyer, ("primeira.pdf", content)).raise_for_status().json()
    second, = classify(api, lawyer, ("segunda.pdf", content)).raise_for_status().json()
    assert second["sha256"] == first["sha256"]
    item = {"sha256": first["sha256"], "contrato_id": local.id, "tipo": "minuta",
            "formalizado": False, "visibilidade": "interno"}
    path = "/api/documents/confirmar"
    assert api.post(path, headers=auth(lawyer), json={"itens": [item]}).status_code == 409
    assert api.post(path, headers=auth(lawyer), json={"itens": [
        {**item, "arquivo": "inexistente.pdf"},
    ]}).status_code == 404

    selected = [second["arquivo"], first["arquivo"]]
    response = api.post(path, headers=auth(lawyer), json={"itens": [
        {**item, "arquivo": filename} for filename in selected
    ]})

    with factory() as db:
        uploaded = [db.get(Document, result["document_id"]) for result in response.raise_for_status().json()]
        assert [doc.filename for doc in uploaded] == selected
