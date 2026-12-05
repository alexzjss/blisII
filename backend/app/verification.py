import re
import unicodedata


_MARKER = re.compile(r"\[\[fonte:([^\]]+)\]\]", re.IGNORECASE)
_REFERENCE_PATTERNS = (
    re.compile(
        r"\b(?P<norma>(?:c[oó]digo\s+(?:civil|de\s+processo\s+civil|de\s+defesa\s+do\s+consumidor)"
        r"|constitui[cç][aã]o(?:\s+federal)?|lei(?:\s+(?:n[ºo°.]*)?\s*[\d./-]+)?))"
        r"\s*,?\s*art(?:igo)?\.?\s*(?P<artigo>\d+[a-z]?)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bart(?:igo)?\.?\s*(?P<artigo>\d+[a-z]?)\s+(?:do|da)\s+"
        r"(?P<norma>(?:c[oó]digo\s+(?:civil|de\s+processo\s+civil|de\s+defesa\s+do\s+consumidor)"
        r"|constitui[cç][aã]o(?:\s+federal)?|lei(?:\s+(?:n[ºo°.]*)?\s*[\d./-]+)?))",
        re.IGNORECASE,
    ),
)
_FACTUAL = re.compile(
    r"\d|r\$|%|\b(?:art(?:igo)?\.?|lei|c[oó]digo|s[uú]mula|decreto|constitui[cç][aã]o|"
    r"cl[aá]usula|contrato|renova[cç][aã]o|aviso|prazo|vig[eê]ncia|rescis[aã]o|"
    r"responsabilidade|multa|limita[cç][aã]o|dias?|meses?|anos?)\b",
    re.IGNORECASE,
)
_CAVEAT = re.compile(
    r"\b(?:recomendo|sugiro|encaminhe|encaminhar|an[aá]lise pelo escrit[oó]rio|"
    r"refer[eê]ncia geral|n[aã]o [eé] parecer|n[aã]o encontrei regra espec[ií]fica|"
    r"a pesquisa n[aã]o encontrou)\b",
    re.IGNORECASE,
)


def _normalize(value):
    text = unicodedata.normalize("NFD", str(value or "").lower())
    return "".join(char for char in text if unicodedata.category(char) != "Mn")


def _sentences(answer):
    sentences = []
    for line in (answer or "").splitlines() or [answer or ""]:
        start = 0
        index = 0
        while index < len(line):
            char = line[index]
            if char not in ".!?":
                index += 1
                continue
            if index + 1 < len(line) and not line[index + 1].isspace():
                index += 1
                continue
            prefix = line[start:index + 1].strip()
            if char == "." and prefix.lower().endswith("art."):
                index += 1
                continue
            if char == "." and re.fullmatch(r"\d+\.", prefix):
                index += 1
                continue
            end = index + 1
            citation_suffix = re.match(r"(?:\s*\[\[fonte:[^\]]+\]\])+",
                                       line[end:], re.IGNORECASE)
            if citation_suffix:
                end += citation_suffix.end()
            piece = line[start:end].strip()
            if piece:
                sentences.append(piece)
            start = end
            index = end
        tail = line[start:].strip()
        if tail:
            sentences.append(tail)
    return sentences


def _walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _returned_sources(tool_calls):
    sources = set()
    for call in tool_calls or []:
        for item in _walk(call.get("result", {})):
            evidence_id = item.get("id")
            if evidence_id and (
                item.get("external") is True
                or item.get("document_id") is not None
                or isinstance(item.get("quote"), str)
            ):
                sources.add(str(evidence_id))
            calculation = item.get("calculation")
            if isinstance(calculation, dict):
                sources.update(
                    str(evidence_id)
                    for evidence_id in calculation.get("evidence_ids", []) or []
                    if evidence_id
                )
            sources.update(
                str(evidence_id)
                for evidence_id in item.get("evidence_ids", []) or []
                if evidence_id
            )
    return sources


def _norma_key(value):
    normalized = _normalize(value)
    aliases = {
        "codigo civil": ("lei", "10406", "02"),
        "codigo de processo civil": ("lei", "13105", "15"),
        "codigo de defesa do consumidor": ("lei", "8078", "90"),
    }
    for alias, canonical in aliases.items():
        if alias in normalized:
            return canonical
    numbers = re.findall(r"\d+", normalized)
    if numbers:
        if len(numbers) > 1 and len(numbers[0]) <= 2 and len(numbers[1]) >= 3:
            number = numbers[0] + numbers[1]
            year = numbers[2][-2:] if len(numbers) > 2 else ""
        else:
            number = numbers[0]
            year = numbers[1][-2:] if len(numbers) > 1 else ""
        return ("lei", number, year)
    return re.sub(r"[^a-z0-9]", "", normalized)


def _article_references(text):
    references = set()
    for pattern in _REFERENCE_PATTERNS:
        for match in pattern.finditer(text):
            references.add((_norma_key(match.group("norma")), _normalize(match.group("artigo"))))
    return references


def _returned_articles(tool_calls):
    returned = set()
    searched = False
    for call in tool_calls or []:
        if "legislacao" not in str(call.get("name", "")).lower():
            continue
        searched = True
        for item in _walk(call.get("result", {})):
            norma = item.get("norma") or item.get("lei")
            artigo = item.get("artigo") or item.get("dispositivo") or item.get("art")
            if norma and artigo:
                article_number = re.search(r"\d+[a-z]?", _normalize(artigo))
                if article_number:
                    returned.add((_norma_key(norma), article_number.group(0)))
    return searched, returned


def _is_factual(sentence):
    normalized = _normalize(sentence)
    if _CAVEAT.search(normalized) and not re.search(r"\d|r\$|%|art(?:igo)?\.?", normalized):
        return False
    return bool(_FACTUAL.search(normalized))


def verify_answer(answer, tool_calls):
    answer = str(answer or "")
    valid_sources = _returned_sources(tool_calls)
    searched_law, returned_articles = _returned_articles(tool_calls)
    invalid_markers = set()
    for source_id in _MARKER.findall(answer):
        if source_id not in valid_sources:
            invalid_markers.add(source_id)
    clean_answer = _MARKER.sub(
        lambda match: match.group(0) if match.group(1) in valid_sources else "",
        answer,
    )
    clean_answer = re.sub(r"\s+([,.;!?])", r"\1", clean_answer)

    unverified = []
    sentences = _sentences(answer)
    for sentence in sentences:
        markers = _MARKER.findall(sentence)
        missing_marker = any(source_id in invalid_markers for source_id in markers)
        if missing_marker:
            unverified.append({"texto": sentence, "motivo": "fonte inexistente"})
            continue
        if not _is_factual(sentence):
            continue
        references = _article_references(sentence)
        if searched_law and any(reference not in returned_articles for reference in references):
            reason = "artigo não retornado pela pesquisa"
        elif not any(source_id in valid_sources for source_id in markers):
            reason = "afirmação sem fonte"
        else:
            continue
        unverified.append({"texto": sentence, "motivo": reason})

    verification = {
        "status": "parcial" if unverified else "verificada",
        "frases_total": len(sentences),
        "frases_sem_fonte": unverified,
    }
    return clean_answer, verification
