from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
import json
import re
import unicodedata
from typing import Any


CATEGORIES = (
    "vigencia",
    "renovacao",
    "aviso_nao_renovacao",
    "rescisao",
    "limitacao_responsabilidade",
)
CONFLICT_SENSITIVE = {"vigencia", "renovacao", "aviso_nao_renovacao"}
OCR_REVIEW_REASON = "Texto obtido por OCR — conferir com o original antes de publicar"
SECURITY_ALERT_REASON = "Possível instrução maliciosa no documento"
UNVERIFIED_QUOTE_REASON = "Trecho citado não foi localizado no texto da página."
MISSING_CLAUSE = (
    "Cláusula não localizada nos documentos formalizados — ausência de cláusula "
    "localizada não significa inexistência da obrigação."
)


@dataclass
class ResolvedRule:
    value: Any = None
    status: str = "revisao_necessaria"
    gap_reason: str | None = None
    evidence: list[dict] = field(default_factory=list)
    ignored: list[dict] = field(default_factory=list)
    calculation: dict | None = None

    def to_dict(self):
        return asdict(self)


def _get(obj: Any, key: str, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _quote_verified(fact):
    return _get(fact, "quote_verified", False) is True


def _date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _document_id(document):
    return _get(document, "id", _get(document, "key"))


def _value(fact):
    result = _get(fact, "value_json", _get(fact, "value", {}))
    return result if result is not None else {}


def _as_days(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str):
        match = re.fullmatch(r"\s*(\d+)\s*(?:dias?)?\s*", value, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def _first_value(values, *keys):
    for value in values:
        for key in keys:
            candidate = value.get(key)
            if candidate is not None and candidate != "":
                return candidate
    return None


def _summary_values(facts):
    summaries = []
    for fact in facts:
        value = _value(fact)
        summary = value.get("resumo", value.get("summary"))
        if isinstance(summary, str) and summary.strip() and summary.strip() not in summaries:
            summaries.append(summary.strip())
    return summaries


def _cure_days(values, summaries):
    direct = _as_days(_first_value(values, "prazo_cura_dias", "cura_dias"))
    if direct is not None:
        return direct
    for summary in summaries:
        match = re.search(
            r"(?:não\s+sanad[oa]|prazo\s+de\s+cura|prazo\s+para\s+sanar|saneamento)"
            r"[^0-9]{0,40}(\d{1,3})\s*(?:\([^)]*\)\s*)?dias?",
            summary,
            re.IGNORECASE,
        )
        if match:
            return int(match.group(1))
    return None


def _unit(values, summaries):
    units = set()
    for value in values:
        raw = value.get("unidade", value.get("unit"))
        normalized = _normalize(raw)
        if normalized in ("corridos", "uteis"):
            units.add(normalized)
    for summary in summaries:
        match = re.search(r"\bdias\s+(corridos|úteis|uteis)\b", summary, re.IGNORECASE)
        if match:
            units.add(_normalize(match.group(1)))
    return next(iter(units)) if len(units) == 1 else None


def _cap_base(limit):
    normalized = _normalize(limit)
    months = re.search(r"ultimos?\s+(\d+)\s*(?:\([^)]*\)\s*)?mes(?:es)?", normalized)
    if months and ("pago" in normalized or "pagamento" in normalized):
        return f"valor pago nos últimos {months.group(1)} meses"
    installments = re.search(r"(\d+)\s*(?:\([^)]*\)\s*)?mensalidades", normalized)
    if installments:
        return f"{installments.group(1)} mensalidades"
    invoices = re.search(r"(\d+)\s*(?:\([^)]*\)\s*)?ultimas?\s+faturas", normalized)
    if invoices:
        return f"{invoices.group(1)} últimas faturas"
    if "valor anual do contrato" in normalized:
        return "valor anual do contrato"
    if "valor do contrato" in normalized:
        return "valor do contrato"
    if "valor do pedido" in normalized:
        return "valor do pedido"
    return None


def _limit_number(direct, text):
    if isinstance(direct, (int, float)) and not isinstance(direct, bool):
        return direct
    match = re.search(r"R\$\s*(\d[\d.]*)(?:,(\d{1,2}))?", text, re.IGNORECASE)
    if not match:
        return None
    whole = int(match.group(1).replace(".", ""))
    cents = int((match.group(2) or "0").ljust(2, "0"))
    return whole + cents / 100


def _structured_value(category, facts):
    values = [_value(fact) for fact in facts]
    summaries = _summary_values(facts)
    if category == "rescisao":
        notice = _as_days(_first_value(
            values, "aviso_rescisao_dias", "aviso_dias", "notice_days"
        ))
        if notice is None:
            for summary in summaries:
                match = re.search(
                    r"aviso\s+pr[eé]vio[^0-9]{0,35}(\d{1,3})\s*"
                    r"(?:\([^)]*\)\s*)?dias?",
                    summary,
                    re.IGNORECASE,
                )
                if match:
                    notice = int(match.group(1))
                    break
        multa = _first_value(values, "multa", "penalty")
        if multa is None:
            multa = next(
                (
                    summary for summary in summaries
                    if re.search(r"\b(?:multa|penalidade)\b", summary, re.IGNORECASE)
                ),
                None,
            )
        return {
            "prazo_cura_dias": _cure_days(values, summaries),
            "aviso_rescisao_dias": notice,
            "unidade": _unit(values, summaries),
            "multa": str(multa) if multa is not None else None,
            "resumo": "; ".join(summaries) or "Rescisão não localizada nos fatos extraídos.",
        }, None
    if category == "limitacao_responsabilidade":
        if not values:
            return {
                "tipo": "nao_localizado",
                "base": None,
                "valor": None,
                "resumo": "Limitação de responsabilidade não localizada nos fatos extraídos.",
            }, None
        selected = next(
            (
                value for value in reversed(values)
                if any(value.get(key) not in (None, "", []) for key in (
                    "limite", "limit", "cap", "base", "valor", "tipo",
                ))
            ),
            values[-1],
        )
        limit = selected.get("limite") or selected.get("limit") or selected.get("cap")
        limit_text = str(limit or "")
        limit_summary = " ".join(summaries)
        normalized_limit = _normalize(limit_text or limit_summary)
        explicit_kind = selected.get("tipo")
        if explicit_kind in ("teto", "sem_limite", "nao_localizado"):
            kind = explicit_kind
        elif any(term in normalized_limit for term in (
            "sem limite", "sem teto", "ilimitada", "ilimitado", "nao ha limite",
        )):
            kind = "sem_limite"
        elif (
            limit_text or selected.get("base") or selected.get("valor") is not None
            or any(term in _normalize(limit_summary) for term in (
                "responsabilidade limitada", "limitada ao valor", "teto de responsabilidade",
            ))
        ):
            kind = "teto"
        else:
            kind = "nao_localizado"
        exceptions = []
        for value in values:
            exception = value.get("excecoes", value.get("exceptions"))
            candidates = exception if isinstance(exception, list) else [exception]
            for candidate in candidates:
                if isinstance(candidate, str) and candidate.strip() and candidate.strip() not in exceptions:
                    exceptions.append(candidate.strip())
        summary = "; ".join(summaries)
        if exceptions:
            exception_summary = "Exceções: " + "; ".join(exceptions)
            if exception_summary not in summary:
                summary = f"{summary}; {exception_summary}" if summary else exception_summary
        raw_base = selected.get("base")
        amount = _limit_number(selected.get("valor"), limit_text)
        gap = None
        if kind == "teto" and amount is None and re.search(r"R\$", limit_text, re.IGNORECASE):
            gap = "Valor monetário do limite de responsabilidade não identificado."
        return {
            "tipo": kind,
            "base": str(raw_base) if raw_base else _cap_base(limit_text),
            "valor": amount,
            "resumo": summary or "Limitação de responsabilidade não localizada nos fatos extraídos.",
        }, gap
    return (_value(facts[-1]) if facts else None), None


def _normalize(value):
    normalized = unicodedata.normalize("NFD", str(value or "")).casefold()
    return " ".join(
        "".join(char for char in normalized if unicodedata.category(char) != "Mn").split()
    )


def _amendment_number(value):
    match = re.search(r"\baditivo\s*n[º°o.]*\s*(\d+)", str(value or ""), re.IGNORECASE)
    return int(match.group(1)) if match else None


def _targets_other_contract(target, code):
    if not target or not code:
        return False
    return not re.search(rf"(?<!\w){re.escape(str(code))}(?!\w)", str(target), re.IGNORECASE)


def _stable_value(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _conflict_value(category, value):
    if category == "vigencia":
        fields = ("data_inicio", "data_termino", "prazo_meses")
        aliases = ("start_date", "end_date", "term_months")
        return tuple(value.get(key, value.get(alias)) for key, alias in zip(fields, aliases))
    if category == "renovacao":
        return value.get("renovacao_automatica", value.get("auto_renewal"))
    if category == "aviso_nao_renovacao":
        return (
            value.get("dias", value.get("notice_days")),
            value.get("unidade", value.get("unit")),
        )
    return None


def _has_conflict(category, facts):
    if category not in CONFLICT_SENSITIVE:
        return False
    values = [_conflict_value(category, _value(fact)) for fact in facts]
    if category == "renovacao":
        values = [(value,) for value in values]
    for index in range(max((len(value) for value in values), default=0)):
        known_values = {
            _stable_value(value[index])
            for value in values
            if index < len(value) and value[index] not in (None, "", [])
        }
        if len(known_values) > 1:
            return True
    return False


def _notice_days(value):
    return value.get("dias", value.get("notice_days"))


def _notice_unit(value):
    return value.get("unidade", value.get("unit"))


def _renewal_enabled(value):
    return value.get("renovacao_automatica", value.get("auto_renewal"))


def _is_formal(document):
    status = _get(document, "formal_status", _get(document, "formalizado"))
    return status is True or status in ("formalizado", "assinado")


def _evidence(document, fact):
    document_id = _document_id(document)
    page = int(_get(fact, "page", 1) or 1)
    clause = _get(fact, "clause_ref", _get(fact, "clausula", f"p.{page}")) or f"p.{page}"
    return {
        "id": f"{document_id}:{page}:{clause}",
        "document_id": document_id,
        "document_title": _get(document, "title", _get(document, "filename", "Documento")),
        "document_kind": _get(document, "kind"),
        "page": page,
        "clause_ref": clause,
        "quote": _get(fact, "quote", _get(fact, "trecho", "")),
        "quote_verified": bool(_get(fact, "quote_verified", False)),
    }


def resolve(contract, documents, facts, links):
    """Resolve document facts without model calls or dependence on upload ordering."""
    contract_id = _get(contract, "id", _get(contract, "key"))
    company_id = _get(contract, "company_id", _get(contract, "company_key"))
    code = _get(contract, "code", "")
    codes = [code, *(_get(contract, "previous_codes") or [])]
    date_overrides = _get(contract, "date_overrides") or []
    fact_by_doc: dict[Any, list] = {}
    for fact in facts:
        if (_get(fact, "category", _get(fact, "categoria")) == "vigencia"
                and _value(fact).keys() <= {"titulo", "fornecedor"} and _value(fact)):
            continue
        fact_by_doc.setdefault(_get(fact, "document_id", _get(fact, "document_key")), []).append(fact)
    link_by_doc = {
        _get(link, "document_id", _get(link, "document_key")): link for link in links
    }
    ocr_document_ids = {
        str(_document_id(document)) for document in documents if _get(document, "ocr", False)
    }

    eligible = []
    mismatch_documents = []
    ignored_global = []
    conflicts: dict[str, list[str]] = {category: [] for category in CATEGORIES}
    for document in documents:
        if _get(document, "contract_id", _get(document, "contract_key")) != contract_id:
            continue
        if _get(document, "company_id", _get(document, "company_key")) != company_id:
            continue
        if _get(document, "processing_status", "concluido") != "concluido":
            continue
        kind = _get(document, "kind", _get(document, "tipo"))
        formal = _get(document, "formal_status", _get(document, "formalizado"))
        warning = _get(document, "extraction_warning")
        if warning:
            mismatch_documents.append((document, warning))
            continue
        if kind == "minuta" or formal in ("minuta", False) or (
            kind == "contrato" and not _is_formal(document)
        ):
            ignored_global.append(
                {"document_id": _document_id(document), "reason": "minuta/proposta não formalizada"}
            )
            continue
        eligible.append(document)

    bases = [d for d in eligible if _get(d, "kind", _get(d, "tipo")) == "contrato"]
    amendments = [d for d in eligible if _get(d, "kind", _get(d, "tipo")) == "aditivo"]
    bases.sort(key=lambda d: (_date(_get(d, "effective_date", _get(d, "data_vigencia"))) or date.min,
                              str(_document_id(d))))
    base = bases[0] if bases else None
    applied = []

    for amendment in amendments:
        did = _document_id(amendment)
        link = link_by_doc.get(did)
        target = _get(link, "target_contract_code") if link else _get(amendment, "target_contract_code")
        amendment_facts = fact_by_doc.get(did, [])
        affected = {_get(f, "category", _get(f, "categoria")) for f in amendment_facts}
        if not affected and link:
            affected.update(_get(link, "categories_changed", []) or [])
        if all(_targets_other_contract(target, known_code) for known_code in codes):
            if not affected:
                affected = set(CATEGORIES)
            ignored_global.append({
                "document_id": did,
                "reason": f"aditivo referencia outro contrato ({target})",
            })
            for category in affected:
                if category in conflicts:
                    conflicts[category].append(f"aditivo referencia outro contrato ({target})")
            continue
        if not _is_formal(amendment):
            ignored_global.append({
                "document_id": did,
                "reason": "aditivo não formalizado conforme cadastro do documento",
            })
            for category in affected:
                if category in conflicts:
                    conflicts[category].append(
                        "divergência entre cadastro e formalização identificada no texto"
                    )
            continue
        effective_date = _date(
            _get(link, "effective_date") if link and _get(link, "effective_date") is not None
            else _get(amendment, "effective_date", _get(amendment, "data_vigencia"))
        )
        if effective_date is None:
            ignored_global.append({
                "document_id": did,
                "reason": "aditivo sem data de vigência identificada",
            })
            for category in affected:
                if category in conflicts:
                    conflicts[category].append("aditivo sem data de vigência identificada")
            continue
        applied.append((effective_date, str(did), amendment))

    applied.sort(key=lambda row: (row[0], row[1]))
    grouped_dates: dict[date, dict[str, list]] = {}
    for effective_date, _, document in applied:
        did = _document_id(document)
        for fact in fact_by_doc.get(did, []):
            category = _get(fact, "category", _get(fact, "categoria"))
            if category not in CATEGORIES:
                continue
            grouped_dates.setdefault(effective_date, {}).setdefault(category, []).append(fact)
    for when, by_category in grouped_dates.items():
        for category, category_facts in by_category.items():
            if _has_conflict(category, category_facts):
                conflicts[category].append(
                    f"Conflito entre aditivos com vigência em {when.isoformat()}"
                )

    all_formal_amendments = [
        d for d in eligible
        if _get(d, "kind", _get(d, "tipo")) == "aditivo"
        and _is_formal(d)
        and not all(_targets_other_contract(
            _get(link_by_doc.get(_document_id(d)), "target_contract_code")
            or _get(d, "target_contract_code"),
            known_code,
        ) for known_code in codes)
    ]
    present_numbers = {
        _get(d, "amendment_number", _get(d, "numero_aditivo"))
        for d in all_formal_amendments
        if _get(d, "amendment_number", _get(d, "numero_aditivo")) is not None
    }

    def missing_references(document, doc_facts):
        references = set(_get(document, "documents_referenced", []) or [])
        references.update(_get(document, "documents_referenced_missing", []) or [])
        for fact in doc_facts:
            if not _quote_verified(fact):
                continue
            references.update(_get(fact, "references_missing", []) or [])
            remete_a = _value(fact).get("remete_a")
            if remete_a:
                references.add(remete_a)
        missing = set()
        for reference in references:
            number = _amendment_number(reference)
            if number is not None and number not in present_numbers:
                missing.add(reference)
        return missing

    for document, warning in mismatch_documents:
        affected = {
            _get(f, "category", _get(f, "categoria"))
            for f in fact_by_doc.get(_document_id(document), [])
        }
        link = link_by_doc.get(_document_id(document))
        if link:
            affected.update(_get(link, "categories_changed", []) or [])
        if not affected:
            affected = set(CATEGORIES)
        ignored_global.append({"document_id": _document_id(document), "reason": warning})
        for category in affected:
            if category in conflicts:
                conflicts[category].append(warning)
    output = {}
    for category in CATEGORIES:
        rule = ResolvedRule(ignored=list(ignored_global))
        value_gap = None
        if category in ("rescisao", "limitacao_responsabilidade"):
            rule.value, value_gap = _structured_value(category, [])
        chain: list[dict] = []
        base_facts = []
        if base:
            all_base_facts = [
                fact for fact in fact_by_doc.get(_document_id(base), [])
                if _get(fact, "category", _get(fact, "categoria")) == category
            ]
            if any(not _quote_verified(fact) for fact in all_base_facts):
                rule.gap_reason = UNVERIFIED_QUOTE_REASON
            base_facts = [fact for fact in all_base_facts if _quote_verified(fact)]
        if base_facts:
            if _has_conflict(category, base_facts):
                conflicts[category].append("Conflito entre fatos do contrato-base.")
            base_facts.sort(key=lambda fact: (
                int(_get(fact, "page", 1) or 1), str(_get(fact, "clause_ref", ""))
            ))
            chain.extend(_evidence(base, item) for item in base_facts)
            rule.value, value_gap = _structured_value(category, base_facts)

        applicable_facts = list(base_facts)
        for _, _, amendment in applied:
            did = _document_id(amendment)
            all_candidates = [
                fact for fact in fact_by_doc.get(did, [])
                if _get(fact, "category", _get(fact, "categoria")) == category
            ]
            if any(not _quote_verified(fact) for fact in all_candidates):
                rule.gap_reason = UNVERIFIED_QUOTE_REASON
            candidates = [fact for fact in all_candidates if _quote_verified(fact)]
            if not candidates:
                continue
            candidates.sort(key=lambda fact: (
                int(_get(fact, "page", 1) or 1), str(_get(fact, "clause_ref", ""))
            ))
            chain.extend(_evidence(amendment, item) for item in candidates)
            applicable_facts.extend(candidates)
            rule.value, value_gap = _structured_value(category, candidates)
            if _has_conflict(category, candidates):
                conflicts[category].append("Conflito entre fatos do aditivo.")

        relevant_references = set()
        for fact in applicable_facts:
            relevant_references.update(_get(fact, "references_missing", []) or [])
            remete_a = _value(fact).get("remete_a")
            if remete_a:
                relevant_references.add(remete_a)
        for document in ([base] if base else []) + [row[2] for row in applied]:
            doc_facts = [
                fact for fact in fact_by_doc.get(_document_id(document), [])
                if _get(fact, "category", _get(fact, "categoria")) == category
            ]
            absent = relevant_references.intersection(missing_references(document, doc_facts))
            if absent:
                reference = sorted(map(str, absent))[0]
                rule.gap_reason = (
                    f"Prazo remetido a {reference}, documento não encontrado entre os formalizados"
                )

        if conflicts[category]:
            if not rule.gap_reason:
                rule.gap_reason = "; ".join(dict.fromkeys(conflicts[category]))
        if not applicable_facts:
            rule.gap_reason = rule.gap_reason or MISSING_CLAUSE
        rule.gap_reason = rule.gap_reason or value_gap
        rule.evidence = list(reversed(chain))
        if any(str(item.get("document_id")) in ocr_document_ids for item in rule.evidence):
            rule.gap_reason = OCR_REVIEW_REASON
        rule.status = "revisao_necessaria" if rule.gap_reason else "aguardando_revisao"
        output[category] = rule

    if date_overrides:
        vigencia = output["vigencia"]
        dates = dict(vigencia.value or {})
        for field, key in (("start_date", "data_inicio"), ("end_date", "data_termino")):
            if field in date_overrides:
                value = _date(_get(contract, field))
                dates[key] = value.isoformat() if value else None
        vigencia.value = dates

    renewal = output["renovacao"].value or {}
    notice = output["aviso_nao_renovacao"].value or {}
    if _renewal_enabled(renewal) is True:
        vigencia = output["vigencia"].value or {}
        end_date = _date(vigencia.get("data_termino")) if "end_date" in date_overrides else (
            _date(vigencia.get("data_termino")) or _date(_get(contract, "end_date"))
        )
        notice_days = _notice_days(notice)
        unit = _notice_unit(notice)
        if end_date and isinstance(notice_days, int) and not isinstance(notice_days, bool) and unit == "corridos":
            result = end_date - timedelta(days=notice_days)
            end_date_sources = [] if "end_date" in date_overrides else output["vigencia"].evidence
            evidence_ids = list(dict.fromkeys(
                e["id"] for e in (
                    end_date_sources
                    + output["renovacao"].evidence
                    + output["aviso_nao_renovacao"].evidence
                )
            ))
            output["aviso_nao_renovacao"].calculation = {
                "data_base": end_date.isoformat(),
                "antecedencia": notice_days,
                "unidade": "corridos",
                "resultado": result.isoformat(),
                "evidence_ids": evidence_ids,
            }
        elif unit == "uteis":
            output["aviso_nao_renovacao"].status = "revisao_necessaria"
            output["aviso_nao_renovacao"].gap_reason = "dias úteis exigem revisão manual"
        elif unit not in ("corridos", "uteis"):
            output["aviso_nao_renovacao"].status = "revisao_necessaria"
            output["aviso_nao_renovacao"].gap_reason = (
                output["aviso_nao_renovacao"].gap_reason or "Unidade do prazo não identificada."
            )
        elif notice_days is None and not notice.get("remete_a"):
            output["aviso_nao_renovacao"].status = "revisao_necessaria"
            output["aviso_nao_renovacao"].gap_reason = (
                output["aviso_nao_renovacao"].gap_reason or "Prazo de aviso não identificado."
            )
    elif _renewal_enabled(renewal) is False and _notice_days(notice) is None:
        marker = _normalize(notice.get("marco", ""))
        if marker.startswith("nao aplicavel"):
            if output["aviso_nao_renovacao"].gap_reason in (None, MISSING_CLAUSE):
                output["aviso_nao_renovacao"].gap_reason = None
                output["aviso_nao_renovacao"].status = "aguardando_revisao"
    return output
