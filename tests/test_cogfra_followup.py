from io import BytesIO
from types import SimpleNamespace

import pytest
from pypdf import PdfWriter

from backend.app import main
from backend.app.models import Document, Publication
from backend.app.resolver import resolve
from test_authorization import scoped_api
from test_resolver import base_facts, contract, doc


@pytest.mark.parametrize("endpoint", ["source", "file"])
def test_client_source_requires_publication_even_when_document_is_shared(scoped_api, monkeypatch, endpoint):
    client, db, ids, _ = scoped_api
    buffer = BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(width=200, height=200)
    pdf.write(buffer)
    monkeypatch.setattr(main, "storage_backend", lambda: SimpleNamespace(get=lambda key: buffer.getvalue()))

    unpublished = db.get(Document, ids["doc_b_internal"])
    unpublished.visibility = "compartilhado"
    publication = db.query(Publication).filter_by(contract_id=ids["contract_b"]).one()
    publication.status = "historico"
    db.commit()

    assert client.get(f"/api/documents/{unpublished.id}/{endpoint}").status_code == 404
    assert client.get(f"/api/documents/{ids['doc_b_shared']}/{endpoint}").status_code == 200


@pytest.mark.parametrize("status", ["não assinado", "pendente", None])
def test_unformalized_base_does_not_supply_contract_rules(status):
    base = doc("base", "contrato", formal_status=status)
    notice = resolve(contract(), [base], base_facts(), [])["aviso_nao_renovacao"]
    assert notice.value is None
    assert notice.evidence == []
    assert notice.status == "revisao_necessaria"
    assert notice.ignored[0]["document_id"] == "base"
