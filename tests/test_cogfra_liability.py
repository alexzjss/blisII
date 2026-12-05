from test_resolver import base_facts, doc, fact, resolve_all


def test_liability_cap_placeholder_requires_correction_without_aborting_analysis():
    category = "limitacao_responsabilidade"
    facts = [item for item in base_facts() if item["category"] != category]
    facts.append(fact("base", category, {"limite": "R$ ..."}))
    docs = [doc("base", "contrato")]
    resolved = resolve_all(docs, facts)

    assert resolved[category].value["valor"] is None
    assert resolved[category].status == "revisao_necessaria"
    assert resolved[category].gap_reason == "Valor monetário do limite de responsabilidade não identificado."
    assert resolved[category].evidence[0]["document_id"] == "base"
    assert resolved["aviso_nao_renovacao"].calculation["antecedencia"] == 30

    docs.append(doc("signed", "aditivo", "2024-06-01"))
    facts.append(fact("signed", category, {"limite": "R$ 1.500,50"}))
    updated = resolve_all(docs, facts)[category]
    assert updated.value["valor"] == 1500.50
    assert updated.status == "aguardando_revisao"
    assert updated.gap_reason is None
