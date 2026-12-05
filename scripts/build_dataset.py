"""Gera data/seed/dataset.json (dados 100% sintéticos para a demo do Klauz)."""
import json
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "seed" / "dataset.json"

EXT = {15: "quinze", 30: "trinta", 45: "quarenta e cinco", 60: "sessenta", 90: "noventa", 120: "cento e vinte"}


def br(d: str) -> str:
    y, m, dd = d.split("-")
    return f"{dd}/{m}/{y}"


def objeto(servico):
    return {"ref": "Cláusula 1", "heading": "CLÁUSULA 1 — DO OBJETO",
            "text": f"1.1. O presente contrato tem por objeto a prestação, pela CONTRATADA, de {servico}, conforme especificações do Anexo I."}


def vigencia(start, end):
    return {"ref": "Cláusula 2", "heading": "CLÁUSULA 2 — DA VIGÊNCIA",
            "text": f"2.1. Este contrato vigorará pelo prazo de 12 (doze) meses, com início em {br(start)} e término em {br(end)}."}


def renov_auto(days, unit="corridos"):
    return {"ref": "Cláusula 3", "heading": "CLÁUSULA 3 — DA RENOVAÇÃO",
            "text": ("3.1. Findo o prazo de vigência, este contrato será renovado automaticamente por períodos sucessivos de 12 (doze) meses, "
                     "salvo manifestação em contrário de qualquer das partes.\n"
                     f"3.2. A parte que não desejar a renovação deverá notificar a outra, por escrito, com antecedência mínima de {days} ({EXT[days]}) dias {unit} do término da vigência.")}


def preco(valor):
    return {"ref": "Cláusula 4", "heading": "CLÁUSULA 4 — DO PREÇO",
            "text": f"4.1. Pelos serviços, a CONTRATANTE pagará à CONTRATADA o valor mensal de R$ {valor}, reajustado anualmente pelo IPCA."}


def rescisao(days):
    return {"ref": "Cláusula 5", "heading": "CLÁUSULA 5 — DA RESCISÃO",
            "text": (f"5.1. Qualquer das partes poderá rescindir este contrato, sem justa causa, mediante aviso prévio por escrito de {days} ({EXT[days]}) dias.\n"
                     "5.2. O descumprimento de obrigação contratual não sanado em 15 (quinze) dias após notificação autoriza a rescisão imediata pela parte inocente, "
                     "sem prejuízo de perdas e danos.")}


def limitacao(cap):
    return {"ref": "Cláusula 6", "heading": "CLÁUSULA 6 — DA LIMITAÇÃO DE RESPONSABILIDADE",
            "text": (f"6.1. A responsabilidade total da CONTRATADA por perdas e danos decorrentes deste contrato fica limitada a {cap}.\n"
                     "6.2. A limitação não se aplica a danos decorrentes de dolo, culpa grave ou violação de confidencialidade.")}


def foro():
    return {"ref": "Cláusula 7", "heading": "CLÁUSULA 7 — DO FORO",
            "text": "7.1. Fica eleito o foro da Comarca de São Paulo/SP para dirimir quaisquer controvérsias oriundas deste contrato."}


def contrato_doc(key, code, title, clauses, start, visibility="compartilhado"):
    return {"key": key, "kind": "contrato", "formal_status": "formalizado", "effective_date": start,
            "title": f"Contrato {code} — {title}", "visibility": visibility, "seed_phase": "inicial", "clauses": clauses}


def aditivo(key, code, numero, effective, signed, clause_text, phase, title_extra, extra_clauses=()):
    clauses = [{"ref": "Cláusula Primeira", "heading": "CLÁUSULA PRIMEIRA — DA ALTERAÇÃO", "text": clause_text}]
    clauses += list(extra_clauses)
    clauses.append({"ref": "Cláusula Final", "heading": "CLÁUSULA FINAL — DA VIGÊNCIA DO ADITIVO",
                    "text": (f"Este Termo Aditivo nº {numero} ao Contrato {code} entra em vigor em {br(effective)}. "
                             "Permanecem inalteradas e em pleno vigor as demais cláusulas do Contrato não modificadas por este instrumento. "
                             f"E, por estarem justas e acordadas, as partes assinam o presente instrumento em {br(signed)}.")})
    return {"key": key, "kind": "aditivo", "formal_status": "formalizado", "effective_date": effective,
            "title": f"Termo Aditivo nº {numero} ao Contrato {code} — {title_extra}", "visibility": "compartilhado",
            "seed_phase": phase, "clauses": clauses}


def minuta(key, code, text, phase, title_extra):
    return {"key": key, "kind": "minuta", "formal_status": "minuta", "effective_date": None,
            "title": f"Minuta de aditivo ao Contrato {code} — {title_extra} (não assinada)", "visibility": "interno", "seed_phase": phase,
            "clauses": [{"ref": "Proposta", "heading": "MINUTA — PROPOSTA EM NEGOCIAÇÃO (SEM EFEITO ATÉ ASSINATURA)", "text": text}]}


def deadline(end, days):
    return (date.fromisoformat(end) - timedelta(days=days)).isoformat()


A, B = "aurora", "horizonte"
contracts = []
expected = {}


def add(key, company, supplier, code, title, servico, start, end, docs, exp):
    contracts.append({"key": key, "company_key": company, "supplier": supplier, "code": code, "title": title,
                      "start_date": start, "end_date": end, "documents": docs})
    expected[code] = exp


def std(code, title, servico, start, end, renov_clause, valor, resc_days, cap):
    return [objeto(servico), vigencia(start, end)] + ([renov_clause] if renov_clause else []) + [preco(valor), rescisao(resc_days), limitacao(cap), foro()]


# 1. Alfa — 30 dias corridos; aditivo de 60 dias entra ao vivo na demo
s, e = "2026-04-01", "2027-03-31"
add("alfa", A, "Alfa Logística Ltda.", "CT-AUR-001", "Transporte e distribuição", "serviços de transporte rodoviário e distribuição de mercadorias", s, e,
    [contrato_doc("alfa-contrato", "CT-AUR-001", "Transporte e distribuição",
                  std("CT-AUR-001", "", "serviços de transporte rodoviário e distribuição de mercadorias", s, e, renov_auto(30), "85.000,00", 30, "o valor total pago nos últimos 12 (doze) meses"), s),
     aditivo("alfa-aditivo-1", "CT-AUR-001", 1, "2026-12-01", "2026-11-28",
             "A Cláusula 3.2 do Contrato CT-AUR-001 passa a vigorar com a seguinte redação: \"3.2. A parte que não desejar a renovação deverá notificar a outra, "
             "por escrito, com antecedência mínima de 60 (sessenta) dias corridos do término da vigência.\"",
             "demo", "Prazo de aviso para não renovação"),
     minuta("alfa-minuta-90", "CT-AUR-001",
            "Proposta da CONTRATADA, ainda em negociação: alterar a Cláusula 3.2 para exigir aviso de não renovação com antecedência mínima de 90 (noventa) dias corridos. "
            "Este documento é uma minuta para discussão, não foi assinado pelas partes e não produz efeitos.", "demo", "Proposta de aviso de 90 dias")],
    {"renovacao": True, "aviso_dias": 30, "unidade": "corridos", "prazo_limite_aviso": deadline(e, 30), "status": "publicavel",
     "apos_aditivo_demo": {"aviso_dias": 60, "prazo_limite_aviso": deadline(e, 60)},
     "apos_minuta_demo": "inalterado (minuta ignorada)",
     "apos_aditivo_outra_empresa": "inalterado; revisao_necessaria por aditivo referenciando CT-HOR-001"})

# 2. Beta — 90 dias corridos
s, e = "2026-07-01", "2027-06-30"
add("beta", A, "Beta Tecnologia S.A.", "CT-AUR-002", "Licenciamento e suporte de ERP", "licenciamento de software de gestão (ERP) e suporte técnico", s, e,
    [contrato_doc("beta-contrato", "CT-AUR-002", "Licenciamento e suporte de ERP",
                  std("", "", "licenciamento de software de gestão (ERP) e suporte técnico", s, e, renov_auto(90), "42.000,00", 60, "R$ 500.000,00 (quinhentos mil reais)"), s)],
    {"renovacao": True, "aviso_dias": 90, "unidade": "corridos", "prazo_limite_aviso": deadline(e, 90), "status": "publicavel"})

# 3. Gama — sem renovação automática
s, e = "2026-01-15", "2027-01-14"
gama_renov = {"ref": "Cláusula 3", "heading": "CLÁUSULA 3 — DA RENOVAÇÃO",
              "text": "3.1. Este contrato não será renovado automaticamente. Eventual prorrogação dependerá de termo aditivo assinado pelas partes antes do término da vigência."}
add("gama", A, "Gama Serviços de Limpeza Ltda.", "CT-AUR-003", "Limpeza e conservação predial", "serviços de limpeza e conservação predial", s, e,
    [contrato_doc("gama-contrato", "CT-AUR-003", "Limpeza e conservação predial",
                  std("", "", "serviços de limpeza e conservação predial", s, e, gama_renov, "31.500,00", 30, "o valor de 6 (seis) mensalidades"), s)],
    {"renovacao": False, "aviso_dias": None, "prazo_limite_aviso": None, "status": "publicavel (sem renovação automática; aviso não aplicável)"})

# 4. Delta — 60 dias ÚTEIS (exige revisão manual)
s, e = "2026-03-01", "2027-02-28"
add("delta", A, "Delta Segurança Patrimonial Ltda.", "CT-AUR-004", "Vigilância patrimonial", "serviços de vigilância e segurança patrimonial", s, e,
    [contrato_doc("delta-contrato", "CT-AUR-004", "Vigilância patrimonial",
                  std("", "", "serviços de vigilância e segurança patrimonial", s, e, renov_auto(60, "úteis"), "67.000,00", 30, "o valor anual do contrato"), s)],
    {"renovacao": True, "aviso_dias": 60, "unidade": "uteis", "prazo_limite_aviso": None, "status": "revisao_necessaria (dias úteis)"})

# 5. Épsilon — 30 dias no contrato, alterado para 45 por aditivo já formalizado
s, e = "2026-05-01", "2027-04-30"
add("epsilon", A, "Épsilon Energia Comercializadora S.A.", "CT-AUR-005", "Fornecimento de energia no mercado livre", "fornecimento de energia elétrica no ambiente de contratação livre", s, e,
    [contrato_doc("epsilon-contrato", "CT-AUR-005", "Fornecimento de energia no mercado livre",
                  std("", "", "fornecimento de energia elétrica no ambiente de contratação livre", s, e, renov_auto(30), "120.000,00", 90, "R$ 1.000.000,00 (um milhão de reais)"), s),
     aditivo("epsilon-aditivo-1", "CT-AUR-005", 1, "2026-08-01", "2026-07-25",
             "A Cláusula 3.2 do Contrato CT-AUR-005 passa a vigorar com a seguinte redação: \"3.2. A parte que não desejar a renovação deverá notificar a outra, "
             "por escrito, com antecedência mínima de 45 (quarenta e cinco) dias corridos do término da vigência.\"",
             "inicial", "Prazo de aviso para não renovação")],
    {"renovacao": True, "aviso_dias": 45, "unidade": "corridos", "prazo_limite_aviso": deadline(e, 45), "status": "publicavel (cadeia: contrato 30 → aditivo nº 1 45)"})

# 6. Zeta — remete ao Aditivo nº 2, que não está nos documentos
s, e = "2026-02-01", "2027-01-31"
zeta_renov = {"ref": "Cláusula 3", "heading": "CLÁUSULA 3 — DA RENOVAÇÃO",
              "text": ("3.1. Findo o prazo de vigência, este contrato será renovado automaticamente por períodos sucessivos de 12 (doze) meses, salvo manifestação em contrário.\n"
                       "3.2. O prazo de antecedência para a notificação de não renovação será aquele estabelecido no Termo Aditivo nº 2 a este contrato.")}
add("zeta", A, "Zeta Telecomunicações S.A.", "CT-AUR-006", "Links de dados e telefonia", "serviços de links de dados dedicados e telefonia corporativa", s, e,
    [contrato_doc("zeta-contrato", "CT-AUR-006", "Links de dados e telefonia",
                  std("", "", "serviços de links de dados dedicados e telefonia corporativa", s, e, zeta_renov, "18.900,00", 30, "o valor de 12 (doze) mensalidades"), s)],
    {"renovacao": True, "aviso_dias": None, "prazo_limite_aviso": None, "status": "revisao_necessaria (Aditivo nº 2 referenciado e ausente)"})

# 7. Eta — 30 dias; minuta interna propondo 15 dias (deve ser ignorada)
s, e = "2026-06-01", "2027-05-31"
add("eta", A, "Eta Alimentação Corporativa Ltda.", "CT-AUR-007", "Refeições para colaboradores", "fornecimento de refeições para o refeitório da CONTRATANTE", s, e,
    [contrato_doc("eta-contrato", "CT-AUR-007", "Refeições para colaboradores",
                  std("", "", "fornecimento de refeições para o refeitório da CONTRATANTE", s, e, renov_auto(30), "54.000,00", 30, "o valor das 3 (três) últimas faturas"), s),
     minuta("eta-minuta-15", "CT-AUR-007",
            "Proposta da CONTRATANTE, em negociação: reduzir o prazo de aviso de não renovação da Cláusula 3.2 para 15 (quinze) dias corridos. "
            "Minuta para discussão, não assinada, sem efeitos.", "inicial", "Proposta de aviso de 15 dias")],
    {"renovacao": True, "aviso_dias": 30, "unidade": "corridos", "prazo_limite_aviso": deadline(e, 30), "status": "publicavel (minuta de 15 dias ignorada)"})

# 8. Teta — sem cláusula de renovação (lacuna)
s, e = "2026-09-01", "2027-08-31"
add("teta", A, "Teta Manutenção Industrial Ltda.", "CT-AUR-008", "Manutenção de equipamentos", "manutenção preventiva e corretiva de equipamentos industriais", s, e,
    [contrato_doc("teta-contrato", "CT-AUR-008", "Manutenção de equipamentos",
                  std("", "", "manutenção preventiva e corretiva de equipamentos industriais", s, e, None, "23.700,00", 30, "R$ 300.000,00 (trezentos mil reais)"), s)],
    {"renovacao": None, "aviso_dias": None, "prazo_limite_aviso": None, "status": "revisao_necessaria (cláusula de renovação não localizada)"})

# 9. Iota — 30 dias; aditivo formalizado altera apenas o preço (alteração parcial)
s, e = "2026-02-01", "2027-01-31"
add("iota", A, "Iota Software Ltda.", "CT-AUR-009", "Plataforma de RH em nuvem", "disponibilização de plataforma de gestão de RH em nuvem (SaaS)", s, e,
    [contrato_doc("iota-contrato", "CT-AUR-009", "Plataforma de RH em nuvem",
                  std("", "", "disponibilização de plataforma de gestão de RH em nuvem (SaaS)", s, e, renov_auto(30), "12.400,00", 30, "o valor pago nos últimos 6 (seis) meses"), s),
     aditivo("iota-aditivo-1", "CT-AUR-009", 1, "2026-10-01", "2026-09-20",
             "A Cláusula 4.1 do Contrato CT-AUR-009 passa a vigorar com a seguinte redação: \"4.1. Pelos serviços, a CONTRATANTE pagará à CONTRATADA o valor mensal de "
             "R$ 13.900,00, reajustado anualmente pelo IPCA.\"", "inicial", "Reajuste de preço")],
    {"renovacao": True, "aviso_dias": 30, "unidade": "corridos", "prazo_limite_aviso": deadline(e, 30), "status": "publicavel (aditivo só altera preço)"})

# 10. Kappa — 15 dias corridos
s, e = "2026-03-01", "2027-02-28"
add("kappa", A, "Kappa Gráfica e Editora Ltda.", "CT-AUR-010", "Impressos e materiais promocionais", "produção de impressos e materiais promocionais", s, e,
    [contrato_doc("kappa-contrato", "CT-AUR-010", "Impressos e materiais promocionais",
                  std("", "", "produção de impressos e materiais promocionais", s, e, renov_auto(15), "9.800,00", 15, "o valor do pedido que originou o dano"), s)],
    {"renovacao": True, "aviso_dias": 15, "unidade": "corridos", "prazo_limite_aviso": deadline(e, 15), "status": "publicavel"})

# Empresa B — mesma Alfa Logística, outro contrato (isolamento)
s, e = "2026-05-01", "2027-04-30"
add("horizonte-alfa", B, "Alfa Logística Ltda.", "CT-HOR-001", "Transporte de materiais de obra", "serviços de transporte de materiais de construção", s, e,
    [contrato_doc("horizonte-alfa-contrato", "CT-HOR-001", "Transporte de materiais de obra",
                  std("", "", "serviços de transporte de materiais de construção", s, e, renov_auto(30), "61.000,00", 30, "o valor total pago nos últimos 12 (doze) meses"), s),
     aditivo("horizonte-alfa-aditivo-1", "CT-HOR-001", 1, "2026-11-15", "2026-11-10",
             "A Cláusula 3.2 do Contrato CT-HOR-001 passa a vigorar com a seguinte redação: \"3.2. A parte que não desejar a renovação deverá notificar a outra, "
             "por escrito, com antecedência mínima de 120 (cento e vinte) dias corridos do término da vigência.\"",
             "demo", "Prazo de aviso (Construtora Horizonte)")],
    {"renovacao": True, "aviso_dias": 30, "unidade": "corridos", "prazo_limite_aviso": deadline(e, 30), "status": "publicavel",
     "nota": "O aditivo de 120 dias (demo) pertence a CT-HOR-001; se enviado por engano no contrato CT-AUR-001 não pode ser aplicado."})

dataset = {
    "_aviso": "Dados 100% sintéticos para demonstração. Empresas, CNPJs e contratos fictícios.",
    "companies": [
        {"key": A, "name": "Aurora Varejo S.A.", "cnpj": "00.000.001/0001-91"},
        {"key": B, "name": "Construtora Horizonte Ltda.", "cnpj": "00.000.002/0001-72"},
    ],
    "users": [
        {"email": "helena@klauz.demo", "name": "Dra. Helena Prado", "role": "advogado", "company_key": None, "password": "klauz2026", "assigned_company_keys": [A, B]},
        {"email": "compras@aurora.demo", "name": "Marina Lopes (Compras — Aurora)", "role": "cliente", "company_key": A, "password": "klauz2026", "assigned_company_keys": []},
        {"email": "juridico@horizonte.demo", "name": "Rafael Dias (Horizonte)", "role": "cliente", "company_key": B, "password": "klauz2026", "assigned_company_keys": []},
        {"email": "admin@klauz.demo", "name": "Administrador Klauz", "role": "admin", "company_key": None, "password": "klauz2026", "assigned_company_keys": []},
    ],
    "contracts": contracts,
    "expected": expected,
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"ok: {len(contracts)} contratos -> {OUT}")
for code, ex in expected.items():
    print(code, ex.get("aviso_dias"), ex.get("prazo_limite_aviso"), ex["status"])
