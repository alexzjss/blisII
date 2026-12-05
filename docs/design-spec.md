# Klauz — especificação técnica do MVP (fatia vertical)

## Stack
- backend/: Python 3.11+, FastAPI, SQLAlchemy 2 + Alembic (or create_all + idempotent seed is OK for MVP), psycopg 3, pypdf, boto3, bcrypt, PyJWT, pytest.
- frontend/: React + Vite + TypeScript + Tailwind + React Router + TanStack Query. All UI text in pt-BR. Built static files are served by FastAPI (single container).
- docker-compose.yml: `app` (multi-stage Dockerfile: node build → python runtime) + `db` (postgres:16, named volume). Caddy service for HTTPS in prod profile (domain from env, e.g. `<ip>.sslip.io`).
- Storage: `StorageBackend` with S3 impl (env `S3_BUCKET`) and local-dir impl (default, docker volume). Files never public; downloads go through an authorized endpoint.
- Bedrock: boto3 `bedrock-runtime` Converse API, region `AWS_REGION` (default us-east-1), model `BEDROCK_MODEL_ID` default `us.anthropic.claude-sonnet-4-5-20250929-v1:0`, fallback `us.anthropic.claude-haiku-4-5-20251001-v1:0`. Credentials from the standard boto3 chain (never in code/frontend).
- Config via env (`.env.example` committed, no secret values).

## Data model (Postgres)
- Company(id, name, cnpj)
- User(id, email, name, password_hash, role: `advogado`|`cliente`|`admin`, company_id nullable for advogado/admin)
- LawyerAssignment(lawyer_id, company_id)
- Supplier(id, name)
- Contract(id, company_id, supplier_id, code (e.g. "CT-ALFA-001"), title, start_date, end_date nullable, stage default "vigente")
- Document(id, contract_id, company_id, kind: `contrato`|`aditivo`|`minuta`, title, formal_status: `formalizado`|`minuta`, effective_date nullable, sha256, storage_key, filename, pages, visibility: `interno`|`compartilhado`, uploaded_by, uploaded_at, processing_status: `pendente`|`processando`|`concluido`|`erro`, processing_error)
  - Never overwrite: a new upload is always a new row.
- Clause(id, document_id, page, clause_ref (e.g. "Cláusula 5.2" or "p.2"), text) — chunked from extracted page text by clause headings ("CLÁUSULA", "Cláusula", numbered "5.1"), fallback per page.
- DocumentExtraction(id, document_id, sha256, model_id, raw_json, created_at) — cache keyed by sha256 + prompt version; reuse on re-runs and demo reset.
- DocumentFact(id, document_id, category, value_json, quote, page, clause_ref, quote_verified bool)
- AmendmentLink(id, document_id, target_contract_code, amendment_number, effective_date, categories_changed json)
- AnalysisRun(id, contract_id, seq (monotonic per contract), status `pendente|processando|concluido|erro`, started_at, finished_at, model_id, input_tokens, output_tokens, duration_ms, error, context_snapshot_json)
- Finding(id, contract_id, run_id, category, value_json, status: `aguardando_revisao`|`revisado`|`revisao_necessaria`, gap_reason nullable, evidence_json (list of Evidence), ignored_json (docs ignored + reason), created_at)
- Review(id, finding_id, decision `confirmar|corrigir|manter_pendente`, old_value_json, new_value_json, justification, reviewer_id, created_at)
- Publication(id, contract_id, category, finding_id, value_json, evidence_json, status `publicado|historico`, published_by, published_at). Exactly one `publicado` per (contract, category); publishing moves the previous one to `historico`.
- Question(id, company_id, contract_id nullable, author_id, text, status `aberta|respondida`, answer, answered_by, answered_at, from_chat bool, chat_context_json)
- AgentTrace(id, user_id, company_id, contract_id nullable, question, tool_calls_json (name, args, result), answer, model_id, tokens, duration_ms, created_at)
- AuditEvent(id, entity, entity_id, action, actor_id, data_json, created_at)

Evidence = {id (stable: f"{document_id}:{page}:{clause_ref}"), document_id, document_title, document_kind, page, clause_ref, quote, quote_verified}.

## Categories
`vigencia` (start_date, end_date, term_months), `renovacao` (auto_renewal: true|false|null, renewal_period_months), `aviso_nao_renovacao` (notice_days int|null, unit `corridos|uteis`|null, reference text e.g. "antes do término da vigência"), `rescisao` (summary text, notice_days), `limitacao_responsabilidade` (summary text, cap text). UI table focuses on renovacao + aviso + computed deadline; rescisao/limitacao shown in contract detail.

## Pipeline
1. Upload (advogado only) → store file, sha256, create Document `pendente`. Validate: PDF, ≤10 MB, ≤50 pages, extractable text (≥200 chars) else `erro` with pt-BR message ("PDF sem texto selecionável — envie um PDF com texto ou cadastre manualmente"). Never produce findings from an `erro` doc.
2. Worker: DB-polling background thread (started on app startup; picks `pendente` docs/runs with `SELECT … FOR UPDATE SKIP LOCKED`; on startup re-queues stale `processando`). Survives page close; retries ≤2 with backoff on Bedrock throttling.
3. Extraction per document via Bedrock Converse with forced tool use (`toolChoice: {tool: {name: "registrar_fatos"}}`) using prompt `backend/app/prompts/extract.md` (authored by lead — do not rewrite) and the JSON schema in that file. Input: clause-chunked text with clause_ref + page labels. Cache by sha256.
4. Quote verification: normalize whitespace/case/accents-insensitive; quote must be a substring of the cited page text → `quote_verified`. Unverified facts are kept but force `revisao_necessaria`.
5. Resolver (pure Python, no LLM, fully unit-tested) `resolve(contract, documents, facts, links) -> {category: ResolvedRule}`:
   - Consider only docs with this contract_id AND company_id, processing `concluido`.
   - Docs with formal_status `minuta` or kind `minuta`: never applied; listed in `ignored` with reason "minuta/proposta não formalizada".
   - Base = the `contrato` doc (earliest effective_date if several). Base facts per category.
   - Amendments = `aditivo` + `formalizado`. If its AmendmentLink.target_contract_code ≠ contract.code → not applied, `ignored` reason "aditivo referencia outro contrato (X)" and the affected categories go `revisao_necessaria` (conflict).
   - Apply amendments ordered by effective_date (NOT upload time); an amendment with null effective_date → not applied + `revisao_necessaria` ("aditivo sem data de vigência identificada"). Two amendments with same effective_date and different values for a category → conflict → `revisao_necessaria`.
   - Each applied change appends evidence; the final value carries the full chain (base clause + amending clause), the most recent first.
   - Missing fact for category → value null, `revisao_necessaria`, gap_reason "Cláusula não localizada nos documentos formalizados — ausência de cláusula localizada não significa inexistência da obrigação."
   - Base/amendment fact `references_missing` (a referenced aditivo number not present among formalized docs of the contract) → `revisao_necessaria` with gap_reason naming the missing document.
   - Deadline: if renovacao.auto_renewal true AND end_date known AND notice unit `corridos` → `prazo_limite_aviso = end_date − notice_days` with a `calculo` object {data_base, antecedencia, unidade, resultado, evidence_ids}. Unit `uteis` or unknown → no calculation, `revisao_necessaria` ("dias úteis exigem revisão manual"). Use pure dates (no timezone shift).
6. AnalysisRun per contract: triggered by doc processing completion (only for that contract). Takes seq = max+1 at start; on finish, write findings only if its seq is still the max (stale run → status concluido but `superseded`, no findings written). Idempotent: if the resolved value+evidence equals the current published value, the new finding is still recorded but marked `revisado` automatically? NO — keep it simple: new findings always `aguardando_revisao` unless value_json and evidence ids are identical to the current publication, in which case auto-link to that publication (no pending state). This guarantees AC-03 (other 9 untouched) and AC-18 (no duplicates).
7. "Atualização em revisão" for a contract/category = exists a Finding newer than the current Publication that is not published, or a run/doc pending/processing for that contract.

## Authorization (backend, every endpoint + agent tools)
- JWT (HS256, `JWT_SECRET` env) in httpOnly cookie or Authorization header. Login email+senha.
- cliente: only own company_id; sees only Publications (status publicado + historico), docs with visibility `compartilhado`, questions of own company. Never Findings, Reviews, internal docs, AgentTraces of others. Unknown/other-company IDs → 404 (no existence leak).
- advogado: only assigned companies; full access there.
- admin: only seed/reset endpoints (not content).
- Source download/view endpoint checks the same rules (cliente only if doc `compartilhado` and referenced by a current/historic publication).
- Publish requires: finding status `revisado` (confirmed or corrected) AND all evidence docs `compartilhado` — UI offers "Compartilhar fontes e publicar" which sets visibility then publishes (audited).

## Agent (Bedrock Converse tool-use loop, max 5 tool rounds)
System prompt: `backend/app/prompts/agent_cliente.md` / `agent_advogado.md` (authored by lead — do not rewrite). Company scope comes from the JWT, never from model args.
Tools (JSON schemas, pt-BR descriptions):
- `listar_carteira()` → contracts in scope: code, supplier, title, and per category the value (cliente: current Publication only + `atualizacao_em_revisao` flag; advogado: current Finding marked `preliminar: true` if not published + current publication).
- `consultar_regra(contrato: str, categoria: str)` → contrato accepts code or supplier name (fuzzy, scoped). Returns value, status, gap_reason, evidence list (id, doc title, kind, page, clause_ref, quote), ignored docs with reasons, calculation, `atualizacao_em_revisao`. For cliente: published data only; when pending, include `aviso: "Há atualização em revisão pelo escritório; a regra publicada pode não estar atual."`.
- `consultar_historico(contrato: str)` → publications history (cliente) / + findings & reviews (advogado).
Answer format: model cites sources as `[[fonte:<evidence_id>]]`; frontend renders chips that open the source viewer. Response returns {answer, citations[], trace: tool_calls with args+results, suggest_question: bool}. Persist AgentTrace. If Bedrock fails → pt-BR error "IA indisponível no momento; os dados publicados continuam disponíveis abaixo." and the UI keeps working.

## API (prefix /api)
auth: POST /auth/login, POST /auth/logout, GET /me
companies: GET /companies (scoped)
contracts: GET /companies/{id}/contracts (portfolio rows incl. per-category value, status, deadline, pending flag, evidence count, last change), GET /contracts/{id} (detail: docs, findings or publications by role, history, questions)
documents: POST /contracts/{id}/documents (multipart: file, kind, formal_status, effective_date?, visibility), GET /documents/{id}/source?page= (page text + highlight ranges), GET /documents/{id}/file (authorized PDF stream), POST /documents/{id}/retry
findings: POST /findings/{id}/review {decision, new_value?, justification}, POST /findings/{id}/publish {share_sources: bool}, POST /contracts/{id}/publish-reviewed (batch; individual records)
agent: POST /agent/ask {question, contract_id?} 
questions: GET /questions, POST /questions {contract_id, text, from_chat, chat_context?}, POST /questions/{id}/answer
audit: GET /contracts/{id}/history
ops: GET /health, POST /admin/reset-demo (admin only; restores seed state, reusing extraction cache — must take < 30 s)
SSE or polling every 2 s for processing status.

## Frontend (pt-BR, attractive, Klauz brand)
Brand: "Klauz" wordmark, deep navy (#0B1F3A) + accent (#C9A227 gold) + neutral grays, Inter font, generous whitespace, cards, status badges with text (not color only), focus-visible, keyboard nav.
- /login: email/senha + "Entrar como" demo buttons (Advogada, Cliente Empresa A, Cliente Empresa B).
- Advogado: /clientes (assigned companies with counters) → /clientes/:id dashboard: KPI cards (contratos, renovação automática, prazos de aviso nos próximos 90 dias, revisões pendentes, dúvidas abertas) + portfolio table (Fornecedor, Contrato, Renovação automática, Aviso p/ não renovar, Data-limite do aviso, Situação, Fontes) with row highlight + "alterado" badge vs previous publication; /contratos/:id: tabs Resumo/Achados (review cards: value, evidence quote with page/clause, ignored docs, gap reason; Confirmar / Corrigir (modal with justification) / Manter pendente / Publicar), Documentos (upload dropzone with kind/status selects, processing status live), Histórico (timeline of AuditEvents + publication versions), Dúvidas; /duvidas inbox.
- Cliente: /portal: published portfolio table + amber banner "Atualização em revisão pelo escritório" on affected rows; contract detail with published conclusions, shared docs, history; chat drawer/page.
- Chat (both roles): message list, citation chips → side panel source viewer (page text with highlighted quote + "Abrir PDF"), collapsible "O que a IA recebeu" panel showing each tool call args + JSON result, button "Encaminhar dúvida ao escritório".
- Every list: empty, loading, error, forbidden states.
