from datetime import date
import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import extraction
from backend.app.db import Base
from backend.app.models import (
    AmendmentLink,
    Company,
    Contract,
    Document,
    DocumentExtraction,
    DocumentFact,
    Supplier,
    User,
)


def test_extraction_persists_pt_br_metadata_verifies_quotes_and_uses_cache(
    monkeypatch, tmp_path
):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        company = Company(name="Aurora", cnpj="00.000.001/0001-91")
        supplier = Supplier(name="Alfa Logística")
        session.add_all([company, supplier])
        session.flush()
        user = User(
            email="advogado@example.test", name="Advogada", role="advogado",
            password_hash="irrelevante",
        )
        session.add(user)
        session.flush()
        contract = Contract(
            company_id=company.id, supplier_id=supplier.id,
            code="CT-AUR-001", title="Contrato",
        )
        session.add(contract)
        session.flush()
        document = Document(
            contract_id=contract.id, company_id=company.id, kind="aditivo",
            title="Aditivo 2", formal_status="formalizado",
            effective_date=date(2024, 6, 1), sha256="a" * 64,
            storage_key="aditivo.pdf", filename="aditivo.pdf", uploaded_by=user.id,
        )
        session.add(document)
        session.flush()

        extracted = {
            "documento": {
                "tipo": "aditivo",
                "numero_aditivo": 2,
                "contrato_referenciado": "CT-AUR-001",
                "data_vigencia": "2024-06-01",
                "formalizado": False,
                "clausulas_alteradas": ["Cláusula 9"],
            },
            "fatos": [{
                "categoria": "aviso_nao_renovacao",
                "valor": {
                    "dias": 60, "unidade": "corridos",
                    "marco": "antes do término", "remete_a": None,
                },
                "trecho": "Aviso prévio de sessenta dias",
                "pagina": 1,
                "clausula": "Cláusula 9",
            }],
            "documentos_referenciados": ["Aditivo nº 2"],
        }
        calls = []

        def fake_extractor(chunks):
            calls.append(chunks)
            return extracted, {"inputTokens": 10, "outputTokens": 20}

        monkeypatch.setattr(extraction, "_call_extractor", fake_extractor)
        page = "Cláusula 9. Aviso prévio de sessenta dias."
        assert extraction.extract_and_save(session, document, [page]) == (
            extraction.MODEL_ID, {"inputTokens": 10, "outputTokens": 20}
        )
        session.flush()

        assert document.documents_referenced == ["Aditivo nº 2"]
        assert document.changed_clauses_json == ["Cláusula 9"]
        assert document.extraction_warning
        fact = session.query(DocumentFact).filter_by(document_id=document.id).one()
        assert fact.value_json["dias"] == 60
        assert fact.quote_verified is True
        link = session.query(AmendmentLink).filter_by(document_id=document.id).one()
        assert link.target_contract_code == "CT-AUR-001"
        assert link.amendment_number == 2
        assert link.categories_changed == ["aviso_nao_renovacao"]

        session.query(DocumentExtraction).delete()
        fixture = {
            "sha256": document.sha256,
            "prompt_version": extraction.PROMPT_VERSION,
            "model_id": "fixture-sonnet",
            "raw_json": extracted,
        }
        (tmp_path / f"{document.sha256}.json").write_text(
            json.dumps(fixture, ensure_ascii=False), encoding="utf-8"
        )
        monkeypatch.setattr(extraction, "SEED_CACHE_DIR", tmp_path)
        assert extraction.extract_and_save(session, document, [page]) == (
            "fixture-sonnet", {}
        )
        session.flush()
        assert session.query(DocumentExtraction).filter_by(sha256="a" * 64).one().model_id == (
            "fixture-sonnet"
        )

        extraction.extract_and_save(session, document, [page])
        assert len(calls) == 1
        assert session.query(DocumentExtraction).filter_by(sha256="a" * 64).count() == 1
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
