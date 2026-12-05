import json

from fastapi.testclient import TestClient

from backend.app.models import (
    AgentTrace,
    AlertConfig,
    AuditEvent,
    Company,
    Contract,
    DateOverride,
    Document,
    NegotiationRecord,
    Publication,
    Question,
    User,
)
from backend.app.seed import reset_demo
from test_admin import login, seeded_api


def _counts(db):
    return {
        model.__tablename__: db.query(model).count()
        for model in (
            AgentTrace,
            AlertConfig,
            AuditEvent,
            DateOverride,
            NegotiationRecord,
            Question,
        )
    }


def test_demo_extras_are_seeded_idempotently_and_scoped(seeded_api):
    app, factory = seeded_api
    with factory() as db:
        aurora = db.query(Company).filter_by(name="Aurora Varejo S.A.").one()
        horizonte = db.query(Company).filter_by(name="Construtora Horizonte Ltda.").one()
        aurora_client = db.query(User).filter_by(email="compras@aurora.demo").one()
        horizonte_contract = db.query(Contract).filter_by(code="CT-HOR-001").one()
        helena = db.query(User).filter_by(email="helena@klauz.demo").one()

        for company, expected_statuses in (
            (aurora, ["aberta", "respondida", "respondida"]),
            (horizonte, ["aberta", "respondida"]),
        ):
            questions = db.query(Question).filter_by(company_id=company.id).all()
            assert sorted(question.status for question in questions) == expected_statuses
            for question in questions:
                if question.status != "respondida":
                    continue
                assert question.answer and "[[fonte:" in question.answer
                publications = db.query(Publication).filter_by(
                    contract_id=question.contract_id, status="publicado"
                ).all()
                published_evidence = {
                    item["id"]
                    for publication in publications
                    for item in publication.evidence_json or []
                    if item.get("id")
                }
                for evidence in question.evidence_json:
                    assert evidence["id"] in published_evidence
                    document = db.get(Document, evidence["document_id"])
                    assert document.contract_id == question.contract_id
                    assert document.company_id == question.company_id

        aurora_negotiations = (
            db.query(NegotiationRecord)
            .join(Contract, Contract.id == NegotiationRecord.contract_id)
            .filter(Contract.code.in_(("CT-AUR-002", "CT-AUR-003")))
            .all()
        )
        horizonte_negotiations = db.query(NegotiationRecord).filter_by(
            contract_id=horizonte_contract.id
        ).all()
        assert len(aurora_negotiations) == 4
        assert sum(row.visibility == "interno" for row in aurora_negotiations) == 1
        assert len(horizonte_negotiations) == 2
        assert {row.visibility for row in horizonte_negotiations} == {"interno", "compartilhado"}

        manual_date = db.query(DateOverride).filter_by(
            company_id=aurora.id, campo="data_limite_aviso", revoked_at=None
        ).one()
        assert db.get(Contract, manual_date.contract_id).code == "CT-AUR-002"
        assert manual_date.author_id == helena.id and len(manual_date.justificativa) >= 10
        assert not db.query(DateOverride).filter_by(
            contract_id=db.query(Contract).filter_by(code="CT-AUR-001").one().id
        ).first()

        assert db.query(AlertConfig).filter_by(
            user_id=helena.id, company_id=None
        ).one().antecedencias == [90, 60, 30, 7]
        assert db.query(AlertConfig).filter_by(
            user_id=aurora_client.id, company_id=aurora.id
        ).one().antecedencias == [60, 15]
        traces = db.query(AgentTrace).all()
        assert len(traces) == 2
        assert all(
            trace.scope_company_ids_json == [trace.company_id]
            and trace.tool_calls_json
            and "[[fonte:" in trace.answer
            for trace in traces
        )

        scoped_audits = [
            event for event in db.query(AuditEvent).all()
            if (event.data_json or {}).get("company_id") in (aurora.id, horizonte.id)
            and event.action in ("confirmar", "etapa", "exportacao", "login", "seed_published")
        ]
        assert sum((event.data_json or {}).get("company_id") == aurora.id for event in scoped_audits) == 5
        assert sum((event.data_json or {}).get("company_id") == horizonte.id for event in scoped_audits) == 3
        before = _counts(db)
        aurora_company_id = aurora.id
        horizonte_contract_id = horizonte_contract.id

    with TestClient(app) as client:
        assert login(client, "juridico@horizonte.demo").status_code == 200
        questions = client.get("/api/questions").json()
        assert len(questions) == 2
        assert all(row["contract_code"] == "CT-HOR-001" for row in questions)
        assert "CT-AUR" not in json.dumps(questions, ensure_ascii=False)
        assert "Aurora" not in json.dumps(questions, ensure_ascii=False)

        timeline_response = client.get(
            f"/api/contracts/{horizonte_contract_id}/linha-do-tempo"
        )
        assert timeline_response.status_code == 200
        timeline = timeline_response.json()
        assert any(row["tipo"] == "negociacao" for row in timeline["eventos"])
        assert any(row["tipo"] == "etapa" for row in timeline["eventos"])
        assert "CT-AUR" not in json.dumps(timeline, ensure_ascii=False)
        assert "Aurora" not in json.dumps(timeline, ensure_ascii=False)

        alerts = client.get("/api/alertas").json()
        assert all(row["code"].startswith("CT-HOR-") for row in alerts)
        assert "CT-AUR" not in json.dumps(alerts, ensure_ascii=False)
        assert client.get(f"/api/alertas/config?empresa_id={aurora_company_id}").status_code == 404
        assert client.get("/api/auditoria").status_code == 403

    with factory() as db:
        reset_demo(db)
    with factory() as db:
        assert _counts(db) == before
