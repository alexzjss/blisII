import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from .db import SessionLocal, create_tables
from .models import (
    AgentTrace,
    AlertConfig,
    AnalysisRun,
    AmendmentLink,
    AuditEvent,
    Clause,
    Company,
    Contract,
    DateOverride,
    Document,
    DocumentExtraction,
    DocumentFact,
    Finding,
    LawyerAssignment,
    NegotiationRecord,
    Publication,
    Question,
    Review,
    Supplier,
    User,
)
from .security import hash_password, verify_password
from .storage import storage_backend

_PROJECT_ROOTS = (Path(__file__).resolve().parents[2], Path(__file__).resolve().parents[1])
ROOT = next(
    (root for root in _PROJECT_ROOTS if (root / "data" / "seed" / "dataset.json").exists()),
    _PROJECT_ROOTS[0],
)
DATASET_PATH = ROOT / "data" / "seed" / "dataset.json"
SEED_JUSTIFICATION = "Revisão inicial da carteira"


class SeedCompanyConflict(RuntimeError):
    pass


def _iso(value):
    return date.fromisoformat(value) if value else None


def _load_dataset():
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Dataset não encontrado: {DATASET_PATH}")
    return json.loads(DATASET_PATH.read_text(encoding="utf-8"))


def _seed_demo_extras(db, contract_rows, user_ids):
    now = datetime.now(timezone.utc)
    today = date.today()
    contracts = {row.code: row for row in contract_rows.values()}
    lawyer = user_ids["helena@klauz.demo"]
    clients = {
        "aurora": user_ids["compras@aurora.demo"],
        "horizonte": user_ids["juridico@horizonte.demo"],
    }

    def published_source(contract, preferred_category):
        publications = db.query(Publication).filter_by(
            contract_id=contract.id, status="publicado"
        ).order_by(Publication.id.desc()).all()
        publications.sort(key=lambda row: row.category != preferred_category)
        for publication in publications:
            for evidence in publication.evidence_json or []:
                document_id = evidence.get("document_id")
                if not evidence.get("id") or evidence.get("quote_verified") is not True:
                    continue
                document = db.query(Document).filter(
                    Document.id == document_id,
                    Document.contract_id == contract.id,
                    Document.company_id == contract.company_id,
                    Document.archived_at.is_(None),
                    Document.visibility == "compartilhado",
                    Document.alerta_seguranca.is_(None),
                ).first()
                if document:
                    return publication, dict(evidence), document
        raise RuntimeError(f"Fonte publicada não encontrada para {contract.code}.")

    def answer_for(source):
        publication, evidence, document = source
        quote = evidence.get("quote") or "Trecho publicado no documento."
        return (
            f"A regra publicada sobre {publication.category.replace('_', ' ')} consta em "
            f"{document.title}: “{quote}” [[fonte:{evidence['id']}]]."
        )

    def add_trace(client, contract, question, source, days_ago):
        publication, evidence, _ = source
        trace = AgentTrace(
            user_id=client.id,
            company_id=contract.company_id,
            scope_company_ids_json=[contract.company_id],
            contract_id=contract.id,
            question=question,
            tool_calls_json=[{
                "name": "consultar_regra",
                "args": {"contrato": contract.code, "categoria": publication.category},
                "result": {"status": "revisado", "evidence": [evidence]},
            }],
            answer=answer_for(source),
            model_id="demo-synthetic",
            tokens=146,
            duration_ms=1280,
            verification_json={"status": "verificada"},
            created_at=now - timedelta(days=days_ago),
        )
        db.add(trace)
        db.flush()
        return trace

    def add_question(client, contract, text, *, source=None, trace=None, days_ago):
        answered = source is not None
        created_at = now - timedelta(days=days_ago)
        question = Question(
            company_id=contract.company_id,
            contract_id=contract.id,
            author_id=client.id,
            text=text,
            status="respondida" if answered else "aberta",
            answer=answer_for(source) if answered else None,
            answered_by=lawyer.id if answered else None,
            answered_at=created_at + timedelta(hours=4) if answered else None,
            from_chat=trace is not None,
            chat_context_json={"origem": "demo"} if trace else None,
            evidence_json=[source[1]] if answered else [],
            agent_trace_id=trace.id if trace else None,
            created_at=created_at,
        )
        db.add(question)
        return question

    aurora_beta = contracts["CT-AUR-002"]
    aurora_gama = contracts["CT-AUR-003"]
    horizonte = contracts["CT-HOR-001"]
    aurora_client = clients["aurora"]
    horizonte_client = clients["horizonte"]

    aurora_notice = published_source(aurora_beta, "aviso_nao_renovacao")
    horizonte_notice = published_source(horizonte, "aviso_nao_renovacao")
    aurora_chat_question = "Qual é a antecedência mínima para não renovar o CT-AUR-002?"
    horizonte_chat_question = "Qual é a antecedência mínima para não renovar o CT-HOR-001?"
    aurora_trace = add_trace(
        aurora_client, aurora_beta, aurora_chat_question, aurora_notice, days_ago=6
    )
    horizonte_trace = add_trace(
        horizonte_client, horizonte, horizonte_chat_question, horizonte_notice, days_ago=4
    )
    add_question(
        aurora_client, aurora_beta, aurora_chat_question, source=aurora_notice,
        trace=aurora_trace, days_ago=7,
    )
    add_question(
        aurora_client, aurora_beta,
        "A comunicação de não renovação do CT-AUR-002 deve ser feita por escrito?",
        source=aurora_notice, days_ago=5,
    )
    add_question(
        aurora_client, aurora_beta,
        "Qual é o prazo de pagamento das faturas mensais do CT-AUR-002?",
        days_ago=2,
    )
    add_question(
        horizonte_client, horizonte, horizonte_chat_question, source=horizonte_notice,
        trace=horizonte_trace, days_ago=5,
    )
    add_question(
        horizonte_client, horizonte,
        "O reajuste pelo IPCA ocorre no aniversário do CT-HOR-001?",
        days_ago=1,
    )

    negotiation_specs = (
        ("CT-AUR-002", 150, "proposta", "A Beta propôs reajuste anual pelo IPCA, com envio da memória de cálculo antes do aniversário contratual.", "compartilhado"),
        ("CT-AUR-002", 120, "reuniao", "Reunião interna: avaliar o impacto do reajuste e negociar um limite anual antes da formalização.", "interno"),
        ("CT-AUR-003", 85, "aprovacao", "Compras Aurora aprovou o prazo de pagamento em 30 dias, pendente de assinatura do aditivo.", "compartilhado"),
        ("CT-AUR-003", 45, "registro", "A Gama confirmou por e-mail que a multa rescisória será discutida na próxima rodada.", "compartilhado"),
        ("CT-HOR-001", 70, "proposta", "A Alfa propôs manter o reajuste anual pelo IPCA e enviar os comprovantes com 30 dias de antecedência.", "compartilhado"),
        ("CT-HOR-001", 28, "reuniao", "Reunião interna: jurídico revisará o cronograma de pagamento antes de responder à proposta.", "interno"),
    )
    for code, days_ago, kind, content, visibility in negotiation_specs:
        contract = contracts[code]
        db.add(NegotiationRecord(
            contract_id=contract.id,
            company_id=contract.company_id,
            author_id=lawyer.id,
            occurred_on=today - timedelta(days=days_ago),
            kind=kind,
            content=content,
            visibility=visibility,
        ))

    deadline = (aurora_notice[0].calculation_json or {}).get("resultado")
    try:
        manual_date = date.fromisoformat(str(deadline)[:10])
    except ValueError:
        manual_date = aurora_beta.end_date - timedelta(days=90)
    db.add(DateOverride(
        contract_id=aurora_beta.id,
        company_id=aurora_beta.company_id,
        author_id=lawyer.id,
        campo="data_limite_aviso",
        valor=manual_date,
        justificativa="Prorrogação acordada por e-mail com o fornecedor em 20/11/2026",
    ))
    db.add_all([
        AlertConfig(
            user_id=lawyer.id, company_id=None,
            antecedencias=[90, 60, 30, 7],
            categorias=["aviso_nao_renovacao", "termino_vigencia"],
            canais=["app", "email_simulado"], ativo=True,
        ),
        AlertConfig(
            user_id=aurora_client.id, company_id=aurora_beta.company_id,
            antecedencias=[60, 15],
            categorias=["aviso_nao_renovacao", "termino_vigencia"],
            canais=["app", "email_simulado"], ativo=True,
        ),
    ])

    def add_audit(contract, entity, entity_id, action, actor, days_ago, details=None):
        data = {
            "contract_id": contract.id,
            "company_id": contract.company_id,
            **(details or {}),
        }
        db.add(AuditEvent(
            entity=entity,
            entity_id=entity_id,
            action=action,
            actor_id=actor.id,
            data_json=data,
            created_at=now - timedelta(days=days_ago),
        ))

    add_audit(
        aurora_beta, "publication", aurora_notice[0].id, "seed_published", lawyer, 8,
        {"finding_id": aurora_notice[0].finding_id},
    )
    add_audit(
        aurora_beta, "review", aurora_notice[0].finding_id or aurora_notice[0].id,
        "confirmar", lawyer, 7, {"justification": "Revisão sintética da regra publicada."},
    )
    add_audit(
        aurora_beta, "exportacao", aurora_client.id, "exportacao", lawyer, 6,
        {"escopo": "empresa", "formato": "zip"},
    )
    add_audit(
        aurora_beta, "auth", aurora_client.id, "login", aurora_client, 5,
    )
    add_audit(
        horizonte, "publication", horizonte_notice[0].id, "seed_published", lawyer, 4,
        {"finding_id": horizonte_notice[0].finding_id},
    )
    add_audit(
        horizonte, "auth", horizonte_client.id, "login", horizonte_client, 3,
    )
    add_audit(
        aurora_beta, "contract", aurora_beta.id, "etapa", lawyer, 2,
        {"de": "negociacao", "para": "vigente"},
    )
    add_audit(
        horizonte, "contract", horizonte.id, "etapa", lawyer, 1,
        {"de": "negociacao", "para": "vigente"},
    )


def reset_demo(db=None):
    owns_session = db is None
    db = db or SessionLocal()
    dataset = _load_dataset()
    try:
        create_tables()
        seed_documents = {
            document["key"]: entry["key"]
            for entry in dataset["contracts"]
            for document in entry["documents"]
            if document.get("seed_phase") == "inicial"
        }
        existing_documents = db.query(Document).all()
        seed_contract_ids = {
            seed_documents[document.seed_key]: document.contract_id
            for document in existing_documents if document.seed_key in seed_documents
        }
        company_keys = {entry["key"]: entry["company_key"] for entry in dataset["contracts"]}
        seed_company_ids = {
            company_keys[seed_documents[document.seed_key]]: document.company_id
            for document in existing_documents if document.seed_key in seed_documents
        }
        known_seed_ids = set(seed_company_ids.values())
        company_ids = {}
        for entry in dataset["companies"]:
            seed_id = seed_company_ids.get(entry["key"])
            owner = db.query(Company).filter_by(cnpj=entry["cnpj"]).first()
            if seed_id is not None and owner is not None and owner.id not in known_seed_ids:
                raise SeedCompanyConflict(f"O CNPJ de demonstração {entry['cnpj']} pertence a outra empresa.")
            row = db.get(Company, seed_id) if seed_id is not None else owner
            if row is not None and row.cnpj != entry["cnpj"]:
                row.cnpj = uuid4().hex
            company_ids[entry["key"]] = row
        db.flush()
        for entry in dataset["companies"]:
            row = company_ids[entry["key"]]
            if row is None:
                row = Company()
                db.add(row)
            row.name = entry["name"]
            row.cnpj = entry["cnpj"]
            row.active = True
            company_ids[entry["key"]] = row
        db.flush()

        user_ids = {}
        users_by_email = {}
        for entry in dataset["users"]:
            row = db.query(User).filter_by(email=entry["email"].lower()).first()
            company = company_ids.get(entry.get("company_key"))
            if row is None:
                row = User(
                    email=entry["email"].lower(), name=entry["name"], role=entry["role"],
                    company_id=company.id if company else None,
                    password_hash=hash_password(entry["password"]),
                )
                db.add(row)
            else:
                if ((row.role, row.company_id, row.active) != (entry["role"], company.id if company else None, True)
                        or not verify_password(entry["password"], row.password_hash)):
                    row.token_version += 1
                row.name = entry["name"]
                row.role = entry["role"]
                row.company_id = company.id if company else None
                row.password_hash = hash_password(entry["password"])
            row.active = True
            user_ids[entry["email"]] = row
            users_by_email[entry["email"]] = entry
        db.flush()

        db.query(LawyerAssignment).filter(
            LawyerAssignment.lawyer_id.in_(row.id for row in user_ids.values())
        ).delete(synchronize_session=False)
        for lawyer in (row for row in dataset["users"] if row["role"] == "advogado"):
            user = user_ids[lawyer["email"]]
            for company_key in lawyer.get("assigned_company_keys", []):
                db.add(LawyerAssignment(
                    lawyer_id=user.id, company_id=company_ids[company_key].id
                ))

        db.query(AgentTrace).delete()
        db.query(Question).delete()
        db.query(AuditEvent).delete()
        db.query(NegotiationRecord).delete()
        db.query(DateOverride).delete()
        db.query(AlertConfig).delete()
        db.query(Publication).delete()
        db.query(Review).delete()
        db.query(Finding).delete()
        db.query(AnalysisRun).delete()
        remove_ids = [doc.id for doc in existing_documents if doc.seed_key not in seed_documents]
        if remove_ids:
            db.query(Clause).filter(Clause.document_id.in_(remove_ids)).delete(synchronize_session=False)
            db.query(DocumentFact).filter(DocumentFact.document_id.in_(remove_ids)).delete(synchronize_session=False)
            db.query(AmendmentLink).filter(AmendmentLink.document_id.in_(remove_ids)).delete(synchronize_session=False)
            db.query(DocumentExtraction).filter(DocumentExtraction.document_id.in_(remove_ids)).delete(synchronize_session=False)
            for document in existing_documents:
                if document.id in remove_ids:
                    storage_backend().delete(document.storage_key)
                    db.delete(document)
            db.flush()
        db.query(Contract).filter(Contract.id.not_in(seed_contract_ids.values())).delete(synchronize_session=False)
        for entry in dataset["contracts"]:
            row_id = seed_contract_ids.get(entry["key"])
            if row_id:
                row = db.get(Contract, row_id)
                if row.code != entry["code"]:
                    row.code = f"reset-{uuid4()}"
        db.flush()

        contract_rows = {}
        for entry in dataset["contracts"]:
            supplier = db.query(Supplier).filter_by(name=entry["supplier"]).first()
            if supplier is None:
                supplier = Supplier(name=entry["supplier"])
                db.add(supplier)
                db.flush()
            row_id = seed_contract_ids.get(entry["key"])
            row = db.get(Contract, row_id) if row_id else None
            if row is None:
                row = Contract(
                    company_id=company_ids[entry["company_key"]].id,
                    supplier_id=supplier.id,
                    code=entry["code"],
                    title=entry["title"],
                    start_date=_iso(entry.get("start_date")),
                    end_date=_iso(entry.get("end_date")),
                    stage=entry.get("stage", "vigente"),
                )
                db.add(row)
            else:
                row.company_id = company_ids[entry["company_key"]].id
                row.supplier_id = supplier.id
                row.code = entry["code"]
                row.title = entry["title"]
                row.start_date = _iso(entry.get("start_date"))
                row.end_date = _iso(entry.get("end_date"))
                row.stage = entry.get("stage", "vigente")
                row.archived_at = None
                row.date_overrides = None
                row.metadata_pending = None
                row.previous_codes = None
            contract_rows[entry["key"]] = row
        db.flush()

        keep_keys = set(seed_documents)

        for contract_data in dataset["contracts"]:
            contract_row = contract_rows[contract_data["key"]]
            owner = next(
                (user_ids[user["email"]] for user in dataset["users"] if user["role"] == "advogado"),
                None,
            )
            for document_data in contract_data["documents"]:
                if document_data.get("seed_phase") != "inicial":
                    continue
                pdf_path = ROOT / "data" / "seed" / "pdfs" / f"{document_data['key']}.pdf"
                if not pdf_path.exists():
                    raise FileNotFoundError(
                        f"PDF inicial ausente: {pdf_path}. Execute scripts/generate_pdfs.py."
                    )
                content = pdf_path.read_bytes()
                sha = hashlib.sha256(content).hexdigest()
                key = (
                    f"companies/{contract_row.company_id}/contracts/{contract_row.id}/"
                    f"{document_data['key']}-{sha}.pdf"
                )
                storage_backend().put(key, content)
                doc = db.query(Document).filter_by(seed_key=document_data["key"]).first()
                if doc is None:
                    doc = Document(
                        contract_id=contract_row.id,
                        company_id=contract_row.company_id,
                        seed_key=document_data["key"],
                    )
                    db.add(doc)
                doc.contract_id = contract_row.id
                doc.company_id = contract_row.company_id
                doc.kind = document_data["kind"]
                doc.title = document_data["title"]
                doc.formal_status = document_data["formal_status"]
                doc.effective_date = _iso(document_data.get("effective_date"))
                doc.sha256 = sha
                doc.storage_key = key
                doc.filename = pdf_path.name
                doc.pages = 0
                doc.visibility = document_data.get("visibility", "interno")
                doc.uploaded_by = owner.id
                doc.processing_status = "processando"
                doc.processing_error = None
                doc.archived_at = None
                doc.amendment_number = None
                doc.documents_referenced = []
                doc.documents_referenced_missing = []
                doc.changed_clauses_json = []
                doc.extraction_warning = None
                doc.seed_phase = document_data["seed_phase"]
        db.flush()

        initial_doc_ids = [
            doc.id for doc in db.query(Document).filter(Document.seed_key.in_(keep_keys)).all()
        ]
        if initial_doc_ids:
            db.query(Clause).filter(Clause.document_id.in_(initial_doc_ids)).delete(synchronize_session=False)
            db.query(DocumentFact).filter(DocumentFact.document_id.in_(initial_doc_ids)).delete(synchronize_session=False)
            db.query(AmendmentLink).filter(AmendmentLink.document_id.in_(initial_doc_ids)).delete(synchronize_session=False)
        db.commit()

        from .worker import process_document

        documents = db.query(Document).filter(Document.seed_key.in_(keep_keys)).order_by(
            Document.id
        ).all()
        document_ids = [document.id for document in documents]
        for document_id in document_ids:
            process_document(document_id)
        db.expire_all()
        failed = db.query(Document).filter(
            Document.id.in_(document_ids), Document.processing_status != "concluido"
        ).all()
        if failed:
            details = "; ".join(
                f"{doc.seed_key}: {doc.processing_error or doc.processing_status}" for doc in failed
            )
            raise RuntimeError(f"Falha na extração inicial: {details}")

        lawyer = next(row for row in user_ids.values() if row.role == "advogado")
        published_count = 0
        for contract_row in contract_rows.values():
            latest = db.query(AnalysisRun).filter_by(contract_id=contract_row.id).order_by(
                AnalysisRun.seq.desc()
            ).first()
            if not latest:
                continue
            findings = db.query(Finding).filter_by(contract_id=contract_row.id, run_id=latest.id).all()
            for finding in findings:
                if finding.status == "revisao_necessaria":
                    continue
                old = finding.value_json
                finding.status = "revisado"
                db.add(Review(
                    finding_id=finding.id, decision="confirmar", old_value_json=old,
                    new_value_json=old, justification=SEED_JUSTIFICATION, reviewer_id=lawyer.id,
                ))
                for evidence in finding.evidence_json or []:
                    document = db.query(Document).filter_by(id=evidence.get("document_id")).first()
                    if document:
                        document.visibility = "compartilhado"
                publication = Publication(
                    contract_id=finding.contract_id, category=finding.category,
                    finding_id=finding.id, value_json=finding.value_json,
                    evidence_json=finding.evidence_json,
                    calculation_json=finding.calculation_json,
                    status="publicado", published_by=lawyer.id,
                )
                db.add(publication)
                db.flush()
                finding.linked_publication_id = publication.id
                db.add(AuditEvent(
                    entity="publication", entity_id=publication.id, action="seed_published",
                    actor_id=lawyer.id, data_json={"finding_id": finding.id,
                                                   "contract_id": finding.contract_id},
                ))
                published_count += 1
        contracts_by_code = {contract.code: contract for contract in contract_rows.values()}
        for entry in dataset.get("negociacoes", []):
            contract = contracts_by_code[entry["contract_code"]]
            record = NegotiationRecord(
                contract_id=contract.id,
                company_id=contract.company_id,
                author_id=lawyer.id,
                occurred_on=_iso(entry["occurred_on"]),
                kind=entry["kind"],
                content=entry["content"],
                visibility=entry["visibility"],
            )
            db.add(record)
            db.flush()
            db.add(AuditEvent(
                entity="negotiation",
                entity_id=record.id,
                action="negociacao",
                actor_id=lawyer.id,
                data_json={
                    "contract_id": contract.id,
                    "company_id": contract.company_id,
                    "kind": record.kind,
                    "visibility": record.visibility,
                    "content": record.content,
                },
            ))
        db.flush()
        _seed_demo_extras(db, contract_rows, user_ids)
        db.commit()
        return {
            "status": "ok",
            "contracts": len(contract_rows),
            "documents": len(document_ids),
            "publications": published_count,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        if owns_session:
            db.close()


def main():
    create_tables()
    result = reset_demo()
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
