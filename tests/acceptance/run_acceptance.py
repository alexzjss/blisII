"""HTTP acceptance for Klauz (stdlib only).

Run locally: python tests/acceptance/run_acceptance.py
Non-loopback KLAUZ_URL defaults to read-only (GET requests and login only).
Never opt in to mutations on a shared demo. Use --read-only to force safe mode
even locally or with KLAUZ_ALLOW_MUTATIONS=1. --skip-bedrock skips chat and
uploads; admin resets still need Bedrock on a cold seed cache.
"""

import argparse
from http.cookiejar import CookieJar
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

    def request(self, path, *, method="GET", payload=None, multipart=None, statuses=(200,), timeout=300):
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
            check(f"{method} {path}: expected HTTP {statuses}",
                  response.status in statuses, (response.status, body[:600]))
            return json.loads(body) if response.headers.get_content_type() == "application/json" else body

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
        check("targeted cross-company question returns no citation", not result["citations"], result["citations"])
        transcript = json.dumps([result["answer"], [call["result"] for call in result["trace"]]], ensure_ascii=False)
        check("targeted question exposes no Aurora rule values, dates or source",
              not re.search(r"\b(?:30|60|90)\s+dias|2027-01-30|30/01/2027|30 de janeiro de 2027|"
                            r"2027-03-01|01/03/2027|alfa-aditivo-1\.pdf|\[\[fonte:", transcript, re.I),
              transcript)

    def aurora_agent(self):
        detail = self.aurora.request(self.alfa)
        current = [p for p in detail["publications"] if p["status"] == "publicado"]
        evidence = {str(item["id"]): item for p in current for item in p["evidence"]}
        result = self.aurora.request("/agent/ask", method="POST", payload={
            "question": "Qual é o aviso para não renovar o CT-AUR-001 e qual a data-limite? "
                        "Cite a fonte vigente e as evidências usadas no cálculo da data-limite.",
            "contract_id": detail["id"],
        })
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
        uploaded = run("upload / process formal amendment and unsigned minute", demo.upload, ready=inventory, bedrock=True, writes=True)
        pending = run("60-day finding and deadline; minute ignored; unreviewed publish blocked", demo.pending_finding, ready=uploaded, writes=True)
        run("client update in review, still 30 days", demo.client_pending, ready=uploaded)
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
        run("lawyer agent cites external Basaltu legislation or precedents", demo.basaltu_agent, ready=inventory, bedrock=True, writes=True)
        run("Textract scan is OCR-flagged and requires review before publication", demo.ocr_upload, ready=inventory, bedrock=True, writes=True)
    finally:
        run("admin reset after (Bedrock on cache miss)", demo.reset, ready=has_admin, writes=True)
    print("Summary: " + ", ".join(f"{results.count(status)} {status}" for status in ("PASS", "FAIL", "SKIP")))
    return int("FAIL" in results)


if __name__ == "__main__":
    raise SystemExit(main())
