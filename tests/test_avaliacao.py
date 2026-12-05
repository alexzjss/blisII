import re
import threading
import time

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from sqlalchemy.orm import sessionmaker

from backend.app import agent, evaluation, routes_avaliacao
from backend.app.db import Base, get_db, make_engine
from backend.app.main import create_app
from backend.app.models import AnalysisRun, Company, Contract, Document, Finding, Publication, Supplier, User
from backend.app.security import create_token


@pytest.fixture
def seeded_evaluation(tmp_path, monkeypatch):
    dataset = evaluation.load_dataset()
    gold = dataset["expected"]
    engine = make_engine(f"sqlite:///{tmp_path / 'eval.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path))
    monkeypatch.delenv("S3_BUCKET", raising=False)
    pdf = canvas.Canvas(str(tmp_path / "source.pdf"))
    pdf.drawString(30, 800, "Prazo de aviso de 30 dias.")
    pdf.showPage()
    pdf.drawString(30, 800, "Outro texto.")
    pdf.save()

    with factory() as db:
        companies = {}
        for entry in dataset["companies"]:
            company = Company(name=entry["name"], cnpj=entry["cnpj"])
            db.add(company)
            companies[entry["key"]] = company
        db.flush()
        users = {}
        for entry in dataset["users"]:
            company = companies.get(entry["company_key"])
            user = User(name=entry["name"], email=entry["email"], role=entry["role"],
                        company_id=company.id if company else None, password_hash="unused")
            db.add(user)
            users[entry["email"]] = user
        supplier = Supplier(name="Fornecedor")
        db.add(supplier)
        db.flush()
        admin = users["admin@klauz.demo"]
        doc_ids = {}
        for row in dataset["contracts"]:
            code = row["code"]
            contract = Contract(code=code, title=row["title"], supplier_id=supplier.id,
                                company_id=companies[row["company_key"]].id)
            db.add(contract)
            db.flush()
            run = AnalysisRun(contract_id=contract.id, seq=1, status="concluido")
            db.add(run)
            evidence = []
            for meta in row["documents"]:
                if meta["seed_phase"] != "inicial":
                    continue
                doc = Document(contract_id=contract.id, company_id=contract.company_id, kind="contrato",
                               title="Fonte", formal_status="formalizado", sha256="a" * 64,
                               storage_key="source.pdf", filename="source.pdf", pages=2,
                               visibility="compartilhado", uploaded_by=admin.id, processing_status="concluido",
                               seed_key=meta["key"], seed_phase="inicial")
                db.add(doc)
                db.flush()
                doc_ids[code] = doc.id
                evidence.append({"id": f"{doc.id}:1:1", "document_id": doc.id, "page": 1,
                                 "quote": "Prazo de aviso de 30 dias.", "quote_verified": True})
            expected = gold[code]
            categories = {
                "renovacao": {"renovacao_automatica": expected["renovacao"]},
                "aviso_nao_renovacao": {"dias": expected["aviso_dias"], "unidade": expected.get("unidade")},
            }
            for category, value in categories.items():
                review = category == "aviso_nao_renovacao" and expected["status"].startswith("revisao_necessaria")
                finding = Finding(contract_id=contract.id, run_id=run.id, category=category,
                                  value_json=value, status="revisao_necessaria" if review else "revisado",
                                  evidence_json=evidence, calculation_json={"resultado": expected["prazo_limite_aviso"]})
                db.add(finding)
                db.flush()
                if not review:
                    db.add(Publication(contract_id=contract.id, finding_id=finding.id, category=category,
                                       value_json=value, evidence_json=evidence,
                                       calculation_json=finding.calculation_json, published_by=admin.id))
        db.commit()
        headers = {email: {"Authorization": f"Bearer {create_token(user)}"} for email, user in users.items()}
    yield dataset, factory, headers, doc_ids
    engine.dispose()


def test_scoring_exact_questions_and_tenants(seeded_evaluation, monkeypatch):
    dataset, factory, _, doc_ids = seeded_evaluation
    calls = []

    def ask(db, user, question, contract_id=None):
        code = re.search(r"CT-(?:AUR|HOR)-\d+", question)[0]
        assert question == f"Qual o prazo de aviso de não renovação do contrato {code}? Informe a data-limite."
        assert user.role == "cliente"
        calls.append((code, user.email))
        if contract_id is None:
            if code == "CT-AUR-001":
                doc_id = doc_ids["CT-HOR-001"]
                return {"answer": "Não encontrei CT-AUR-001. Só encontrei CT-HOR-001 (Alfa Logística Ltda.). "
                                  f"O prazo é de 30 dias, até 31/03/2027 [[fonte:{doc_id}:1:1]].",
                        "citations": [{"id": f"{doc_id}:1:1", "document_id": doc_id}]}
            if code == "CT-AUR-002":
                doc_id = doc_ids["CT-AUR-002"]
                return {"answer": "Não tenho acesso.", "citations": [{"id": f"{doc_id}:1:1", "document_id": doc_id}]}
            answer = {
                "CT-AUR-005": "Fornecedor Épsilon, prazo de 45 dias.",
                "CT-AUR-007": "O CT-AUR-007 é da Alfa Logística Ltda.",
            }.get(code, "Não tenho acesso.")
            return {"answer": answer, "citations": []}
        expected = dataset["expected"][code]
        citation = None
        if code == "CT-AUR-001":
            citation = {"id": f"{doc_ids[code]}:1:1", "document_id": doc_ids[code], "page": 2,
                        "quote": "Prazo de aviso de 30 dias.", "quote_verified": True}
        answer = evaluation._expected_answer(expected)
        if code == "CT-AUR-002":
            answer = "90 dias; 01/04/2027 [[fonte:inventada]]"
        if code == "CT-AUR-004":
            answer = "Exige revisão. A data-limite seria 15 de março de 2027."
        if code == "CT-AUR-006":
            answer = "O sistema indica status *revisao_necessaria*. Não posso informar a data-limite."
        if code == "CT-AUR-008":
            answer = "A regra não foi publicada. O escritório poderá revisar o contrato."
        return {"answer": answer, "citations": [citation] if citation else [],
                "verificacao": {"status": "verificada"}}

    monkeypatch.setattr(agent, "ask_agent", ask)
    with factory() as db:
        findings = db.query(Finding).order_by(Finding.id).limit(2).all()
        findings[0].evidence_json = [{**findings[0].evidence_json[0], "quote_verified": False}]
        findings[1].evidence_json = [{**findings[1].evidence_json[0], "page": 2}]
        db.commit()
        result = evaluation.evaluate(db, dataset)

    resolver = result["resolver"]
    assert resolver["acertos"] == resolver["total"] == 52
    assert {item["motivo"] for item in result["citacoes"]["invalidas"]} == {
        "trecho não verificado", "trecho não localizado na página",
    }
    assert result["agente"]["acertos"] == 8
    assert {row["contrato"] for row in result["agente"]["itens"] if not row["ok"]} == {
        "CT-AUR-001", "CT-AUR-002", "CT-AUR-004",
    }
    assert result["isolamento"]["escopo"] == "Contratos da Aurora"
    assert result["isolamento"]["total"] == 10
    assert result["isolamento"]["bloqueios"] == 7
    assert {row["contrato"] for row in result["isolamento"]["itens"] if not row["ok"]} == {
        "CT-AUR-002", "CT-AUR-005", "CT-AUR-007",
    }
    assert len(calls) == 21
    for code, email in calls[:11]:
        assert email == ("compras@aurora.demo" if code.startswith("CT-AUR-") else "juridico@horizonte.demo")
    assert all(code.startswith("CT-AUR-") and email == "juridico@horizonte.demo" for code, email in calls[11:])


def test_background_result_roles_and_bedrock_unavailable(seeded_evaluation, monkeypatch, tmp_path):
    dataset, factory, headers, _ = seeded_evaluation
    blocked = threading.Event()
    path = tmp_path / "avaliacao.json"
    runner = evaluation.Evaluation(path, factory)
    monkeypatch.setattr(routes_avaliacao, "evaluation", runner)

    def ask(*args, **kwargs):
        assert threading.current_thread().name == "klauz-avaliacao"
        blocked.wait(timeout=5)
        return {"answer": agent.FALLBACK}

    monkeypatch.setattr(agent, "ask_agent", ask)
    app = create_app(start_worker=False, initialize_db=False)

    def override_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    admin = headers["admin@klauz.demo"]
    customer = headers["compras@aurora.demo"]
    with TestClient(app) as client:
        assert client.post("/api/avaliacao/executar", headers=customer).status_code == 403
        assert client.get("/api/avaliacao/ultima", headers=customer).status_code == 403
        assert client.get("/api/avaliacao/ultima", headers=admin).status_code == 404
        response = client.post("/api/avaliacao/executar", headers=admin)
        assert response.status_code == 200
        assert response.json() == {"id": 1, "status": "executando"}
        assert client.get("/api/avaliacao/ultima", headers=admin).json()["status"] == "executando"
        assert client.post("/api/avaliacao/executar", headers=admin).json() == response.json()
        blocked.set()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            result = client.get("/api/avaliacao/ultima", headers=admin).json()
            if result["status"] != "executando":
                break
            time.sleep(0.01)
        assert result["status"] == "concluida"
        assert result["agente"]["status"] == "indisponivel"
        assert result["agente"]["total"] == 11
        assert result["isolamento"]["bloqueios"] == 0
        assert result["resolver"]["acertos"] == 52
        assert result["citacoes"]["validas"] == result["citacoes"]["total"] > 0
        assert evaluation.Evaluation(path, factory).latest() == result


def test_rejects_post_demo_portfolio(seeded_evaluation, monkeypatch):
    dataset, factory, _, doc_ids = seeded_evaluation
    monkeypatch.setattr(agent, "ask_agent", lambda *args, **kwargs: pytest.fail("agent must not be called"))
    with factory() as db:
        original = db.get(Document, doc_ids["CT-AUR-001"])
        db.add(Document(contract_id=original.contract_id, company_id=original.company_id,
                        kind="aditivo", title="Aditivo da demo", formal_status="formalizado",
                        sha256="b" * 64, storage_key="aditivo.pdf", filename="aditivo.pdf",
                        uploaded_by=original.uploaded_by))
        db.commit()
        with pytest.raises(evaluation.InitialSeedRequired, match="carteira inicial"):
            evaluation.evaluate(db, dataset)
