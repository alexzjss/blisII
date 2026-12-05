from datetime import date

from backend.app.analysis import prepare_findings
from backend.app.extraction import quote_range
from backend.app.resolver import CATEGORIES, MISSING_CLAUSE, OCR_REVIEW_REASON, resolve


def doc(key, kind, effective_date="2024-01-01", **kwargs):
    return {
        "id": key,
        "contract_id": 1,
        "company_id": 1,
        "kind": kind,
        "formal_status": "formalizado",
        "effective_date": effective_date,
        "processing_status": "concluido",
        "title": f"Documento {key}",
        **kwargs,
    }


def fact(document_id, category, value, *, verified=True, page=1, clause="Cláusula 5.2", **kwargs):
    return {
        "document_id": document_id,
        "category": category,
        "value": value,
        "quote": "Texto literal da cláusula",
        "page": page,
        "clause_ref": clause,
        "quote_verified": verified,
        **kwargs,
    }


def contract(**kwargs):
    return {"id": 1, "company_id": 1, "code": "CT-A-001", "end_date": "2025-01-30", **kwargs}


def base_facts(notice_unit="corridos"):
    return [
        fact("base", "vigencia", {"start_date": "2024-01-01", "end_date": "2025-01-30"}),
        fact("base", "renovacao", {"auto_renewal": True, "renewal_period_months": 12}),
        fact("base", "aviso_nao_renovacao", {
            "notice_days": 30, "unit": notice_unit, "reference": "antes do término"
        }),
        fact("base", "rescisao", {"summary": "Rescisão mediante aviso", "notice_days": 30}),
        fact("base", "limitacao_responsabilidade", {"summary": "Limitada", "cap": "valor anual"}),
    ]


def resolve_all(documents, facts, links=None, **contract_kwargs):
    return resolve(contract(**contract_kwargs), documents, facts, links or [])


def test_base_notice_30_days_and_deadline_are_resolved():
    result = resolve_all([doc("base", "contrato")], base_facts())
    assert result["aviso_nao_renovacao"].value["notice_days"] == 30
    assert result["aviso_nao_renovacao"].calculation == {
        "data_base": "2025-01-30",
        "antecedencia": 30,
        "unidade": "corridos",
        "resultado": "2024-12-31",
        "evidence_ids": ["base:1:Cláusula 5.2"],
    }


def test_formal_amendment_overrides_base_independent_of_upload_order():
    amendment = doc("aditivo-1", "aditivo", "2024-06-01", amendment_number=1)
    facts = base_facts() + [
        fact("aditivo-1", "aviso_nao_renovacao", {"notice_days": 60, "unit": "corridos"})
    ]
    result = resolve_all([amendment, doc("base", "contrato")], facts)
    rule = result["aviso_nao_renovacao"]
    assert rule.value["notice_days"] == 60
    assert [e["document_id"] for e in rule.evidence] == ["aditivo-1", "base"]
    assert rule.calculation["resultado"] == "2024-12-01"


def test_minuta_is_ignored():
    draft = doc("draft", "aditivo", "2024-07-01", formal_status="minuta")
    result = resolve_all([doc("base", "contrato"), draft], base_facts() + [
        fact("draft", "aviso_nao_renovacao", {"notice_days": 90, "unit": "corridos"})
    ])
    assert result["aviso_nao_renovacao"].value["notice_days"] == 30
    assert result["aviso_nao_renovacao"].ignored == [{
        "document_id": "draft", "reason": "minuta/proposta não formalizada"
    }]


def test_other_contract_aditivo_is_ignored_and_requires_review():
    amendment = doc("foreign", "aditivo", "2024-06-01")
    result = resolve_all(
        [doc("base", "contrato"), amendment],
        base_facts() + [fact("foreign", "aviso_nao_renovacao", {"notice_days": 60, "unit": "corridos"})],
        [{"document_id": "foreign", "target_contract_code": "CT-OTHER"}],
    )
    rule = result["aviso_nao_renovacao"]
    assert rule.value["notice_days"] == 30
    assert rule.status == "revisao_necessaria"
    assert "aditivo referencia outro contrato (CT-OTHER)" in rule.gap_reason
    assert rule.ignored[0]["document_id"] == "foreign"


def test_missing_referenced_amendment_requires_review():
    base = doc(
        "base", "contrato",
        documents_referenced=["Contrato CT-AUR-001", "Anexo I", "Termo Aditivo nº 2"],
    )
    facts = base_facts()
    facts[2] = fact("base", "aviso_nao_renovacao", {
        "dias": None, "unidade": None, "marco": None, "remete_a": "Termo Aditivo nº 2"
    })
    result = resolve_all([base], facts)
    assert result["aviso_nao_renovacao"].status == "revisao_necessaria"
    assert result["aviso_nao_renovacao"].gap_reason == (
        "Prazo remetido a Termo Aditivo nº 2, documento não encontrado entre os formalizados"
    )
    assert result["renovacao"].status == "aguardando_revisao"


def test_remete_a_alone_triggers_missing_amendment_review():
    facts = base_facts()
    facts[2] = fact("base", "aviso_nao_renovacao", {
        "dias": None, "unidade": None, "marco": None, "remete_a": "Aditivo nº 2"
    })
    result = resolve_all([doc("base", "contrato")], facts)
    assert result["aviso_nao_renovacao"].gap_reason == (
        "Prazo remetido a Aditivo nº 2, documento não encontrado entre os formalizados"
    )


def test_foreign_contract_amendment_does_not_satisfy_referenced_number():
    base = doc("base", "contrato", documents_referenced=["Termo Aditivo nº 2"])
    amendment = doc("foreign", "aditivo", "2024-06-01", amendment_number=2)
    facts = base_facts()
    facts[2] = fact("base", "aviso_nao_renovacao", {
        "dias": None, "unidade": None, "marco": None, "remete_a": "Termo Aditivo nº 2"
    })
    result = resolve_all(
        [base, amendment], facts,
        [{"document_id": "foreign", "target_contract_code": "CT-OTHER"}],
    )
    assert result["aviso_nao_renovacao"].gap_reason == (
        "Prazo remetido a Termo Aditivo nº 2, documento não encontrado entre os formalizados"
    )


def test_null_amendment_effective_date_does_not_apply():
    amendment = doc("aditivo", "aditivo", None, amendment_number=1)
    result = resolve_all(
        [doc("base", "contrato"), amendment],
        base_facts() + [fact("aditivo", "aviso_nao_renovacao", {"notice_days": 60, "unit": "corridos"})],
    )
    assert result["aviso_nao_renovacao"].value["notice_days"] == 30
    assert result["aviso_nao_renovacao"].status == "revisao_necessaria"
    assert "sem data de vigência" in result["aviso_nao_renovacao"].gap_reason


def test_same_date_amendment_conflict_requires_review():
    docs = [doc("base", "contrato"), doc("a1", "aditivo", "2024-06-01"),
            doc("a2", "aditivo", "2024-06-01")]
    facts = base_facts() + [
        fact("a1", "aviso_nao_renovacao", {"notice_days": 60, "unit": "corridos"}),
        fact("a2", "aviso_nao_renovacao", {"notice_days": 90, "unit": "corridos"}),
    ]
    rule = resolve_all(docs, facts)["aviso_nao_renovacao"]
    assert rule.status == "revisao_necessaria"
    assert "Conflito entre aditivos" in rule.gap_reason


def test_numeric_facts_conflict_only_on_different_explicit_values():
    facts = base_facts()
    facts[2] = fact(
        "base", "aviso_nao_renovacao", {"dias": 30, "unidade": None},
        clause="Cláusula 3.1",
    )
    facts.append(fact(
        "base", "aviso_nao_renovacao", {"dias": 30, "unidade": "corridos"},
        clause="Cláusula 3.2",
    ))

    rule = resolve_all([doc("base", "contrato")], facts)["aviso_nao_renovacao"]

    assert rule.status == "aguardando_revisao"
    assert rule.value["dias"] == 30
    assert "Conflito" not in (rule.gap_reason or "")


def test_missing_clause_is_a_review_gap():
    result = resolve_all([doc("base", "contrato")], [])
    rule = result["rescisao"]
    assert rule.status == "revisao_necessaria"
    assert rule.gap_reason == MISSING_CLAUSE
    assert all(category in result for category in CATEGORIES)


def test_descriptive_facts_from_distinct_clauses_keep_all_evidence_without_conflict():
    facts = base_facts()
    facts[3] = fact(
        "base", "rescisao",
        {"resumo": "Rescisão imotivada mediante aviso", "aviso_dias": 30},
        clause="Cláusula 5.1",
    )
    facts[4] = fact(
        "base", "limitacao_responsabilidade",
        {"resumo": "Limite financeiro", "limite": "R$ 100.000", "excecoes": []},
        clause="Cláusula 9.1",
    )
    facts.extend([
        fact(
            "base", "rescisao",
            {"resumo": "Rescisão por inadimplemento após notificação", "aviso_dias": None},
            clause="Cláusula 5.2",
        ),
        fact(
            "base", "limitacao_responsabilidade",
            {"resumo": "Exceção por dolo", "limite": None, "excecoes": ["dolo"]},
            clause="Cláusula 9.2",
        ),
    ])
    result = resolve_all([doc("base", "contrato")], facts)

    for category in ("rescisao", "limitacao_responsabilidade"):
        rule = result[category]
        assert rule.status == "aguardando_revisao"
        assert rule.calculation is None
        assert {row["clause_ref"] for row in rule.evidence} == (
            {"Cláusula 5.1", "Cláusula 5.2"}
            if category == "rescisao"
            else {"Cláusula 9.1", "Cláusula 9.2"}
        )
    assert result["rescisao"].value == {
        "prazo_cura_dias": None,
        "aviso_rescisao_dias": 30,
        "unidade": None,
        "multa": None,
        "resumo": "Rescisão imotivada mediante aviso; Rescisão por inadimplemento após notificação",
    }
    assert result["limitacao_responsabilidade"].value == {
        "tipo": "teto",
        "base": None,
        "valor": 100000.0,
        "resumo": "Limite financeiro; Exceção por dolo; Exceções: dolo",
    }


def test_descriptive_rules_use_amendment_precedence_without_conflicts():
    amendment = doc("aditivo", "aditivo", "2024-06-01", amendment_number=1)
    facts = base_facts() + [
        fact("aditivo", "rescisao", {
            "resumo": "Rescisão com aviso prévio de 60 dias corridos",
            "aviso_dias": 60,
        }, clause="Cláusula Primeira"),
        fact("aditivo", "limitacao_responsabilidade", {
            "resumo": "Responsabilidade ilimitada",
            "limite": "sem limite",
        }, clause="Cláusula Segunda"),
    ]
    result = resolve_all([doc("base", "contrato"), amendment], facts)

    assert result["rescisao"].value["aviso_rescisao_dias"] == 60
    assert result["rescisao"].value["unidade"] == "corridos"
    assert result["rescisao"].status == "aguardando_revisao"
    assert result["limitacao_responsabilidade"].value["tipo"] == "sem_limite"
    assert result["limitacao_responsabilidade"].status == "aguardando_revisao"


def test_rescisao_extracts_cure_period_without_calculating_dates():
    result = resolve_all([doc("base", "contrato")], [
        fact("base", "rescisao", {
            "resumo": "Rescisão por descumprimento não sanado em 15 dias após notificação.",
            "aviso_dias": 30,
        }, clause="Cláusula 5.1"),
    ])

    rule = result["rescisao"]
    assert rule.value["prazo_cura_dias"] == 15
    assert rule.value["aviso_rescisao_dias"] == 30
    assert rule.calculation is None


def test_rescisao_preserves_multa_text_from_summary():
    summary = (
        "Rescisão imotivada mediante aviso prévio de 30 dias corridos e "
        "multa equivalente a 10% do saldo devedor."
    )
    rule = resolve_all([doc("base", "contrato")], [
        fact("base", "rescisao", {"resumo": summary, "aviso_dias": 30}),
    ])["rescisao"]

    assert rule.value["multa"] == summary
    assert rule.value["aviso_rescisao_dias"] == 30
    assert rule.value["unidade"] == "corridos"


def test_limitacao_normalizes_last_twelve_months_basis():
    result = resolve_all([doc("base", "contrato")], [
        fact("base", "limitacao_responsabilidade", {
            "resumo": "A responsabilidade fica limitada aos valores pagos.",
            "limite": "valor total pago nos últimos 12 (doze) meses",
            "excecoes": [],
        }, clause="Cláusula 9.1"),
    ])

    rule = result["limitacao_responsabilidade"]
    assert rule.value == {
        "tipo": "teto",
        "base": "valor pago nos últimos 12 meses",
        "valor": None,
        "resumo": "A responsabilidade fica limitada aos valores pagos.",
    }
    assert rule.calculation is None


def test_ocr_evidence_forces_manual_review():
    base = doc("base", "contrato")
    base["ocr"] = True
    result = resolve_all([base], base_facts())

    for rule in result.values():
        if rule.evidence:
            assert rule.status == "revisao_necessaria"
            assert rule.gap_reason == OCR_REVIEW_REASON


def test_business_day_notice_does_not_calculate():
    result = resolve_all([doc("base", "contrato")], base_facts("uteis"))
    rule = result["aviso_nao_renovacao"]
    assert rule.calculation is None
    assert rule.status == "revisao_necessaria"
    assert rule.gap_reason == "dias úteis exigem revisão manual"


def test_unverified_quote_forces_review():
    facts = base_facts()
    facts[1] = fact("base", "renovacao", {"auto_renewal": True}, verified=False)
    result = resolve_all([doc("base", "contrato")], facts)
    assert result["renovacao"].status == "revisao_necessaria"
    assert "não foi localizado" in result["renovacao"].gap_reason
    assert result["renovacao"].evidence == []


def test_unverified_fact_is_not_attached_to_finding():
    facts = base_facts()
    facts[4] = fact(
        "base",
        "limitacao_responsabilidade",
        {"summary": "Limitada", "cap": "valor anual"},
        verified=False,
        clause="6.1.",
    )
    resolved = resolve_all([doc("base", "contrato")], facts)

    findings = prepare_findings(1, 1, resolved, {})["findings"]
    finding = next(row for row in findings if row["category"] == "limitacao_responsabilidade")

    assert finding["evidence_json"] == []
    assert finding["status"] == "revisao_necessaria"
    assert finding["gap_reason"] == "Trecho citado não foi localizado no texto da página."


def test_stale_run_does_not_write_findings():
    resolved = resolve_all([doc("base", "contrato")], base_facts())
    outcome = prepare_findings(2, 3, resolved, {})
    assert outcome == {"superseded": True, "findings": []}


def test_identical_rerun_links_publication_without_pending_finding():
    resolved = resolve_all([doc("base", "contrato")], base_facts())
    rule = resolved["aviso_nao_renovacao"]
    publication = {
        "id": 42,
        "value_json": rule.value,
        "evidence_json": rule.evidence,
    }
    outcome = prepare_findings(3, 3, resolved, {"aviso_nao_renovacao": publication})
    finding = next(x for x in outcome["findings"] if x["category"] == "aviso_nao_renovacao")
    assert finding["status"] == "revisado"
    assert finding["publication_id"] == 42


def test_pt_br_value_keys_and_resolved_term_date_drive_deadline():
    facts = [
        fact("base", "vigencia", {
            "data_inicio": "2024-01-01", "data_termino": "2025-02-28", "prazo_meses": 14
        }),
        fact("base", "renovacao", {
            "renovacao_automatica": True, "periodo_renovacao_meses": 12
        }),
        fact("base", "aviso_nao_renovacao", {
            "dias": 15, "unidade": "corridos", "marco": "antes do término", "remete_a": None
        }),
    ]
    result = resolve_all([doc("base", "contrato")], facts, end_date="2025-01-01")
    assert result["aviso_nao_renovacao"].calculation["data_base"] == "2025-02-28"
    assert result["aviso_nao_renovacao"].calculation["resultado"] == "2025-02-13"
    assert result["renovacao"].value["renovacao_automatica"] is True


def test_no_automatic_renewal_with_not_applicable_notice_is_valid():
    facts = [
        fact("base", "renovacao", {
            "renovacao_automatica": False, "periodo_renovacao_meses": None
        }),
        fact("base", "aviso_nao_renovacao", {
            "dias": None, "unidade": None,
            "marco": "não aplicável: contrato sem renovação automática", "remete_a": None
        }),
    ]
    result = resolve_all([doc("base", "contrato")], facts)
    assert result["aviso_nao_renovacao"].status == "aguardando_revisao"
    assert result["aviso_nao_renovacao"].gap_reason is None
    assert result["aviso_nao_renovacao"].calculation is None


def test_formalization_mismatch_is_not_applied_and_requires_review():
    amendment = doc(
        "unsigned", "aditivo", "2024-06-01",
        extraction_warning="Divergência entre cadastro e conteúdo do documento.",
    )
    facts = base_facts() + [
        fact("unsigned", "aviso_nao_renovacao", {"dias": 90, "unidade": "corridos"})
    ]
    result = resolve_all([doc("base", "contrato"), amendment], facts)
    rule = result["aviso_nao_renovacao"]
    assert rule.value["notice_days"] == 30
    assert rule.status == "revisao_necessaria"
    assert rule.ignored[0]["reason"] == amendment["extraction_warning"]


def test_quote_range_finds_accent_insensitive_text_with_collapsed_whitespace():
    text = "Prazo para aviso prévio\nserá de trinta dias."
    assert quote_range(text, "aviso previo será  de trinta dias.") == {
        "start": 11, "end": 44, "quote": "aviso previo será  de trinta dias."
    }
