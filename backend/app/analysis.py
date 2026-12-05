import json

from .resolver import CATEGORIES


def same_publication(rule, publication):
    if publication is None:
        return False
    value = publication.get("value_json", publication.get("value"))
    evidence = publication.get("evidence_json", publication.get("evidence", []))
    ids = [item.get("id") for item in evidence]
    return (
        rule.value == value and [item.get("id") for item in rule.evidence] == ids
        and ("calculation_json" not in publication or rule.calculation == publication["calculation_json"])
    )


def prepare_findings(run_seq, latest_seq, resolved, publications):
    """Return serializable findings, suppressing stale and identical results."""
    if run_seq != latest_seq:
        return {"superseded": True, "findings": []}
    rows = []
    for category in CATEGORIES:
        rule = resolved[category]
        publication = publications.get(category)
        identical = same_publication(rule, publication)
        rows.append({
            "category": category,
            "value_json": rule.value,
            "status": "revisado" if identical else rule.status,
            "gap_reason": rule.gap_reason,
            "evidence_json": rule.evidence,
            "ignored_json": rule.ignored,
            "publication_id": publication.get("id") if identical else None,
            "calculation_json": rule.calculation,
        })
    return {"superseded": False, "findings": rows}


def stable_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
