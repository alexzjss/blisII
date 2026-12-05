import io
from datetime import date

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend.app.agent import execute_tool
from backend.app.contract_metadata import populate_metadata
from backend.app.models import (
    AlertConfig, AnalysisRun, AuditEvent, Company, Contract, DateOverride, Document, DocumentFact, Finding, User,
)
from test_admin import login, seeded_api


def _ids(factory):
    with factory() as db:
        aurora = db.query(Contract).filter_by(code="CT-AUR-001").one()
        horizonte = db.query(Company).filter(Company.name.like("%Horizonte%")).one()
        return aurora.id, aurora.company_id, horizonte.id


def _payload(valor="2026-12-25", campo="data_limite_aviso"):
    return {"campo": campo, "valor": valor, "justificativa": "Prazo acordado pelo escritório para a demonstração."}


def _config(company_id=None, **changes):
    return {"empresa_id": company_id, "antecedencias": [7, 30, 0],
            "categorias": ["aviso_nao_renovacao"], "canais": ["app", "email_simulado"], "ativo": True, **changes}


def _deadline(client, contract_id):
    items = client.get("/api/prazos?horizonte=3650").json()["itens"]
    return next(item for item in items if item["contract_id"] == contract_id)


def test_date_override_visibility_replacement_revocation_and_agent(seeded_api):
    app, factory = seeded_api
    contract_id, _, _ = _ids(factory)
    path = f"/api/contracts/{contract_id}/datas-manuais"
    ics_path = f"/api/contracts/{contract_id}/prazos.ics"
    with TestClient(app) as lawyer, TestClient(app) as aurora, TestClient(app) as horizonte:
        assert login(lawyer, "helena@klauz.demo").status_code == 200
        assert login(aurora, "compras@aurora.demo").status_code == 200
        assert login(horizonte, "juridico@horizonte.demo").status_code == 200
        assert horizonte.get(path).status_code == 404
        assert horizonte.post(path, json=_payload()).status_code == 404
        assert aurora.post(path, json=_payload()).status_code == 403
        assert lawyer.post(path, json={**_payload(), "justificativa": "  curta  "}).status_code == 422
        assert lawyer.post(path, json=_payload("2026-02-30")).status_code == 422
        original = _deadline(aurora, contract_id)
        assert original["origem"] == "calculada"

        first = lawyer.post(path, json=_payload("2026-12-15"))
        assert first.status_code == 201
        second = lawyer.post(path, json=_payload())
        assert second.status_code == 201 and second.json()["revogado_em"] is None
        assert aurora.delete(f"/api/datas-manuais/{second.json()['id']}").status_code == 403
        history = aurora.get(path).json()
        assert [record["id"] for record in history] == [second.json()["id"], first.json()["id"]]
        assert history[1]["revogado_em"] is not None
        manual = _deadline(aurora, contract_id)
        assert (manual["origem"], manual["autor"], manual["data_limite"]) == ("manual", "Dra. Helena Prado", "2026-12-25")
        assert manual["justificativa"] == _payload()["justificativa"]
        assert "DTSTART;VALUE=DATE:20261225" in aurora.get(ics_path).text
        portfolio = aurora.get(f"/api/companies/{manual['empresa_id']}/contracts").json()
        entry = next(row for row in portfolio if row["id"] == contract_id)
        assert (entry["deadline"], entry["deadline_origem"]) == ("2026-12-25", "manual")
        assert entry["rules"]["aviso_nao_renovacao"]["calculation"] is None
        report = aurora.get(f"/api/contracts/{contract_id}/relatorio.pdf")
        pdf_text = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(report.content)).pages)
        assert "2026-12-25 (manual)" in pdf_text and "Ajuste manual por Dra. Helena Prado" in pdf_text
        assert f"= {original['data_limite']}" not in pdf_text
        with factory() as db:
            user = db.query(User).filter_by(email="compras@aurora.demo").one()
            result = execute_tool(db, user, "consultar_regra", {"contrato": "CT-AUR-001", "categoria": "aviso_nao_renovacao"})
            assert result["ajuste_manual"] == [
                {key: second.json()[key] for key in ("campo", "valor", "justificativa", "autor", "data")}
            ]
            assert result["calculation"] is None
        assert lawyer.delete(f"/api/datas-manuais/{second.json()['id']}").status_code == 204
        assert _deadline(aurora, contract_id) == original
        assert f"DTSTART;VALUE=DATE:{original['data_limite'].replace('-', '')}" in aurora.get(ics_path).text


def test_agent_includes_only_manual_dates_relevant_to_each_rule(seeded_api):
    app, factory = seeded_api
    contract_id, _, _ = _ids(factory)
    path = f"/api/contracts/{contract_id}/datas-manuais"

    def rules():
        with factory() as db:
            user = db.query(User).filter_by(email="compras@aurora.demo").one()
            return {
                category: execute_tool(db, user, "consultar_regra", {"contrato": "CT-AUR-001", "categoria": category})
                for category in ("vigencia", "aviso_nao_renovacao", "renovacao", "rescisao", "limitacao_responsabilidade")
            }

    with TestClient(app) as lawyer:
        assert login(lawyer, "helena@klauz.demo").status_code == 200
        assert lawyer.post(path, json=_payload("2026-04-02", "inicio_vigencia")).status_code == 201
        actual = rules()
        assert [item["campo"] for item in actual.pop("vigencia")["ajuste_manual"]] == ["inicio_vigencia"]
        assert all("ajuste_manual" not in rule for rule in actual.values())

        assert lawyer.post(path, json=_payload()).status_code == 201
        assert lawyer.post(path, json=_payload("2027-04-30", "termino_vigencia")).status_code == 201
        actual = rules()
        assert {
            category: [item["campo"] for item in rule["ajuste_manual"]]
            for category, rule in actual.items() if "ajuste_manual" in rule
        } == {
            "vigencia": ["inicio_vigencia", "termino_vigencia"],
            "aviso_nao_renovacao": ["data_limite_aviso"],
            "renovacao": ["termino_vigencia"],
        }
        notice = next(row for row in lawyer.get(path).json() if row["campo"] == "data_limite_aviso")
        assert lawyer.delete(f"/api/datas-manuais/{notice['id']}").status_code == 204
        assert [item["campo"] for item in rules()["aviso_nao_renovacao"]["ajuste_manual"]] == ["termino_vigencia"]


def test_end_date_override_uses_existing_recalculation_and_reset(seeded_api):
    app, factory = seeded_api
    contract_id, _, _ = _ids(factory)
    with factory() as db:
        base = db.get(Contract, contract_id).end_date
        previous_seq = db.query(AnalysisRun).filter_by(contract_id=contract_id).order_by(AnalysisRun.seq.desc()).first().seq
    with TestClient(app) as admin:
        assert login(admin, "admin@klauz.demo").status_code == 200
        path = f"/api/contracts/{contract_id}/datas-manuais"
        resp = admin.post(path, json=_payload("2027-08-05", "termino_vigencia"))
        assert resp.status_code == 201
        with factory() as db:
            contract = db.get(Contract, contract_id)
            latest = db.query(AnalysisRun).filter_by(contract_id=contract_id).order_by(AnalysisRun.seq.desc()).first()
            assert contract.end_date == date(2027, 8, 5) and "end_date" in contract.date_overrides
            assert latest.seq == previous_seq + 1
            finding = db.query(Finding).filter_by(run_id=latest.id, category="aviso_nao_renovacao").one()
            assert finding.calculation_json["data_base"] == "2027-08-05"
        replacement = admin.post(path, json=_payload("2027-09-10", "termino_vigencia"))
        assert admin.delete(f"/api/datas-manuais/{replacement.json()['id']}").status_code == 204
        with factory() as db:
            assert db.get(Contract, contract_id).end_date == base
            assert "end_date" not in db.get(Contract, contract_id).date_overrides
        assert admin.post(path, json=_payload("2027-07-01", "inicio_vigencia")).status_code == 201
            assert admin.put("/api/alertas/config", json=_config()).status_code == 200
            assert admin.post("/api/admin/reset-demo").status_code == 200
            with factory() as db:
                seeded_override = db.query(DateOverride).one()
                assert db.get(Contract, seeded_override.contract_id).code == "CT-AUR-002"
                assert db.query(AlertConfig).count() == 2
                assert db.get(Contract, contract_id).end_date == base


def test_revoke_restores_date_extracted_while_manual_override_was_active(seeded_api):
    app, factory = seeded_api
    _, company_id, _ = _ids(factory)
    with factory() as db:
        contract = Contract(company_id=company_id, code="CT-AUR-PENDENTE", metadata_pending=["end_date"])
        db.add(contract)
        db.commit()
        contract_id = contract.id
    with TestClient(app) as lawyer:
        lawyer_id = login(lawyer, "helena@klauz.demo").json()["id"]
        path = f"/api/contracts/{contract_id}/datas-manuais"
        manual = lawyer.post(path, json=_payload("2027-08-05", "termino_vigencia"))
        assert manual.status_code == 201
        with factory() as db:
            document = Document(
                contract_id=contract_id, company_id=company_id, kind="contrato", title="Contrato pendente",
                formal_status="formalizado", sha256="a" * 64, storage_key="demo.pdf", filename="demo.pdf",
                uploaded_by=lawyer_id, populate_contract=True, processing_status="concluido",
            )
            db.add(document)
            db.flush()
            db.add(DocumentFact(document_id=document.id, category="vigencia",
                                value_json={"data_termino": "2027-04-30"}, quote="Término em 30/04/2027.",
                                page=1, clause_ref="Cláusula 1", quote_verified=True))
            db.flush()
            contract = db.get(Contract, contract_id)
            populate_metadata(db, contract, document, [])
            assert contract.end_date == date(2027, 8, 5)
            db.commit()
        assert lawyer.delete(f"/api/datas-manuais/{manual.json()['id']}").status_code == 204
        with factory() as db:
            contract = db.get(Contract, contract_id)
            assert contract.end_date == date(2027, 4, 30)
            assert "end_date" not in (contract.metadata_pending or [])


@pytest.mark.parametrize("invalid", [[], [-1], [366], [7, 7], [True], ["7"], [1, 2, 3, 4, 5, 6, 7]])
def test_alert_config_rejects_invalid_thresholds(seeded_api, invalid):
    app, _ = seeded_api
    with TestClient(app) as client:
        assert login(client, "juridico@horizonte.demo").status_code == 200
        assert client.put("/api/alertas/config", json=_config(antecedencias=invalid)).status_code == 422


def test_alert_configs_precedence_simulation_ics_and_client_scope(seeded_api):
    app, factory = seeded_api
    contract_id, aurora_id, horizonte_id = _ids(factory)
    with TestClient(app) as lawyer, TestClient(app) as horizonte:
        assert login(lawyer, "helena@klauz.demo").status_code == 200
        assert login(horizonte, "juridico@horizonte.demo").status_code == 200
        assert horizonte.get(f"/api/alertas/config?empresa_id={aurora_id}").status_code == 404
        assert horizonte.put("/api/alertas/config", json=_config(aurora_id)).status_code == 404
        assert horizonte.put("/api/alertas/config", json=_config(categorias=["outra"])).status_code == 422
        assert horizonte.put("/api/alertas/config", json=_config(canais=["sms"])).status_code == 422
        config = f"/api/alertas/config?empresa_id={aurora_id}"
        assert lawyer.get(config).json()["antecedencias"] == [90, 60, 30, 7]
        assert lawyer.put("/api/alertas/config", json=_config(antecedencias=[7, 5])).status_code == 200
        assert lawyer.get(config).json()["origem"] == "usuario"
        assert lawyer.post(f"/api/contracts/{contract_id}/datas-manuais", json=_payload()).status_code == 201
        simular = "/api/prazos/alertas/simular"
        assert "CT-AUR-001" not in lawyer.post(simular).text

        put = lawyer.put("/api/alertas/config", json=_config(aurora_id))
        assert put.status_code == 200 and lawyer.get(config).json()["antecedencias"] == [30, 7, 0]
        assert lawyer.get(config).json()["origem"] == "empresa"
        selected = next(item for item in lawyer.post(simular).json()["enviados"] if item["contract_code"] == "CT-AUR-001")
        assert selected["antecedencia_aplicada"] == 30 and selected["origem"] == "manual"
        ics_path = f"/api/contracts/{contract_id}/prazos.ics"
        ics = lawyer.get(ics_path).text
        assert ics.count("BEGIN:VALARM") == 3
        assert [line for line in ics.splitlines() if line.startswith("TRIGGER:")] == ["TRIGGER:-P30D", "TRIGGER:-P7D", "TRIGGER:-P0D"]
        assert lawyer.put("/api/alertas/config", json=_config(aurora_id, ativo=False)).status_code == 200
        assert "CT-AUR-001" not in lawyer.post(simular).text
        assert "BEGIN:VALARM" not in lawyer.get(ics_path).text
        assert lawyer.post(f"/api/contracts/{contract_id}/datas-manuais",
                           json=_payload("2027-01-04", "termino_vigencia")).status_code == 201
        assert lawyer.put("/api/alertas/config", json=_config(aurora_id, categorias=["termino_vigencia"])).status_code == 200
        items = [item for item in lawyer.post(simular).json()["enviados"] if item["contract_code"] == "CT-AUR-001"]
        assert {item["categoria"] for item in items} == {"termino_vigencia"}

        assert horizonte.put("/api/alertas/config", json=_config(horizonte_id, antecedencias=[365])).status_code == 200
        alerts = horizonte.get("/api/alertas").json()
        assert alerts and all(item["code"].startswith("CT-HOR-") and item["antecedencia_aplicada"] == 365 for item in alerts)
        assert horizonte.put("/api/alertas/config", json=_config(horizonte_id, canais=["email_simulado"])).status_code == 200
        assert horizonte.get("/api/alertas").json() == []
    with factory() as db:
        assert db.query(AuditEvent).filter_by(action="config_alertas_alterada").count() == 6
