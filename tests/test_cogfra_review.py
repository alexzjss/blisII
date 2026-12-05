import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.db import Base, get_db
from backend.app.main import create_app
from backend.app.models import (
    AnalysisRun,
    Company,
    Contract,
    Finding,
    LawyerAssignment,
    Supplier,
    User,
)
from backend.app.resolver import OCR_REVIEW_REASON
from backend.app.security import create_token


@pytest.fixture
def review_case(request):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db:
        company = Company(name="Empresa sintética", cnpj="00.000.001/0001-91")
        supplier = Supplier(name="Fornecedor sintético")
        lawyer = User(
            email="advogada@example.test", name="Advogada", role="advogado", password_hash="unused"
        )
        unassigned = User(
            email="outra@example.test", name="Outra advogada", role="advogado", password_hash="unused"
        )
        db.add_all([company, supplier, lawyer, unassigned])
        db.flush()
        db.add(LawyerAssignment(lawyer_id=lawyer.id, company_id=company.id))
        contract = Contract(
            company_id=company.id, supplier_id=supplier.id, code="CT-TESTE", title="Contrato sintético"
        )
        db.add(contract)
        db.flush()
        run = AnalysisRun(contract_id=contract.id, seq=1, status="concluido")
        db.add(run)
        db.flush()
        finding = Finding(
            contract_id=contract.id, run_id=run.id, category="aviso_nao_renovacao",
            value_json=getattr(request, "param", {"dias": 45, "unidade": "corridos"}),
            status="revisao_necessaria",
            gap_reason=OCR_REVIEW_REASON, calculation_json={
                "data_base": "2027-03-31", "antecedencia": 45, "unidade": "corridos",
                "resultado": "2027-02-14", "evidence_ids": [],
            },
        )
        db.add(finding)
        db.flush()
        contract_id, finding_id = contract.id, finding.id
        token = create_token(lawyer)
        unassigned_token = create_token(unassigned)
        db.commit()

    def override_db():
        with factory() as db:
            yield db

    app = create_app(start_worker=False, initialize_db=False)
    app.dependency_overrides[get_db] = override_db
    with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as client:
        yield client, contract_id, finding_id, unassigned_token
    engine.dispose()


def test_pending_review_preserves_mandatory_correction(review_case):
    client, _, finding_id, _ = review_case
    base_url = f"/api/findings/{finding_id}"
    pending = client.post(f"{base_url}/review", json={
        "decision": "manter_pendente", "justification": "Conferência do original pendente."
    })
    assert pending.status_code == 200
    assert pending.json()["status"] == "revisao_necessaria"
    assert client.get(base_url).json()["gap_reason"] == OCR_REVIEW_REASON


def test_publish_does_not_disclose_out_of_scope_finding(review_case):
    client, _, finding_id, unassigned_token = review_case
    response = client.post(
        f"/api/findings/{finding_id}/publish", json={},
        headers={"Authorization": f"Bearer {unassigned_token}"},
    )
    assert response.status_code == 404


@pytest.mark.parametrize(("days", "expected_deadline"), [(45, "2027-02-14"), (60, None)])
def test_review_never_publishes_deadline_calculated_from_replaced_value(
    review_case, days, expected_deadline
):
    client, contract_id, finding_id, _ = review_case
    review = client.post(f"/api/findings/{finding_id}/review", json={
        "decision": "corrigir", "justification": "Conferido com o original.",
        "new_value": {"dias": days, "unidade": "corridos"},
    })
    assert review.status_code == 200
    publication = client.post(f"/api/findings/{finding_id}/publish", json={})
    assert publication.status_code == 200
    assert client.get(f"/api/contracts/{contract_id}").json()["deadline"] == expected_deadline


@pytest.mark.parametrize(("review_case", "marker"), [
    ({"notice_days": "45", "unit": "corridos"}, ""),
    ({"notice_days": "45", "unit": "corridos", "reference": "antes do término"}, "antes do término"),
], indirect=["review_case"])
def test_ocr_review_preserves_deadline_for_equivalent_notice_inputs(review_case, marker):
    client, contract_id, finding_id, _ = review_case
    finding_url = f"/api/findings/{finding_id}"
    old_value = client.get(finding_url).json()["value"]
    correction = client.post(f"{finding_url}/review", json={
        "decision": "corrigir", "justification": "Conferido com o original.",
        "new_value": {**old_value, "dias": 45, "unidade": "corridos", "marco": marker},
    })
    assert correction.status_code == 200
    assert client.post(f"{finding_url}/publish", json={}).status_code == 200
    assert client.get(f"/api/contracts/{contract_id}").json()["deadline"] == "2027-02-14"
