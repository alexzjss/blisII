from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from datetime import date, datetime, timezone

import pytest

from backend.app.models import (
    AgentTrace,
    AnalysisRun,
    AuditEvent,
    Contract,
    Document,
    Finding,
    NegotiationRecord,
    Publication,
    Supplier,
    User,
)
from backend.app import routes_exportacao
from backend.app.security import create_mcp_token
from backend.app.storage import storage_backend
from test_contratos import auth, demo


def _zip(response):
    assert response.status_code == 200, response.text
    return zipfile.ZipFile(io.BytesIO(response.content))


def _seed_export_data(demo):
    api, factory, aurora, horizonte, lawyer, admin, client_aurora = demo
    with factory() as db:
        supplier = Supplier(name="Fornecedor de Exportação")
        db.add(supplier)
        db.flush()
        active_aurora = Contract(
            company_id=aurora.id, supplier_id=supplier.id, code="CT-AUR-001",
            title="Contrato Aurora",
        )
        active_horizonte = Contract(
            company_id=horizonte.id, supplier_id=supplier.id, code="CT-HOR-001",
            title="Contrato Horizonte",
        )
        archived = Contract(
            company_id=aurora.id, supplier_id=supplier.id, code="CT-AUR-ARQ",
            title="Contrato arquivado",
            archived_at=datetime.now(timezone.utc),
        )
        db.add_all([active_aurora, active_horizonte, archived])
        horizonte_client = User(
            email="cliente@horizonte.test", name="Cliente Horizonte", role="cliente",
            password_hash="-", company_id=horizonte.id,
        )
        db.add(horizonte_client)
        db.flush()

        pdfs = {
            "aurora-shared.pdf": b"CT-AUR-001 Aurora shared PDF",
            "aurora-internal.pdf": b"CT-AUR-001 Aurora internal PDF",
            "aurora-alert.pdf": b"CT-AUR-001 Aurora flagged PDF",
            "aurora-archived.pdf": b"CT-AUR-001 Aurora archived PDF",
            "horizonte-shared.pdf": b"CT-HOR-001 Horizonte shared PDF",
        }
        docs = {}
        for filename, content in pdfs.items():
            contract = active_horizonte if filename.startswith("horizonte") else active_aurora
            visibility = "compartilhado" if "internal" not in filename else "interno"
            docs[filename] = Document(
                contract_id=contract.id,
                company_id=contract.company_id,
                kind="contrato",
                title=filename,
                formal_status="formalizado",
                sha256=hashlib.sha256(content).hexdigest(),
                storage_key=filename,
                filename=filename,
                pages=1,
                visibility=visibility,
                uploaded_by=client_aurora.id if contract == active_aurora else horizonte_client.id,
                processing_status="concluido",
                alerta_seguranca="instrução maliciosa" if "alert" in filename else None,
                archived_at=datetime.now(timezone.utc) if "archived" in filename else None,
            )
            db.add(docs[filename])
        db.flush()
        for filename, content in pdfs.items():
            storage_backend().put(filename, content)
        missing_doc = Document(
            contract_id=active_aurora.id, company_id=aurora.id, kind="aditivo",
            title="aurora-missing.pdf", formal_status="minuta", sha256="f" * 64,
            storage_key="missing-storage.pdf", filename="aurora-missing.pdf", pages=1,
            visibility="interno", uploaded_by=lawyer.id, processing_status="erro",
        )
        db.add(missing_doc)

        run = AnalysisRun(
            contract_id=active_aurora.id, seq=1, status="concluida",
            started_at=datetime.now(timezone.utc), finished_at=datetime.now(timezone.utc),
        )
        db.add(run)
        db.flush()
        finding = Finding(
            contract_id=active_aurora.id, run_id=run.id, category="rescisao",
            value_json={"prazo": 60}, status="aguardando_revisao",
            gap_reason="requer revisão do escritório",
            evidence_json=[{
                "id": f"{docs['aurora-internal.pdf'].id}:1:clausula",
                "document_id": docs["aurora-internal.pdf"].id,
                "quote": "Conteúdo interno",
            }],
        )
        db.add(finding)
        db.flush()
        db.add_all([
            Publication(
                contract_id=active_aurora.id, category="aviso_nao_renovacao",
                finding_id=finding.id, value_json={"dias": 30},
                evidence_json=[{
                    "id": f"{docs['aurora-shared.pdf'].id}:1:3.2",
                    "document_id": docs["aurora-shared.pdf"].id,
                    "quote": "Aviso de 30 dias",
                }],
                calculation_json={"resultado": "2027-01-01"},
                status="publicado", published_by=lawyer.id,
            ),
            Publication(
                contract_id=active_aurora.id, category="rescisao",
                finding_id=finding.id, value_json={"prazo": 60},
                evidence_json=[{
                    "id": f"{docs['aurora-alert.pdf'].id}:1:6.1",
                    "document_id": docs["aurora-alert.pdf"].id,
                    "quote": "Não compartilhado",
                }],
                status="historico", published_by=lawyer.id,
            ),
            Publication(
                contract_id=active_horizonte.id, category="aviso_nao_renovacao",
                finding_id=finding.id, value_json={"dias": 45},
                evidence_json=[{
                    "id": f"{docs['horizonte-shared.pdf'].id}:1:3.2",
                    "document_id": docs["horizonte-shared.pdf"].id,
                    "quote": "Aviso Horizonte",
                }],
                status="publicado", published_by=lawyer.id,
            ),
            NegotiationRecord(
                contract_id=active_aurora.id, company_id=aurora.id, author_id=lawyer.id,
                occurred_on=date(2026, 1, 1), kind="proposta",
                content="Negociação interna Aurora", visibility="interno",
            ),
            NegotiationRecord(
                contract_id=active_aurora.id, company_id=aurora.id, author_id=lawyer.id,
                occurred_on=date(2026, 1, 2), kind="reuniao",
                content="Registro compartilhado Aurora", visibility="compartilhado",
            ),
            NegotiationRecord(
                contract_id=active_horizonte.id, company_id=horizonte.id,
                author_id=horizonte_client.id, occurred_on=date(2026, 1, 3),
                kind="registro", content="Registro Horizonte", visibility="compartilhado",
            ),
            NegotiationRecord(
                contract_id=active_aurora.id, company_id=aurora.id, author_id=lawyer.id,
                occurred_on=date(2025, 12, 31), kind="registro",
                content="Negociação arquivada não exportar", visibility="interno",
                archived_at=datetime.now(timezone.utc),
            ),
            AgentTrace(
                user_id=lawyer.id, scope_company_ids_json=[aurora.id],
                contract_id=active_aurora.id, question="Pergunta de teste",
                tool_calls_json=[], answer="Resposta de teste", model_id="modelo-teste",
                duration_ms=120, verification_json={"status": "verificada"},
            ),
            AuditEvent(
                entity="contract", entity_id=active_aurora.id, action="updated",
                actor_id=lawyer.id, data_json={"contract_id": active_aurora.id},
            ),
        ])
        db.commit()
        ids = {
            "aurora_contract": active_aurora.id,
            "horizonte_contract": active_horizonte.id,
            "archived_contract": archived.id,
            "horizonte_client": horizonte_client.id,
            "aurora_doc": docs["aurora-shared.pdf"].id,
        }
    return api, factory, aurora, horizonte, lawyer, admin, client_aurora, ids


def test_client_exports_apply_company_and_publication_source_rules(demo):
    api, factory, aurora, horizonte, _, _, client, ids = _seed_export_data(demo)
    horizonte_client_id = ids["horizonte_client"]
    with factory() as db:
        horizonte_client = db.get(User, horizonte_client_id)

    aurora_zip = _zip(api.get("/api/exportacao", headers=auth(client)))
    aurora_names = set(aurora_zip.namelist())
    assert "csv/achados.csv" not in aurora_names
    assert "csv/auditoria.csv" not in aurora_names
    assert "csv/usuarios.csv" not in aurora_names
    aurora_data = json.loads(aurora_zip.read("dados.json"))
    assert [row["codigo"] for row in aurora_data["contratos"]] == ["CT-AUR-001"]
    assert [row["arquivo"] for row in aurora_data["documentos"]] == ["aurora-shared.pdf"]
    assert [row["conteudo"] for row in aurora_data["negociacao"]] == [
        "Registro compartilhado Aurora"
    ]
    assert all(row["status"] in ("publicado", "historico") for row in aurora_data["regras"])
    assert all(
        evidence.get("document_id") == ids["aurora_doc"]
        for rule in aurora_data["regras"]
        for evidence in rule["evidencias"]
    )
    assert "aguardando_revisao" not in b"".join(
        aurora_zip.read(name) for name in aurora_names
    ).decode("utf-8", errors="ignore")

    horizonte_zip = _zip(api.get(
        "/api/exportacao",
        headers=auth(horizonte_client),
    ))
    for name in horizonte_zip.namelist():
        assert "CT-AUR" not in name
        assert "Aurora" not in name
        content = horizonte_zip.read(name)
        assert b"CT-AUR" not in content
        assert b"Aurora" not in content


def test_lawyer_and_admin_exports_include_expected_data_and_verified_manifest(demo):
    api, factory, _, _, lawyer, admin, _, _ = _seed_export_data(demo)
    lawyer_zip = _zip(api.get("/api/exportacao", headers=auth(lawyer)))
    names = set(lawyer_zip.namelist())
    assert {"csv/achados.csv", "csv/auditoria.csv", "csv/rastreios_ia.csv"} <= names
    lawyer_data = json.loads(lawyer_zip.read("dados.json"))
    assert any(row["conteudo"] == "Negociação interna Aurora"
               for row in lawyer_data["negociacao"])
    assert all("arquivada" not in row["conteudo"] for row in lawyer_data["negociacao"])
    assert any(row["status"] == "aguardando_revisao" for row in lawyer_data["achados"])
    assert all(row["arquivo"] != "aurora-archived.pdf" for row in lawyer_data["documentos"])
    assert lawyer_data["rastreios_ia"][0]["verificacao"]["status"] == "verificada"
    manifest = json.loads(lawyer_zip.read("manifest.json"))
    for entry in manifest["arquivos"]:
        content = lawyer_zip.read(entry["caminho"])
        assert hashlib.sha256(content).hexdigest() == entry["sha256"]
        assert len(content) == entry["bytes"]
        if entry["caminho"].startswith("csv/"):
            assert content.startswith(b"\xef\xbb\xbf")
            assert b";" in content.splitlines()[0]
    assert any(item["motivo"] == "arquivo ausente ou ilegível"
               for item in manifest["omitidos"])

    admin_zip = _zip(api.get("/api/exportacao", headers=auth(admin)))
    users_csv = admin_zip.read("csv/usuarios.csv")
    header = next(csv.reader(io.StringIO(users_csv.decode("utf-8-sig")), delimiter=";"))
    assert header == ["id", "nome", "email", "perfil", "empresa"]
    assert b"password_hash" not in users_csv
    assert b"token" not in users_csv.lower()

    with factory() as db:
        event = db.query(AuditEvent).filter_by(action="exportacao", actor_id=lawyer.id).one()
        assert event.data_json["formato"] == "zip"
        assert event.data_json["escopo"] == "carteira"
        assert event.data_json["pdfs"] >= 1
        assert event.data_json["registros"]["achados"] >= 1
    audit_response = api.get("/api/auditoria", headers=auth(lawyer))
    assert audit_response.status_code == 200
    assert any(
        row["tipo"] == "exportacao" and row["resumo"] == "Exportou dados (carteira)"
        for row in audit_response.json()
    )


def test_scope_archive_table_and_mcp_token_authorization(demo):
    api, factory, aurora, horizonte, _, _, client, ids = _seed_export_data(demo)
    with factory() as db:
        archived = db.get(Contract, ids["archived_contract"])
        assert archived.archived_at is not None
    outside = api.get(
        f"/api/exportacao?escopo=empresa&empresa_id={horizonte.id}",
        headers=auth(client),
    )
    assert outside.status_code == 404
    response = api.get("/api/exportacao", headers=auth(client))
    data = json.loads(_zip(response).read("dados.json"))
    assert "CT-AUR-ARQ" not in {row["codigo"] for row in data["contratos"]}
    assert api.get("/api/exportacao/achados.csv", headers=auth(client)).status_code == 404
    assert api.get("/api/exportacao/desconhecida.csv", headers=auth(client)).status_code == 404
    mcp_token = create_mcp_token(client)
    assert api.get(
        "/api/exportacao",
        headers={"Authorization": f"Bearer {mcp_token}"},
    ).status_code == 401


def test_timeline_and_csv_endpoint_use_export_scope(demo):
    api, _, aurora, _, _, _, client, _ = _seed_export_data(demo)
    response = api.get(
        f"/api/exportacao/contratos.csv?escopo=empresa&empresa_id={aurora.id}",
        headers=auth(client),
    )
    assert response.status_code == 200
    assert response.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
    assert len(rows) == 1 and rows[0]["codigo"] == "CT-AUR-001"


def test_pdf_size_limit_records_omissions(demo, monkeypatch):
    api, _, _, _, lawyer, _, _, _ = _seed_export_data(demo)
    monkeypatch.setattr(routes_exportacao, "PDF_LIMIT", 1)
    archive = _zip(api.get("/api/exportacao", headers=auth(lawyer)))
    manifest = json.loads(archive.read("manifest.json"))
    assert any(item["motivo"] == "limite de tamanho" for item in manifest["omitidos"])
