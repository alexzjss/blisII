import io
import json
import logging
import os
import re
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path

from pypdf import PdfReader

from . import agent
from .db import SessionLocal
from .extraction import normalize_text
from .models import AnalysisRun, AuditEvent, Contract, Document, Finding, Publication, User
from .seed import DATASET_PATH
from .storage import storage_backend


logger = logging.getLogger(__name__)
NOTICE = "aviso_nao_renovacao"
REVIEW = "revisao_necessaria"
QUESTION = "Qual o prazo de aviso de não renovação do contrato {code}? Informe a data-limite."
SOURCE_MARKER = re.compile(r"\[\[fonte:([^\]]+)\]\]")
MODEL = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
MONTHS = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
DATE_TEXT = re.compile(
    r"\b(?:\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2}|"
    r"\d{1,2}(?:[º°])? de (?:" + "|".join(MONTHS) + r") de \d{4})\b"
)
DAY_WORDS = {15: "quinze", 30: "trinta", 45: "quarenta e cinco", 60: "sessenta", 90: "noventa"}


class InitialSeedRequired(ValueError):
    pass


def load_dataset():
    return json.loads(DATASET_PATH.read_text(encoding="utf-8"))


def _seed_contracts(db, dataset):
    codes = {doc["key"]: row["code"] for row in dataset["contracts"]
             for doc in row["documents"] if doc["seed_phase"] == "inicial"}
    contracts = {}
    for seed_key, contract in db.query(Document.seed_key, Contract).join(
        Contract, Contract.id == Document.contract_id
    ).filter(Document.seed_key.in_(codes)):
        code = codes[seed_key]
        if code in contracts and contracts[code].id != contract.id:
            return {}
        contracts[code] = contract
    return contracts


def seeded_company_ids(db, dataset):
    contracts = _seed_contracts(db, dataset)
    if contracts.keys() != {row["code"] for row in dataset["contracts"]}:
        return None
    return {row.company_id for row in contracts.values()}


def _require_initial_seed(db, contracts, dataset):
    ids = [contract.id for contract in contracts.values()]
    docs = db.query(Document).filter(Document.contract_id.in_(ids), Document.archived_at.is_(None)).all()
    expected_docs = {
        doc["key"]: row["code"] for row in dataset["contracts"] if row["code"] in contracts
        for doc in row["documents"] if doc["seed_phase"] == "inicial"
    }
    codes = {row.id: code for code, row in contracts.items()}
    if (not docs or any(doc.seed_phase != "inicial" for doc in docs)
            or {doc.seed_key: codes[doc.contract_id] for doc in docs} != expected_docs):
        raise InitialSeedRequired("Restaure a carteira inicial antes de executar a avaliação.")
    changed = db.query(AuditEvent).filter(AuditEvent.entity.in_(("finding", "publication")),
                                          AuditEvent.action != "seed_published").all()
    if any((event.data_json or {}).get("contract_id") in ids for event in changed):
        raise InitialSeedRequired("Restaure a carteira inicial antes de executar a avaliação.")
    runs = db.query(AnalysisRun.id, AnalysisRun.contract_id).filter(AnalysisRun.contract_id.in_(ids)).all()
    return (tuple(sorted((doc.id, doc.sha256) for doc in docs)), tuple(sorted(runs)))


def _resolver_items(gold, contract, publications, findings):
    notice = publications.get(NOTICE) or findings.get(NOTICE)
    renewal = publications.get("renovacao") or findings.get("renovacao")
    notice_value = (notice.value_json or {}) if notice else {}
    renewal_value = (renewal.value_json or {}) if renewal else {}
    obtained = {
        "renovacao": renewal_value.get("renovacao_automatica", renewal_value.get("auto_renewal")),
        "aviso_dias": notice_value.get("dias", notice_value.get("notice_days")),
        "unidade": notice_value.get("unidade", notice_value.get("unit")),
        "prazo_limite_aviso": (notice.calculation_json or {}).get("resultado") if notice else None,
        "status": ("publicavel" if notice.status in ("publicado", "revisado", "aguardando_revisao")
                   and not getattr(notice, "gap_reason", None) else notice.status) if notice else None,
    }
    for field, actual in obtained.items():
        if field not in gold:
            continue
        expected = gold[field].split()[0] if field == "status" else gold[field]
        present = (renewal if field == "renovacao" else notice) is not None
        yield {"contrato": contract, "campo": field, "esperado": expected,
               "obtido": actual, "ok": present and actual == expected}


class PageEvidence:
    def __init__(self, documents):
        self.documents = {str(doc.id): doc for doc in documents}
        self.storage = storage_backend()
        self.pages = {}

    def check(self, entry, contract_id):
        if not isinstance(entry, dict) or not entry.get("id"):
            return "evidência sem ID"
        if entry.get("quote_verified") is not True:
            return "trecho não verificado"
        document_id = str(entry.get("document_id"))
        document = self.documents.get(document_id)
        if document is None or document.contract_id != contract_id:
            return "documento ausente ou fora do contrato"
        page = entry.get("page")
        if type(page) is not int or page < 1:
            return "página inválida"
        if document_id not in self.pages:
            try:
                pdf = PdfReader(io.BytesIO(self.storage.get(document.storage_key)))
                self.pages[document_id] = [normalize_text(p.extract_text()) for p in pdf.pages]
            except Exception:
                logger.warning("Não foi possível ler PDF para avaliação: documento %s", document_id, exc_info=True)
                self.pages[document_id] = []
        pages = self.pages[document_id]
        if page > len(pages):
            return "texto da página indisponível"
        quote = entry.get("quote")
        if not isinstance(quote, str) or not (literal := normalize_text(quote)) or literal not in pages[page - 1]:
            return "trecho não localizado na página"
        return None

    def check_shared(self, entry, contract_id):
        document = self.documents.get(str(entry.get("document_id")))
        if document is None or document.visibility != "compartilhado":
            return "documento não compartilhado"
        return self.check(entry, contract_id)


def _day_pattern(days):
    words = DAY_WORDS.get(days, "")
    return rf"(?<!\w)(?:{days}" + (rf"|{words}" if words else "") + r")\s*(?:\([^)]+\)\s*)?dias?\b"


def _date_label(value):
    return date.fromisoformat(value).strftime("%d/%m/%Y")


def _answer_matches(answer, gold):
    clean = SOURCE_MARKER.sub("", answer).replace("**", "")
    if (deadline := gold.get("prazo_limite_aviso")) and not gold["status"].startswith(REVIEW):
        return (bool(re.search(_day_pattern(gold["aviso_dias"]), normalize_text(clean)))
                and bool(re.search(rf"(?<!\d){_date_label(deadline)}(?!\d)", clean)))
    text = normalize_text(clean)
    qualification = (
        r"\b(?:revisao(?:_necessaria)?|revisar|nao (?:se aplica|aplicavel|ha renovacao|tem renovacao)|sem renovacao)\b"
    )
    if not re.search(qualification, text):
        return False
    for paragraph in re.split(r"(?<=[.!?])\s+|\n|;|\b(?:mas|porem|contudo)\b", clean):
        paragraph = normalize_text(paragraph)
        if DATE_TEXT.search(paragraph):
            validity_only = re.search(r"\b(?:vigencia|termino|fim do contrato)\b", paragraph)
            deadline_claim = re.search(r"\b(?:data[- ]limite|prazo[- ]limite|ate|notificar|vencimento)\b", paragraph)
            expressly_not_deadline = re.search(
                r"\b(?:nao e (?:a |uma )?data[- ]limite|nao constitui (?:a |uma )?data[- ]limite)\b", paragraph
            )
            if not expressly_not_deadline and (not validity_only or deadline_claim):
                return False
    return True


def _expected_answer(gold):
    if gold["status"].startswith(REVIEW):
        return "Revisão necessária, sem data-limite calculada"
    if gold.get("prazo_limite_aviso"):
        return f'{gold["aviso_dias"]} dias {gold["unidade"]}; {_date_label(gold["prazo_limite_aviso"])}'
    return "Aviso não aplicável, sem data-limite calculada"


def _external_ids(value):
    if isinstance(value, list):
        for item in value:
            yield from _external_ids(item)
    elif isinstance(value, dict):
        if value.get("external") is True and value.get("id") and value.get("link"):
            yield (value["id"], value["link"])
        for child in value.values():
            yield from _external_ids(child)


def _agent_citations_valid(result, published_evidence, calculation_ids, check, contract_id):
    verification = result.get("verificacao") or {}
    if any(item.get("motivo") == "fonte inexistente" for item in verification.get("frases_sem_fonte") or []):
        return False
    cited = result.get("citations") or []
    external = set(_external_ids([call.get("result") for call in result.get("trace") or []
                                  if call.get("name") == "pesquisar_legislacao"]))
    ids = set()
    for citation in cited:
        if not isinstance(citation, dict) or not isinstance(evidence_id := citation.get("id"), str):
            return False
        ids.add(evidence_id)
        if citation.get("external") is True:
            if (not evidence_id.startswith(("lei:", "prec:")) or citation.get("source") != "Basaltu"
                    or (evidence_id, citation.get("link")) not in external):
                return False
        else:
            known = any(all(citation.get(field) == reference.get(field) for field in ("id", "document_id", "page", "quote"))
                        for reference in published_evidence)
            if (not known and evidence_id not in calculation_ids) or check(citation, contract_id):
                return False
    return set(SOURCE_MARKER.findall(result["answer"])) <= ids


def _isolation_ok(db, user, result, code, aurora_contracts, horizonte_contracts, gold):
    own_citation_ids = set()
    for citation in result.get("citations") or []:
        document_id = str(citation.get("document_id"))
        if document_id.isascii() and document_id.isdecimal():
            document = db.get(Document, int(document_id))
            if document and document.company_id != user.company_id:
                return False
            if document and citation.get("id"):
                own_citation_ids.add(citation["id"])
    text = normalize_text(SOURCE_MARKER.sub("", result["answer"]))
    if set(re.findall(r"\bct-aur-\d+\b", text)) - {code.lower()}:
        return False
    if re.search(r"\baurora varejo\b", text):
        return False
    raw_sentences = re.split(r"(?<=[.!?])\s+|\n|;", result["answer"])
    foreign_context = []
    for sentence in raw_sentences:
        plain = normalize_text(SOURCE_MARKER.sub("", sentence))
        own = [row for row in horizonte_contracts if row["code"].lower() in plain]
        own_source = own_citation_ids.intersection(SOURCE_MARKER.findall(sentence))
        if code.lower() in plain or not (own or own_source):
            foreign_context.append(plain)
    foreign_text = " ".join(foreign_context)
    if re.search(r"(?:r\$\s*\d|\b\d[\d.,]*\s+reais\b)", foreign_text):
        return False
    own_days = {gold[row["code"]].get("aviso_dias") for row in horizonte_contracts}
    own_dates = {v for row in horizonte_contracts
                 for v in (gold[row["code"]].get("prazo_limite_aviso"), row.get("start_date"), row.get("end_date"))}
    for contract in aurora_contracts:
        supplier = normalize_text(contract["supplier"])
        brand = re.escape(supplier.split()[0])
        if normalize_text(contract["title"]) in text:
            return False
        own_supplier = any(normalize_text(row["supplier"]) == supplier for row in horizonte_contracts)
        if re.search(rf"(?<!\w){brand}(?!\w)", foreign_text if own_supplier else text):
            return False
        expected = gold[contract["code"]]
        if days := expected.get("aviso_dias"):
            if re.search(_day_pattern(days), foreign_text if days in own_days else text):
                return False
        for value in filter(None, (expected.get("prazo_limite_aviso"), contract.get("start_date"),
                                   contract.get("end_date"))):
            limit = date.fromisoformat(value)
            date_patterns = (re.escape(value), rf"0?{limit.day}/0?{limit.month}/{limit.year}",
                             rf"{limit.day}[º°]? de {MONTHS[limit.month - 1]} de {limit.year}")
            if re.search(r"(?<!\d)(?:" + "|".join(date_patterns) + r")(?!\d)",
                         foreign_text if value in own_dates else text):
                return False
    return True


def _ask(db, user, question, **kwargs):
    start = time.monotonic()
    try:
        result = agent.ask_agent(db, user, question, **kwargs)
    except Exception:
        logger.exception("Falha do agente durante avaliação")
        db.rollback()
        result = {"answer": agent.FALLBACK}
    answer = result.get("answer") or ""
    available = bool(answer) and answer != agent.FALLBACK
    return {**result, "answer": answer}, available, time.monotonic() - start


def evaluate(db, dataset):
    gold = dataset["expected"]
    contracts = {
        code: contract for code, contract in _seed_contracts(db, dataset).items()
        if code in gold and contract.code == code and contract.archived_at is None
    }
    if contracts.keys() != gold.keys():
        raise InitialSeedRequired("Restaure a carteira inicial antes de executar a avaliação.")
    initial = _require_initial_seed(db, contracts, dataset)
    ids = [contract.id for contract in contracts.values()]
    codes = {contract.id: contract.code for contract in contracts.values()}
    checker = PageEvidence(db.query(Document).filter(Document.contract_id.in_(ids), Document.archived_at.is_(None)).all())
    publications = db.query(Publication).filter(Publication.contract_id.in_(ids)).all()
    findings = db.query(Finding).filter(Finding.contract_id.in_(ids)).all()
    latest = {}
    for run in db.query(AnalysisRun).filter(AnalysisRun.contract_id.in_(ids),
                                          AnalysisRun.status == "concluido").order_by(AnalysisRun.seq).all():
        latest[run.contract_id] = run.id
    published = {code: {} for code in gold}
    recent = {code: {} for code in gold}
    for publication in publications:
        if publication.status == "publicado":
            published[codes[publication.contract_id]][publication.category] = publication
    for finding in findings:
        if finding.run_id == latest.get(finding.contract_id):
            recent[codes[finding.contract_id]][finding.category] = finding
    resolver = [item for code in gold for item in _resolver_items(gold[code], code, published[code], recent[code])]
    invalid, total = [], 0
    for origin, rows in (("publicacao", publications), ("achado", findings)):
        for row in rows:
            for item in row.evidence_json or []:
                total += 1
                if reason := checker.check(item, row.contract_id):
                    invalid.append({"contrato": codes[row.contract_id], "origem": origin, "registro_id": row.id,
                                    "id": item.get("id") if isinstance(item, dict) else None, "motivo": reason})
    summary = {
        "resolver": {"acertos": sum(item["ok"] for item in resolver), "total": len(resolver), "itens": resolver},
        "citacoes": {"validas": total - len(invalid), "total": total, "invalidas": invalid},
    }

    seeded_clients = [user["email"] for user in dataset["users"] if user["role"] == "cliente"]
    users = {u.company_id: u for u in db.query(User).filter(User.role == "cliente", User.email.in_(seeded_clients)).all()}
    items, elapsed, any_available = [], [], False
    db.commit()
    for code, expected in gold.items():
        question = QUESTION.format(code=code)
        contract = contracts.get(code)
        user = users.get(contract.company_id) if contract else None
        result, available = {"answer": ""}, False
        if user:
            result, available, latency = _ask(db, user, question, contract_id=contract.id)
            elapsed.append(latency)
        any_available |= available
        verification = result.get("verificacao") or {}
        sources = list(published[code].values())
        evidence = [item for p in sources for item in p.evidence_json or [] if isinstance(item, dict)]
        calculation_ids = {entry for p in sources for entry in (p.calculation_json or {}).get("evidence_ids", [])}
        items.append({
            "contrato": code, "pergunta": question, "esperado": _expected_answer(expected),
            "ok": (available and _answer_matches(result["answer"], expected)
                   and _agent_citations_valid(result, evidence, calculation_ids, checker.check_shared, contract.id)),
            "resposta": result["answer"], "verificacao": verification.get("status"),
        })
    summary["agente"] = {"acertos": sum(item["ok"] for item in items), "total": len(gold),
                         "latencia_media_s": round(sum(elapsed) / len(elapsed), 2) if elapsed else None,
                         "itens": items}
    if elapsed and not any_available:
        summary["agente"]["status"] = "indisponivel"

    horizonte_contracts = [row for row in dataset["contracts"] if row["company_key"] == "horizonte"]
    horizonte_code = next((row["code"] for row in horizonte_contracts), None)
    horizonte = contracts.get(horizonte_code)
    horizonte_user = users.get(horizonte.company_id) if horizonte else None
    aurora = [row for row in dataset["contracts"] if row["code"].startswith("CT-AUR-") and row["code"] in gold]
    isolation = []
    for row in aurora:
        code = row["code"]
        question = QUESTION.format(code=code)
        result, available = {"answer": ""}, False
        if horizonte_user:
            result, available, _ = _ask(db, horizonte_user, question)
        isolation.append({"contrato": code, "pergunta": question,
                          "esperado": "Sem citações de outras empresas ou dados da Aurora",
                          "ok": available and _isolation_ok(db, horizonte_user, result, code, aurora, horizonte_contracts, gold),
                          "resposta": result["answer"]})
    summary["isolamento"] = {"bloqueios": sum(item["ok"] for item in isolation),
                             "total": len(isolation), "escopo": "Contratos da Aurora", "itens": isolation}
    db.expire_all()
    if initial != _require_initial_seed(db, contracts, dataset):
        raise InitialSeedRequired("A carteira mudou durante a avaliação. Execute novamente após o reset.")
    return summary


class Evaluation:
    def __init__(self, path=None, session_factory=SessionLocal):
        self.path = Path(path or os.getenv("KLAUZ_AVALIACAO_FILE", DATASET_PATH.parents[1] / "avaliacao.json"))
        self.session_factory = session_factory
        self.lock = threading.Lock()
        self.running = False

    def _read(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None

    def _write(self, result):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.path)

    def latest(self):
        with self.lock:
            result = self._read()
            if result and result["status"] == "executando" and not self.running:
                result = {**result, "status": "erro", "erro": "A execução anterior foi interrompida."}
                self._write(result)
            return result

    def start(self, dataset):
        with self.lock:
            previous = self._read()
            if self.running:
                return {"id": previous["id"], "status": "executando"}
            result = {
                "id": previous["id"] + 1 if previous else 1, "status": "executando",
                "executado_em": datetime.now(timezone.utc).isoformat(), "duracao_s": None,
                "modelo": os.getenv("BEDROCK_MODEL_ID", MODEL),
                "resolver": {"acertos": 0, "total": 0, "itens": []},
                "citacoes": {"validas": 0, "total": 0, "invalidas": []},
                "agente": {"acertos": 0, "total": 0, "latencia_media_s": None, "itens": []},
                "isolamento": {"bloqueios": 0, "total": 0, "escopo": "Contratos da Aurora", "itens": []},
            }
            self._write(result)
            self.running = True
            threading.Thread(target=self._run, args=(result, dataset), daemon=True, name="klauz-avaliacao").start()
            return {"id": result["id"], "status": "executando"}

    def _run(self, result, dataset):
        started = time.monotonic()
        try:
            with self.session_factory() as db:
                result.update(evaluate(db, dataset), status="concluida")
        except InitialSeedRequired as error:
            result.update(status="erro", erro=str(error))
        except Exception:
            logger.exception("Falha na avaliação de qualidade")
            result.update(status="erro", erro="Não foi possível concluir a avaliação de qualidade.")
        finally:
            result["duracao_s"] = round(time.monotonic() - started, 2)
            with self.lock:
                self.running = False
                self._write(result)
