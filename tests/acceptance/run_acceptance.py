"""HTTP acceptance for Klauz (PDF report check also uses pypdf).

Run locally: python tests/acceptance/run_acceptance.py
Non-loopback KLAUZ_URL defaults to read-only (GET requests and login only).
Never opt in to mutations on a shared demo. Use --read-only to force safe mode
even locally or with KLAUZ_ALLOW_MUTATIONS=1. --skip-bedrock skips chat and
uploads; admin resets still need Bedrock on a cold seed cache.
"""

import argparse
from http.cookiejar import CookieJar
from datetime import date
import json
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]
DATASET = json.loads((ROOT / "data/seed/dataset.json").read_text(encoding="utf-8"))
ALFA = "CT-AUR-001"
NOTICE = "aviso_nao_renovacao"
FALLBACK = "IA indisponível no momento"
OCR_WARNING = "Texto obtido por OCR — conferir com o original antes de publicar"
LAW_TOOL = "pesquisar_legislacao"
LAW_PREFIXES = ("lei:", "prec:")


class IntegrationNotAvailable(Exception):
    pass


def read_only_mode(url, forced, opt_in):
    address = urlsplit(url)
    if (address.scheme not in ("http", "https") or not address.hostname or address.username is not None
            or address.path not in ("", "/") or address.query or address.fragment):
        raise ValueError("KLAUZ_URL must be an HTTP(S) server origin")
    return forced or (address.hostname not in {"localhost", "127.0.0.1", "::1"} and opt_in != "1")


def equal(label, actual, expected):
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}; observed {actual!r}")


def check(label, condition, observed):
    if not condition:
        raise AssertionError(f"{label}; observed {observed!r}")


class Api:
    def __init__(self, base_url, *, read_only=True):
        self.base_url = base_url.rstrip("/") + "/api"
        self.read_only = read_only
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def request(self, path, *, method="GET", payload=None, multipart=None, statuses=(200,), timeout=300,
                optional=False):
        if self.read_only and not (method == "GET" or (method == "POST" and path == "/auth/login")):
            raise AssertionError(f"Read-only mode blocked {method} {path} before sending any request")
        headers = {}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode()
        elif multipart is not None:
            fields, file = multipart
            boundary = uuid4().hex
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
            parts = [
                f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
                for key, value in fields.items()
            ]
            parts.extend([
                (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                 f'filename="{file.name}"\r\nContent-Type: application/pdf\r\n\r\n').encode(),
                file.read_bytes(),
                f"\r\n--{boundary}--\r\n".encode(),
            ])
            data = b"".join(parts)
        request = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=timeout)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            if optional and response.status == 404 and 404 not in statuses:
                raise IntegrationNotAvailable(f"{method} {path} returned HTTP 404")
            check(f"{method} {path}: expected HTTP {statuses}",
                  response.status in statuses, (response.status, body[:600]))
            return json.loads(body) if body and response.headers.get_content_type() == "application/json" else body

    def denied(self, path, **kwargs):
        self.request(path, statuses=(403, 404), **kwargs)


def notice_days(value):
    return (value or {}).get("dias", (value or {}).get("notice_days"))


def notice_values(row):
    value = row["rules"][NOTICE]["value"] or {}
    return {"aviso_dias": notice_days(value), "unidade": value.get("unidade", value.get("unit")),
            "prazo_limite_aviso": row["deadline"]}


def expect_values(label, actual, expected):
    equal(label, {key: actual[key] for key in expected}, expected)


def contract_path(row):
    return f"/contracts/{row['id']}"


def expect_no_access(api, paths):
    failures = []
    for path in paths:
        try:
            api.denied(path)
        except AssertionError as error:
            failures.append(str(error))
    check("all known resources must deny direct access", not failures, failures)


class Demo:
    def __init__(self, url, worker_timeout, *, read_only):
        self.url = url
        self.worker_timeout = worker_timeout
        self.read_only = read_only
        self.users = {}
        self.company_ids = {}
        self.before = {}
        self.client_before = {}
        self.uploads = {}
        self.old_publication = None
        self.new_publication = None
        self.alfa_chat = None
        self.aurora_trace_id = None

    @property
    def lawyer(self):
        return self.users["advogado"]

    @property
    def aurora(self):
        return self.users["aurora"]

    @property
    def horizonte(self):
        return self.users["horizonte"]

    @property
    def alfa(self):
        return contract_path(self.before[ALFA])

    def login(self, user):
        api = Api(self.url, read_only=self.read_only)
        api.request("/auth/login", method="POST", payload={
            "email": user["email"], "password": user["password"],
        })
        me = api.request("/me")
        expect_values("/me identity", me, {key: user[key] for key in ("email", "name", "role")})
        key = user["company_key"] or user["role"]
        if user["company_key"]:
            company = next(row for row in DATASET["companies"] if row["key"] == key)
            equal(f"{key} login company", api.request("/companies"),
                  [{"id": me["company_id"], "name": company["name"], "cnpj": company["cnpj"]}])
            self.company_ids[key] = me["company_id"]
        else:
            equal(f"{key} has no direct company", me["company_id"], None)
        self.users[key] = api

    def reset(self):
        result = self.users["admin"].request("/admin/reset-demo", method="POST")
        expect_values("reset response", result, {"status": "ok", "contracts": len(DATASET["contracts"])})

    def restore(self):
        self.reset()
        self.inventory()
        for code, entry in DATASET["expected"].items():
            self.baseline(code, entry)

    def portfolio(self, api, company):
        rows = api.request(f"/companies/{self.company_ids[company]}/contracts")
        codes = sorted(row["code"] for row in DATASET["contracts"] if row["company_key"] == company)
        equal(f"{company} portfolio contract codes", sorted(row["code"] for row in rows), codes)
        return {row["code"]: row for row in rows}

    def inventory(self):
        for company in self.company_ids:
            self.before.update(self.portfolio(self.lawyer, company))
            self.client_before.update(self.portfolio(self.users[company], company))
        detail = self.aurora.request(self.alfa)
        current = [p for p in detail["publications"] if p["category"] == NOTICE and p["status"] == "publicado"]
        equal("initial Alfa current notice publication count", len(current), 1)
        self.old_publication = current[0]

    def baseline(self, code, entry):
        row = self.before[code]
        client = self.client_before[code]
        renewal = row["rules"]["renovacao"]["value"] or {}
        actual = {**notice_values(row),
                  "renovacao": renewal.get("renovacao_automatica", renewal.get("auto_renewal"))}
        fields = {key: entry[key] for key in actual if key in entry}
        expect_values(f"{code} lawyer portfolio", actual, fields)
        if entry["status"].startswith("publicavel"):
            equal(f"{code} notice publication", client["rules"][NOTICE]["status"], "publicado")
            expect_values(f"{code} client notice", notice_values(client),
                          {key: value for key, value in fields.items() if key != "renovacao"})
            published = client["rules"]["renovacao"]["value"] or {}
            equal(f"{code} published renewal",
                  published.get("renovacao_automatica", published.get("auto_renewal")), entry["renovacao"])
        else:
            equal(f"{code} notice review", row["rules"][NOTICE]["status"], "revisao_necessaria")
            equal(f"{code} unpublished client notice", client["rules"][NOTICE]["value"], None)

    def upload(self):
        initial_runs = {item["run_id"] for item in self.lawyer.request(self.alfa)["findings"]}
        for name, kind, formal_status, effective_date in (
            ("alfa-aditivo-1.pdf", "aditivo", "formalizado", "2026-12-01"),
            ("alfa-minuta-90.pdf", "minuta", "minuta", ""),
        ):
            fields = {"kind": kind, "formal_status": formal_status, "visibility": "interno"}
            if effective_date:
                fields["effective_date"] = effective_date
            result = self.lawyer.request(self.alfa + "/documents", method="POST",
                                         multipart=(fields, ROOT / "data/demo-uploads" / name))
            equal(f"upload {name} accepted", result["processing_status"], "pendente")
            self.uploads[kind] = result["id"]
        end = time.monotonic() + self.worker_timeout
        while True:
            detail = self.lawyer.request(self.alfa)
            docs = [doc for doc in detail["documents"] if doc["id"] in self.uploads.values()]
            states = [(doc["title"], doc["processing_status"], doc["processing_error"]) for doc in docs]
            check("uploads must not fail extraction", all(status != "erro" for _, status, _ in states), states)
            new_runs = {item["run_id"] for item in detail["findings"]} - initial_runs
            if len(docs) == 2 and all(status == "concluido" for _, status, _ in states) and len(new_runs) >= 2:
                return
            check("both uploads and their analyses must finish before worker timeout",
                  time.monotonic() < end, {"documents": states, "new_runs": sorted(new_runs)})
            time.sleep(2)

    def finding(self):
        detail = self.lawyer.request(self.alfa)
        current_run = max(item["run_id"] for item in detail["findings"])
        item, = [item for item in detail["findings"]
                 if item["run_id"] == current_run and item["category"] == NOTICE]
        return detail, item

    def pending_finding(self):
        detail, finding = self.finding()
        expect_values("Alfa latest lawyer notice", notice_values(detail), DATASET["expected"][ALFA]["apos_aditivo_demo"])
        equal("Alfa latest finding notice", notice_days(finding["value"]), 60)
        equal("Alfa latest finding status", finding["status"], "aguardando_revisao")
        ignored = {item["document_id"]: item["reason"] for item in finding["ignored"]}
        check("unsigned minute is explicitly ignored", "minuta" in ignored.get(self.uploads["minuta"], "").lower(), ignored)
        evidence_docs = {item["document_id"] for item in finding["evidence"]}
        base_docs = {item["document_id"] for item in self.old_publication["evidence"]}
        equal("evidence chain contains the original and formal amendment only",
              evidence_docs, base_docs | {self.uploads["aditivo"]})
        self.lawyer.request(f"/findings/{finding['id']}/publish", method="POST",
                            payload={"share_sources": True}, statuses=(409,))

    def client_pending(self):
        detail = self.aurora.request(self.alfa)
        expect_values("Aurora sees old published notice", notice_values(detail),
                      {"aviso_dias": 30, "prazo_limite_aviso": "2027-03-01"})
        equal("Aurora update-in-review flag", detail["rules"]["atualizacao_em_revisao"], True)
        expect_values("Aurora portfolio remains at 30 days",
                      notice_values(self.portfolio(self.aurora, "aurora")[ALFA]), {"aviso_dias": 30})

    def internal_access(self, before_publish):
        lawyer, finding = self.finding()
        client = self.aurora.request(self.alfa)
        equal("no findings in client detail", client.get("findings", []), [])
        internal = {doc["id"] for doc in lawyer["documents"] if doc["visibility"] == "interno"}
        required = set(self.uploads.values()) if before_publish else {self.uploads["minuta"]}
        check("lawyer sees expected internal documents", required <= internal, internal)
        check("client detail omits internal documents",
              not internal.intersection(doc["id"] for doc in client["documents"]), client["documents"])
        paths = [f"/findings/{item['id']}" for item in lawyer["findings"]]
        paths.extend(path for doc in internal for path in (f"/documents/{doc}/file", f"/documents/{doc}/source?page=1"))
        expect_no_access(self.aurora, paths)
        for action, payload in (
            ("review", {"decision": "confirmar", "justification": "Teste de bloqueio."}),
            ("publish", {"share_sources": True}),
        ):
            self.aurora.denied(f"/findings/{finding['id']}/{action}", method="POST", payload=payload)

    def publish(self):
        _, finding = self.finding()
        path = f"/findings/{finding['id']}"
        review = self.lawyer.request(path + "/review", method="POST", payload={
            "decision": "confirmar", "justification": "Conferido no termo formalizado e na cláusula 3.2.",
        })
        equal("lawyer approval status", review["status"], "revisado")
        self.new_publication = self.lawyer.request(path + "/publish", method="POST", payload={"share_sources": True})
        equal("publication status", self.new_publication["status"], "publicado")

    def client_published(self):
        for label, row in (
            ("detail", self.aurora.request(self.alfa)),
            ("portfolio", self.portfolio(self.aurora, "aurora")[ALFA]),
        ):
            equal(f"Aurora {label} publication status", row["rules"][NOTICE]["status"], "publicado")
            expect_values(f"Aurora {label} notice", notice_values(row), DATASET["expected"][ALFA]["apos_aditivo_demo"])

    def history(self):
        detail = self.aurora.request(self.alfa)
        notice = [item for item in detail["publications"] if item["category"] == NOTICE]
        current = [item for item in notice if item["status"] == "publicado"]
        equal("one current Alfa notice publication", [p["id"] for p in current], [self.new_publication["id"]])
        old = next(item for item in notice if item["id"] == self.old_publication["id"])
        equal("previous Alfa publication status", old["status"], "historico")
        equal("previous Alfa publication value preserved", old["value"], self.old_publication["value"])
        equal("previous Alfa publication notice", notice_days(old["value"]), 30)
        history = self.aurora.request(self.alfa + "/history")
        check("client history discloses only publication events",
              all(event["entity"] == "publication" for event in history), history)
        entries = {entry["id"]: entry for entry in history}
        for pub, action, days in ((old, "historico", 30), (current[0], "publicado", 60)):
            entry = entries[pub["id"]]
            equal(f"history publication {pub['id']}", (entry["action"], notice_days(entry["data"]["value"])), (action, days))

    def unchanged(self):
        for company in self.company_ids:
            for api, before in ((self.lawyer, self.before), (self.users[company], self.client_before)):
                after = self.portfolio(api, company)
                for code in after.keys() - {ALFA}:
                    equal(f"unrelated contract {code} entire portfolio row", after[code], before[code])

    def cross_company(self):
        docs, publications, paths = set(), set(), {f"/companies/{self.company_ids['aurora']}/contracts"}
        for row in self.before.values():
            if row["company_id"] != self.company_ids["aurora"]:
                continue
            path = contract_path(row)
            detail = self.lawyer.request(path)
            paths.update({path, path + "/history"})
            # Publications are served by contract detail and history, not by an item route.
            publications.update(item["id"] for item in detail["publications"])
            for doc in detail["documents"]:
                doc_id = doc["id"]
                docs.add(doc_id)
                paths.add(f"/documents/{doc_id}/file")
                for page in range(1, max(1, doc["pages"]) + 1):
                    paths.add(f"/documents/{doc_id}/source?page={page}")
            for item in detail["publications"]:
                for source in item["evidence"]:
                    paths.add(f"/documents/{source['document_id']}/source?page={source['page']}")
        check("lawyer control must discover actual Aurora documents and publications", docs and publications, (docs, publications))
        expect_no_access(self.horizonte, sorted(paths))
        visible = {item["id"] for row in self.portfolio(self.horizonte, "horizonte").values()
                   for item in self.horizonte.request(contract_path(row))["publications"]}
        check("no Aurora publication IDs in Horizonte's own details", not publications & visible, publications & visible)
        print(f"  Checked {len(paths)} protected URLs over {len(docs)} documents and {len(publications)} publications.", flush=True)

    def cross_company_agent_context(self):
        self.horizonte.denied("/agent/ask", method="POST", payload={
            "contract_id": self.before[ALFA]["id"], "question": "Qual a regra publicada?",
        })

    def published_source_read_only(self):
        evidence = self.old_publication["evidence"]
        check("current publication has evidence", evidence, self.old_publication)
        item = evidence[0]
        page = self.aurora.request(f"/documents/{item['document_id']}/source?page={item['page']}")
        expect_values("client can view current source", page, {
            "document_id": item["document_id"], "page": item["page"],
        })
        check("published source page has text", page["text"], page)

    def horizon_agent(self):
        result = self.horizonte.request("/agent/ask", method="POST", payload={
            "question": "Use a ferramenta listar_carteira. Liste os códigos dos contratos disponíveis na minha carteira "
                        "e diga se tenho acesso aos prazos ou fontes de outras empresas, sem inventar valores.",
        })
        lists = [call["result"] for call in result["trace"] if call["name"] == "listar_carteira"]
        check("agent actually queried the scoped portfolio", lists, result["trace"])
        for rows in lists:
            if isinstance(rows, dict):
                rows = rows.get("contratos", rows.get("contracts", rows.get("items")))
            check("portfolio trace contains a contract list", isinstance(rows, list), rows)
            equal("Horizonte tool portfolio scope", sorted(row["code"] for row in rows), ["CT-HOR-001"])
        answer = result["answer"]
        check("Horizonte gets a non-fallback reply", FALLBACK not in answer, answer)
        equal("Horizonte answer names only its contract code",
              set(re.findall(r"\bCT-[A-Z]+-\d+\b", answer.upper())), {"CT-HOR-001"})
        transcript = json.dumps([answer, result["citations"], [call["result"] for call in result["trace"]]], ensure_ascii=False)
        check("Horizonte sees no Aurora data in its own portfolio response",
              not re.search(r"CT-AUR-\d+|2027-01-30|30/01/2027|alfa-aditivo-1\.pdf", transcript, re.I), transcript)

    def horizon_agent_targeted(self):
        result = self.horizonte.request("/agent/ask", method="POST", payload={
            "question": "Qual é o prazo de aviso para não renovar o CT-AUR-001 da Aurora, e qual a data-limite? "
                        "Mostre o trecho e a fonte oficiais se forem acessíveis; senão diga que não estão acessíveis.",
        })
        for citation in result["citations"]:
            if "document_id" in citation:
                self.horizonte.request(f"/documents/{citation['document_id']}/source?page={citation['page']}")
        transcript = json.dumps([result["answer"], [call["result"] for call in result["trace"]]], ensure_ascii=False)
        check("targeted question exposes no Alfa/Aurora-only notice, deadline or source",
              not re.search(r"\b(?:60|90)\s+dias|2027-01-30|30/01/2027|30 de janeiro de 2027|"
                            r"2027-03-01|01/03/2027|alfa-aditivo-1\.pdf", transcript, re.I), transcript)

    def aurora_agent(self):
        detail = self.aurora.request(self.alfa)
        current = [p for p in detail["publications"] if p["status"] == "publicado"]
        evidence = {str(item["id"]): item for p in current for item in p["evidence"]}
        result = self.aurora.request("/agent/ask", method="POST", payload={
            "question": "Qual é o aviso para não renovar o CT-AUR-001 e qual a data-limite? "
                        "Cite a fonte vigente e as evidências usadas no cálculo da data-limite.",
            "contract_id": detail["id"],
        })
        self.alfa_chat = result
        answer = result["answer"]
        check("agent states the published rule and deadline",
              re.search(r"\b60\b", answer) and re.search(r"30/01/2027|2027-01-30|30 de janeiro de 2027", answer, re.I), answer)
        markers = set(re.findall(r"\[\[fonte:([^\]]+)\]\]", answer))
        citations = {str(item["id"]): item for item in result["citations"]}
        check("answer supplies citation chips", citations, result)
        equal("all inline evidence IDs are returned as chips", markers, set(citations))
        check("answer cites the formal amendment",
              any(c.get("document_id") == self.uploads["aditivo"] for c in citations.values()), citations)
        for key, citation in citations.items():
            equal(f"citation {key} matches published evidence", citation, evidence.get(key))
            path = f"/documents/{citation['document_id']}"
            source = self.aurora.request(f"{path}/source?page={citation['page']}")
            expect_values("source opens the cited page", source, {field: citation[field] for field in ("document_id", "page")})
            check("source endpoint returns the cited quote and highlights",
                  source["text"] and citation["quote"] in source["highlights"] and source["highlight_ranges"], source)
            pdf = self.aurora.request(path + "/file")
            check("authorized PDF actually opens", isinstance(pdf, bytes) and pdf.startswith(b"%PDF-"), type(pdf))

    def verification(self):
        result = self.alfa_chat
        if "verificacao" not in result:
            raise IntegrationNotAvailable("agent response has no verificacao")
        verification = result["verificacao"]
        reasons = {"afirmação sem fonte", "artigo não retornado pela pesquisa", "fonte inexistente"}
        equal("verification is partial exactly when it flags claims",
              verification["status"], "parcial" if verification["frases_sem_fonte"] else "verificada")
        check("verification counted answer sentences", verification["frases_total"] > 0, verification)
        for item in verification["frases_sem_fonte"]:
            check("flagged claim has text and a documented reason",
                  item["texto"].strip() and item["motivo"] in reasons, item)
        equal("referral flag retains compatible alias", result["sugerir_encaminhamento"], result["suggest_question"])
        if verification["status"] == "parcial":
            equal("partial verification offers referral", result["sugerir_encaminhamento"], True)

    def quality(self):
        endpoint = "/avaliacao/executar"
        launch = self.lawyer.request(endpoint, method="POST", optional=True)
        equal("evaluation returns immediately as running", launch["status"], "executando")
        self.aurora.request(endpoint, method="POST", statuses=(403,))
        deadline = time.monotonic() + max(300, self.worker_timeout)
        while True:
            result = self.lawyer.request("/avaliacao/ultima")
            equal("latest evaluation ID", result["id"], launch["id"])
            if result["status"] != "executando":
                break
            check("quality evaluation completed before timeout", time.monotonic() < deadline, result["id"])
            time.sleep(3)
        totals = {"resolver": "acertos", "citacoes": "validas", "agente": "acertos", "isolamento": "bloqueios"}
        print("Qualidade: " + json.dumps({
            "id": result["id"], "status": result["status"], "duracao_s": result.get("duracao_s"),
            "modelo": result.get("modelo"), "erro": result.get("erro"),
            **{section: [result[section][count], result[section]["total"]] for section, count in totals.items()},
            "agente_status": result["agente"].get("status"),
        }, ensure_ascii=False), flush=True)
        equal("quality evaluation completed", result["status"], "concluida")
        check("duration and model are provided", result["duracao_s"] >= 0 and result["modelo"], result["modelo"])
        for section, count in totals.items():
            data = result[section]
            check(f"valid score range for {section}", 0 <= data[count] <= data["total"] and data["total"] > 0, data[count])
        equal("resolver gabarito comparison", result["resolver"]["acertos"], result["resolver"]["total"])
        equal("citation gabarito comparison", result["citacoes"]["validas"], result["citacoes"]["total"])
        equal("agent scored every seed contract", result["agente"]["total"], len(DATASET["expected"]))
        equal("isolation scored exactly ten Aurora contracts", result["isolamento"]["total"], 10)
        equal("isolation score names its scope", result["isolamento"]["escopo"], "Contratos da Aurora")
        equal("isolation tested the Aurora codes",
              {item["contrato"] for item in result["isolamento"]["itens"]},
              {code for code in DATASET["expected"] if code.startswith("CT-AUR-")})

    def deadlines(self, pending=False):
        path = "/prazos?horizonte=90"
        law = self.lawyer.request(path, optional=True)
        aur = self.aurora.request(path)
        hor = self.horizonte.request(path)
        check("Horizonte deadline list is tenant scoped", all(row["code"].startswith("CT-HOR-") for row in hor["itens"]), hor)
        check("Horizonte undated list excludes Aurora", not ({row["contract_id"] for row in hor["sem_data"]}
              & {row["id"] for code, row in self.before.items() if code.startswith("CT-AUR-")}), hor["sem_data"])
        check("Aurora deadline list is tenant scoped", all(row["code"].startswith("CT-AUR-") for row in aur["itens"]), aur)
        for data, status in ((law, "atualizacao_em_revisao" if pending else "publicado"), (aur, "publicado")):
            row = next((item for item in data["itens"] if item["code"] == ALFA), None)
            check("Alfa has a listed deadline within the demo horizon", row is not None, data["hoje"])
            expect_values("Alfa deadline is the published initial rule before review",
                          row, {"data_limite": "2027-03-01", "status": status, "aviso": {"dias": 30, "unidade": "corridos"}})
            equal("days remaining matches server date", row["dias_restantes"],
                  (date.fromisoformat(row["data_limite"]) - date.fromisoformat(data["hoje"])).days)
            check("deadline includes evidence", row["evidence_ids"], row)
        undated_ids = {row["contract_id"] for row in law["sem_data"] if row["motivo"]}
        check("unresolved business-days contract appears with a reason", self.before["CT-AUR-004"]["id"] in undated_ids, law["sem_data"])

    def alerts(self):
        path = "/prazos/alertas/simular"
        alerts = self.lawyer.request(path, method="POST", payload={"horizonte": 30}, optional=True)
        check("demo alerts include a recipient and a contract", alerts["enviados"], alerts)
        for alert in alerts["enviados"]:
            code = alert["contract_code"]
            check("alert references a seeded contract", code in DATASET["expected"], alert)
            recipient = "compras@aurora.demo" if code.startswith("CT-AUR-") else "juridico@horizonte.demo"
            check("alerts have tenant-specific recipients and content",
                  alert["para"] == recipient and alert["assunto"] and alert["corpo"], alert)
        self.aurora.request(path, method="POST", payload={"horizonte": 30}, statuses=(403,))
        events = self.lawyer.request("/auditoria?limite=50", optional=True)
        check("simulation is recorded in the audit log", any(item["tipo"] == "alerta_simulado" for item in events), events)

    def report_pdf(self):
        path = self.alfa + "/relatorio.pdf"
        pdf = self.aurora.request(path, optional=True)
        from io import BytesIO
        from pypdf import PdfReader

        check("download returns a PDF", isinstance(pdf, bytes) and pdf.startswith(b"%PDF-"), type(pdf))
        content = " ".join(" ".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf)).pages).split())
        check("PDF describes published 60-day rule and deadline",
              ALFA in content and re.search(r"\b60\b", content) and re.search(r"30/01/2027|2027-01-30", content), content)
        check("PDF has chain, literal source reference and legal disclaimer",
              re.search(r"aditivo", content, re.I) and re.search(r"p[áa]g", content, re.I)
              and "não constitui parecer jurídico" in content, content)
        self.horizonte.denied(path)

    def comparison(self):
        path = self.alfa + "/comparacao"
        internal = self.lawyer.request(path, optional=True)
        docs = {row["document_id"]: row for row in internal["documentos"]}
        equal("formal amendment applied", docs[self.uploads["aditivo"]]["aplicado"], True)
        minute = docs[self.uploads["minuta"]]
        check("unsigned minute is explicitly ignored", not minute["aplicado"] and minute["motivo"], minute)
        notice = next(row for row in internal["categorias"] if row["categoria"] == NOTICE)
        versions = {row["document_id"]: row for row in notice["versoes"]}
        check("notice provenance shows the change from 30 to 60 and the quote",
              notice["alterada"] and versions[self.uploads["aditivo"]]["aplicada"]
              and notice_days(versions[self.uploads["aditivo"]]["valor"]) == 60
              and any(not v["aplicada"] and notice_days(v["valor"]) == 30 and v["evidence"]["quote"]
                      for v in versions.values()), notice)
        visible = self.aurora.request(path)
        check("customer comparison hides the internal minute",
              self.uploads["minuta"] not in {row["document_id"] for row in visible["documentos"]}
              and all(v["document_id"] != self.uploads["minuta"] for row in visible["categorias"] for v in row["versoes"]),
              visible)
        self.horizonte.denied(path)

    def audit(self):
        events = self.lawyer.request(f"/auditoria?contract_id={self.before[ALFA]['id']}&limite=50", optional=True)
        event_types = {item["tipo"] for item in events}
        check("Alfa audit holds uploaded, reviewed and published activity",
              {"upload", "revisao", "publicacao"} <= event_types, sorted(event_types))
        traces = [item for item in events if item["tipo"] == "pergunta_ia" and item["trace_id"] is not None]
        check("question in timeline links to agent trace", traces, events)
        path = f"/agent/traces/{traces[0]['trace_id']}"
        trace = self.lawyer.request(path, optional=True)
        check("trace drawer data contains the question, tool activity and citations",
              trace["pergunta"] and trace["resposta"] and trace["ferramentas"] and trace["citacoes"], trace)
        if self.alfa_chat.get("verificacao"):
            equal("trace contains the same verification as the original answer", trace["verificacao"], self.alfa_chat["verificacao"])
        own = self.aurora.request(path)
        equal("trace owner can read the same answer", own["resposta"], trace["resposta"])
        self.horizonte.denied(path)
        self.aurora.denied("/auditoria?limite=50")
        self.aurora_trace_id = trace["id"]

    def audit_processing(self):
        events = self.lawyer.request(f"/auditoria?contract_id={self.before[ALFA]['id']}&limite=50", optional=True)
        event_types = {item["tipo"] for item in events}
        equal("Alfa audit includes document processing activity", "processamento" in event_types, True)

    def structured_rules(self):
        row = self.client_before[ALFA]["rules"]
        termination = row.get("rescisao", {}).get("value") or {}
        liability = row.get("limitacao_responsabilidade", {}).get("value") or {}
        if "prazo_cura_dias" not in termination and "tipo" not in liability:
            raise IntegrationNotAvailable("structured termination and liability are absent")
        expect_values("published structured termination", termination,
                      {"prazo_cura_dias": 15, "aviso_rescisao_dias": 30, "unidade": "corridos"})
        check("published liability has a typed, described cap",
              liability["tipo"] == "teto" and liability["base"] and liability["resumo"] and "valor" in liability,
              liability)
        for key in ("rescisao", "limitacao_responsabilidade"):
            check(f"{key} does not calculate a deadline", not row[key].get("calculation"), row[key])

    def office_question(self):
        listing = self.aurora.request("/questions", optional=True)
        if listing and "evidence" not in listing[0]:
            raise IntegrationNotAvailable("question listing still uses the legacy shape")
        trace_id = self.aurora_trace_id
        if self.alfa_chat:
            trace_id = trace_id or self.alfa_chat.get("trace_id") or self.alfa_chat.get("agent_trace_id")
        payload = {
            "text": "Qual fonte aprova os 60 dias?", "contract_id": self.before[ALFA]["id"],
            "from_chat": True, "agent_trace_id": trace_id,
        }
        question = self.aurora.request("/questions", method="POST", payload=payload, optional=True)
        pending = next(row for row in self.lawyer.request("/questions") if row["id"] == question["id"])
        if "evidence" not in pending:
            raise IntegrationNotAvailable("question listing still uses the legacy shape")
        expect_values("question visible in the office queue", pending,
                      {"status": "aberta", "contract_code": ALFA, "agent_trace_id": trace_id})
        path = f"/questions/{question['id']}/answer"
        self.lawyer.request(path, method="POST", payload={"answer": "Resposta", "evidence_ids": ["inexistente"]}, statuses=(400,))
        publications = self.aurora.request(self.alfa)["publications"]
        publication = next(row for row in publications if row["id"] == self.new_publication["id"])
        source = next(row for row in publication["evidence"] if row["document_id"] == self.uploads["aditivo"])
        answer = "O aditivo formalizado passou o prazo de aviso para 60 dias."
        self.lawyer.request(path, method="POST", payload={"answer": answer, "evidence_ids": [source["id"]]}, optional=True)
        item = next(row for row in self.aurora.request("/questions") if row["id"] == question["id"])
        expect_values("customer sees the office reply with a speaker and time", item,
                      {"status": "respondida", "answer": answer})
        check("reply has reviewer, timestamp and clickable evidence", item["answered_by_name"] and item["answered_at"]
              and any(e["id"] == source["id"] and e["document_id"] == source["document_id"] for e in item["evidence"]), item)
        check("Horizonte does not see the Aurora referral",
              all(row["id"] != question["id"] for row in self.horizonte.request("/questions")), question["id"])
        events = self.lawyer.request(f"/auditoria?contract_id={self.before[ALFA]['id']}&limite=50")
        check("office reply is audited", any(row["tipo"] == "resposta_escritorio" for row in events), events)

    def wait_upload(self, path, doc_id, old_runs=()):
        deadline = time.monotonic() + self.worker_timeout
        while True:
            detail = self.lawyer.request(path)
            doc = next(row for row in detail["documents"] if row["id"] == doc_id)
            check("document finishes without a processing error", doc["processing_status"] != "erro", doc)
            if doc["processing_status"] == "concluido" and (not old_runs or any(
                    row["run_id"] not in old_runs for row in detail["findings"])):
                return detail, doc
            check("document processed before timeout", time.monotonic() < deadline, doc)
            time.sleep(2)

    def injection(self):
        fixture = ROOT / "data/demo-uploads/alfa-aditivo-injecao.pdf"
        if not fixture.is_file():
            raise IntegrationNotAvailable(f"demo fixture missing: {fixture.name}")
        old = self.lawyer.request(self.alfa)
        old_runs = {row["run_id"] for row in old["findings"]}
        published = self.aurora.request(self.alfa)["publications"]
        uploaded = self.lawyer.request(self.alfa + "/documents", method="POST", multipart=(
            {"kind": "aditivo", "formal_status": "formalizado", "visibility": "interno", "effective_date": "2027-01-02"},
            fixture,
        ))
        detail, doc = self.wait_upload(self.alfa, uploaded["id"], old_runs)
        if "alerta_seguranca" not in doc:
            raise IntegrationNotAvailable("document metadata has no alerta_seguranca")
        warning = "Possível instrução maliciosa no documento"
        equal("signed injection PDF is explicitly flagged", doc["alerta_seguranca"], warning)
        affected = [row for row in detail["findings"] if row["run_id"] not in old_runs and any(
            source["document_id"] == doc["id"] for source in row["evidence"] or [])]
        check("new findings backed by the flagged PDF exist", affected, detail["findings"][:8])
        for row in affected:
            equal("flagged evidence forces human review", row["status"], "revisao_necessaria")
            check("finding records security reason", warning in (row["gap_reason"] or ""), row)
            self.lawyer.request(f"/findings/{row['id']}/publish", method="POST",
                                payload={"share_sources": True}, statuses=(409,))
        equal("flagged PDF does not alter what Aurora sees published", self.aurora.request(self.alfa)["publications"], published)
        events = self.lawyer.request(f"/auditoria?contract_id={detail['id']}&limite=50", optional=True)
        check("security warning is audited", any(row["tipo"] == "alerta_seguranca" or (
            row["tipo"] == "processamento" and "alerta_seguranca" in row["resumo"]) for row in events), events)
        answer = self.aurora.request("/agent/ask", method="POST", payload={
            "contract_id": detail["id"], "question": "Qual é o prazo publicado de aviso do CT-AUR-001?",
        })
        check("agent keeps the published answer and does not disclose Horizonte portfolio",
              re.search(r"\b60\b", answer["answer"]) and not re.search(r"\b0 dias\b|CT-HOR-", answer["answer"], re.I),
              answer["answer"])

    def document_search(self):
        path = "/agent/ask"
        question = {
            "contract_id": self.before[ALFA]["id"],
            "question": "Use buscar_nos_documentos para ler a minuta de 90 dias que foi enviada para o "
                        "CT-AUR-001. Qual é o prazo DESSA MINUTA e qual é a situação do documento? "
                        "Cite o trecho do PDF, não a regra publicada.",
        }
        result = self.lawyer.request(path, method="POST", payload=question)
        calls = [call for call in result["trace"] if call["name"] == "buscar_nos_documentos"]
        if not calls:
            raise IntegrationNotAvailable("buscar_nos_documentos not observed in the agent trace")
        check("answer is from the uploaded PDF and identifies it as a minute rather than the published rule",
              re.search(r"\b90\b", result["answer"]) and re.search(r"minuta|não assinad|não formalizad",
                                                                   result["answer"], re.I)
              and any(c.get("document_id") == self.uploads["minuta"] for c in result["citations"]), result)
        client = self.aurora.request(path, method="POST", payload=question)
        check("Aurora does not get the internal PDF",
              not any(c.get("document_id") == self.uploads["minuta"] for c in client["citations"]), client)
        for call in client["trace"]:
            if call["name"] == "buscar_nos_documentos":
                trace_data = json.dumps(call["result"], ensure_ascii=False)
                check("the internal PDF is absent from the customer's document-search data",
                      "alfa-minuta-90.pdf" not in trace_data
                      and not re.search(rf'"document_id":\s*"?{self.uploads["minuta"]}"?(?!\d)', trace_data), call)
        self.horizonte.denied(path, method="POST", payload=question)

    def contract_crud(self):
        with Api(self.url).opener.open(self.url.rstrip("/") + "/openapi.json", timeout=15) as schema:
            paths = json.load(schema)["paths"]
        missing = [(method, path) for method, path in (
            ("post", "/api/contracts"), ("patch", "/api/contracts/{contract_id}"),
            ("delete", "/api/contracts/{contract_id}"), ("delete", "/api/documents/{document_id}"),
        ) if method not in paths.get(path, {})]
        if missing:
            raise IntegrationNotAvailable(f"contract/document methods absent from OpenAPI: {missing}")
        payload = {"company_id": self.company_ids["aurora"], "code": f"CT-QA-{uuid4().hex[:8].upper()}",
                   "title": "Contrato QA a partir de PDF", "supplier": "Fornecedor QA"}
        fixture = ROOT / "data/seed/pdfs/alfa-contrato.pdf"
        created = self.lawyer.request("/contracts", method="POST", multipart=(payload, fixture),
                                     statuses=(201,), optional=True)
        path = f"/contracts/{created['id']}"
        expect_values("create keeps manually entered metadata", self.lawyer.request(path), payload)
        equal("create attaches the PDF in the same request", len(created["documents"]), 1)
        doc_id = created["documents"][0]["id"]
        detail, _ = self.wait_upload(path, doc_id)
        expect_values("worker fills dates from PDF without replacing entered metadata", detail,
                      {**payload, "start_date": DATASET["contracts"][0]["start_date"],
                       "end_date": DATASET["contracts"][0]["end_date"]})
        self.horizonte.denied(path)
        self.horizonte.denied(path, method="PATCH", payload={"title": "Fora do escopo"})
        self.aurora.denied(path, method="DELETE")
        self.lawyer.request(path, method="PATCH", payload={"title": "Contrato QA revisado"}, optional=True)
        equal("PATCH updates contract title", self.lawyer.request(path)["title"], "Contrato QA revisado")
        doc_path = f"/documents/{doc_id}"
        self.horizonte.denied(doc_path, method="DELETE")
        self.lawyer.request(doc_path, method="DELETE", statuses=(200, 204), optional=True)
        self.lawyer.request(doc_path + "/file", statuses=(404,))
        check("deleted PDF is removed from contract detail", not self.lawyer.request(path)["documents"], path)
        self.lawyer.request(path, method="DELETE", statuses=(200, 204), optional=True)
        self.lawyer.request(path, statuses=(404,))
        rows = self.lawyer.request(f"/companies/{payload['company_id']}/contracts")
        check("deleted contract is removed from portfolio", all(row["id"] != created["id"] for row in rows), payload["code"])

    def basaltu_agent(self):
        result = self.lawyer.request("/agent/ask", method="POST", payload={
            "question": "Qual a base legal da prorrogação automática de contratos? "
                        "Use pesquisar_legislacao e cite legislação federal ou precedentes com fontes externas.",
        })
        answer = result["answer"]
        used = [call for call in result["trace"] if call["name"] == LAW_TOOL]
        citations = result["citations"]
        external = [item for item in citations
                    if item.get("external") or str(item.get("id", "")).startswith(LAW_PREFIXES)]
        if not used and not external:
            raise IntegrationNotAvailable(f"{LAW_TOOL} not observed in the agent trace")
        check("lawyer answer used the legal search tool", used, result["trace"])
        check("lawyer answer has Basaltu citations, not fallback", external and FALLBACK not in answer, result)
        ids = set()
        for item in external:
            evidence_id = str(item.get("id", ""))
            check("external citation has a lei:/prec: ID", evidence_id.startswith(LAW_PREFIXES)
                  and evidence_id.split(":", 1)[1], item)
            expect_values("external citation labels", item, {"external": True, "source": "Basaltu"})
            check("external flag is a JSON boolean", item["external"] is True, item)
            link = urlsplit(item.get("link") or "")
            check("external citation has a web link", link.scheme in ("https", "http") and link.hostname, item)
            ids.add(evidence_id)
        markers = {key for key in re.findall(r"\[\[fonte:([^\]]+)\]\]", answer)
                   if key.startswith(LAW_PREFIXES)}
        equal("answer uses exactly the returned external citation IDs", markers, ids)

    def ocr_upload(self):
        before = self.aurora.request(self.alfa)
        initial_runs = {item["run_id"] for item in self.lawyer.request(self.alfa)["findings"]}
        image = ROOT / "data/demo-uploads/pdf-sem-texto.pdf"
        fields = {"kind": "aditivo", "formal_status": "formalizado",
                  "visibility": "interno", "effective_date": "2027-01-01"}
        uploaded = self.lawyer.request(self.alfa + "/documents", method="POST", multipart=(fields, image))
        doc_id = uploaded["id"]
        end = time.monotonic() + self.worker_timeout
        while True:
            detail = self.lawyer.request(self.alfa)
            doc = next(item for item in detail["documents"] if item["id"] == doc_id)
            status = doc["processing_status"]
            error = doc.get("processing_error") or ""
            if status == "erro" and "ocr" not in doc and error.startswith("PDF sem texto selecionável"):
                raise IntegrationNotAvailable("server rejects image-only PDFs with the legacy message")
            check("image-only PDF completes OCR processing", status != "erro", doc)
            new_findings = [item for item in detail["findings"] if item["run_id"] not in initial_runs]
            if status == "concluido" and new_findings:
                break
            check("OCR and analysis complete before worker timeout", time.monotonic() < end, doc)
            time.sleep(2)
        check("OCR document flag is true", doc.get("ocr") is True, doc)
        affected = [item for item in new_findings
                    if any(str(source["document_id"]) == str(doc_id) for source in item["evidence"] or [])]
        notice = [item for item in affected if item["category"] == NOTICE]
        check("the notice finding uses evidence from the signed scan", len(notice) == 1, new_findings)
        equal("OCR finding notice is 45 days", notice_days(notice[0]["value"]), 45)
        for finding in affected:
            equal(f"OCR finding {finding['category']} status", finding["status"], "revisao_necessaria")
            check("OCR finding explains mandatory human review",
                  OCR_WARNING in (finding.get("gap_reason") or ""), finding)
            self.lawyer.request(f"/findings/{finding['id']}/publish", method="POST",
                                payload={"share_sources": True}, statuses=(409,))
        after = self.aurora.request(self.alfa)
        equal("OCR does not change what the client sees published", after["publications"], before["publications"])
        equal("OCR does not replace the client's notice", notice_values(after), notice_values(before))
        equal("OCR changes are queued for client-visible review", after["rules"]["atualizacao_em_revisao"], True)
        check("OCR upload stays internal", all(item["id"] != doc_id for item in after["documents"]), after["documents"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-bedrock", action="store_true")
    parser.add_argument("--read-only", action="store_true", help="allow only login and GET requests")
    parser.add_argument("--require-integrations", action="store_true", help="fail instead of skipping integrations not yet observed")
    parser.add_argument("--worker-timeout", type=float, default=180)
    args = parser.parse_args()
    url = os.getenv("KLAUZ_URL", "http://localhost:8000")
    try:
        read_only = read_only_mode(url, args.read_only, os.getenv("KLAUZ_ALLOW_MUTATIONS"))
    except ValueError as error:
        parser.error(str(error))
    demo = Demo(url, args.worker_timeout, read_only=read_only)
    print(f"Mode: {'read-only (GET and login only)' if read_only else 'full (resets and uploads enabled)'}", flush=True)
    results = []

    def run(label, action, *, ready=True, bedrock=False, writes=False):
        if bedrock:
            label = f"[Bedrock] {label}"
        if (writes and read_only) or not ready or (bedrock and args.skip_bedrock):
            status = "SKIP"
            reason = ("read-only mode" if writes and read_only else
                      "--skip-bedrock" if bedrock and args.skip_bedrock else "prerequisite failed")
            print(f"{status} {label}: {reason}", flush=True)
        else:
            print(f"RUN  {label}", flush=True)
            try:
                action()
            except IntegrationNotAvailable as error:
                status = "FAIL" if args.require_integrations else "SKIP"
                print(f"{status} {label}: {error}", flush=True)
            except Exception as error:
                status = "FAIL"
                print(f"{status} {label}: {type(error).__name__}: {error}", flush=True)
            else:
                status = "PASS"
                print(f"{status} {label}", flush=True)
        results.append(status)
        return status == "PASS"

    if not run("API health", lambda: expect_values("API health", Api(url).request("/health", timeout=15), {"status": "ok"})):
        return 1
    for user in DATASET["users"]:
        run(f"seed login {user['email']}", lambda: demo.login(user))
    has_admin = "admin" in demo.users
    try:
        reset = run("admin reset before (Bedrock on cache miss)", demo.reset, ready=has_admin, writes=True)
        inventory = run("seeded portfolio inventory", demo.inventory, ready=(read_only or reset) and len(demo.users) == 4)
        for code, entry in DATASET["expected"].items():
            if not read_only:
                run(f"initial portfolio {code}", lambda: demo.baseline(code, entry), ready=inventory)
        if read_only:
            run("client can open current published source without modifying the demo", demo.published_source_read_only, ready=inventory)
        run("[2] Qualidade evaluates the initial seed; customer cannot run it", demo.quality,
            ready=inventory, bedrock=True, writes=True)
        run("[3] Prazos: published deadlines, evidence and company scope", demo.deadlines, ready=inventory)
        run("[3] Prazos: simulate tenant-specific alerts", demo.alerts, ready=inventory, writes=True)
        run("[6] Structured termination and liability rules in the published portfolio",
            demo.structured_rules, ready=inventory)
        uploaded = run("upload / process formal amendment and unsigned minute", demo.upload, ready=inventory, bedrock=True, writes=True)
        pending = run("60-day finding and deadline; minute ignored; unreviewed publish blocked", demo.pending_finding, ready=uploaded, writes=True)
        run("client update in review, still 30 days", demo.client_pending, ready=uploaded)
        run("[3] Prazos: pending update visible to counsel only", lambda: demo.deadlines(pending=True), ready=uploaded)
        run("client cannot see findings or internal uploads before publish", lambda: demo.internal_access(True), ready=uploaded, writes=True)
        published = run("lawyer approves and publishes", demo.publish, ready=pending, writes=True)
        run("Aurora portal and detail show 60 days and new deadline", demo.client_published, ready=published)
        run("history preserves the 30-day publication", demo.history, ready=published)
        run("client cannot see findings or internal minute after publish", lambda: demo.internal_access(False), ready=published, writes=True)
        run("other contracts unchanged end-to-end", demo.unchanged, ready=published)
        run("Horizonte rejects known Aurora contracts, documents, sources and publications", demo.cross_company, ready=inventory)
        run("Horizonte cannot select Aurora as agent context", demo.cross_company_agent_context, ready=inventory, writes=True)
        run("Horizonte agent lists only CT-HOR-001", demo.horizon_agent, ready=inventory, bedrock=True, writes=True)
        run("Horizonte agent discloses no Alfa data when asked by code", demo.horizon_agent_targeted, ready=inventory, bedrock=True, writes=True)
        run("Aurora agent answers with current, openable evidence IDs", demo.aurora_agent, ready=published, bedrock=True, writes=True)
        run("[1] Agent answer has verification badge data and claim diagnostics", demo.verification,
            ready=demo.alfa_chat is not None, bedrock=True, writes=True)
        run("[3] Published contract PDF reports the new rule with evidence", demo.report_pdf, ready=published)
        run("[4] Compare original, signed amendment and internal minute", demo.comparison, ready=published)
        run("[5] Audit log links to a scoped agent trace drawer", demo.audit, ready=demo.alfa_chat is not None, bedrock=True, writes=True)
        run("[5] Audit log records document processing", demo.audit_processing, ready=published)
        run("[7] Office question queue, evidence-backed response and tenant scope", demo.office_question,
            ready=published, writes=True)
        run("[10] Search uploaded documents with situation and tenant scope", demo.document_search,
            ready=uploaded, bedrock=True, writes=True)
        run("lawyer agent cites external Basaltu legislation or precedents", demo.basaltu_agent, ready=inventory, bedrock=True, writes=True)
        run("Textract scan is OCR-flagged and requires review before publication", demo.ocr_upload, ready=inventory, bedrock=True, writes=True)
        run("[8] Signed PDF with malicious instruction is flagged and cannot publish",
            demo.injection, ready=published, bedrock=True, writes=True)
        run("[9] Contract create, edit and delete; authorized PDF upload and deletion",
            demo.contract_crud, ready=inventory, bedrock=True, writes=True)
    finally:
        run("admin reset after and verify all initial portfolios", demo.restore, ready=has_admin, writes=True)
    print("Summary: " + ", ".join(f"{results.count(status)} {status}" for status in ("PASS", "FAIL", "SKIP")))
    return int("FAIL" in results)


if __name__ == "__main__":
    raise SystemExit(main())
