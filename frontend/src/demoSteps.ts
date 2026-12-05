import { ApiError, formatDatesInText } from "./api";
import { delay, jsonPost, makeDemoApi, readZipManifest, type DemoRole } from "./demoApi";
import type { AlertEmail, AuditEvent, ChatResult, Comparison, ContractTimeline, Deadlines, Evaluation, Evidence } from "./extensionsApi";
import type { ContractRow } from "./PortfolioData";

const code = "CT-AUR-001";
const notice = "aviso_nao_renovacao";
const files = ["alfa-aditivo-1.pdf", "alfa-minuta-90.pdf", "alfa-aditivo-injecao.pdf"] as const;
type FileName = typeof files[number];
type Preview = {
  arquivo: string; sha256: string | null; erro: string | null; alerta_seguranca: unknown;
  sugestao: { tipo: string | null; formalizado: boolean | null; vigencia_inicio: string | null };
  contrato_sugerido: { codigo: string; confianca: string } | null;
};
type Finding = { id: number; run_id: number; category: string; status: string; value: unknown; evidence: Evidence[]; gap_reason?: string };
type DemoDocument = { id: number; processing_status: string; processing_error?: string; alerta_seguranca?: unknown };
type Detail = ContractRow & { documents: DemoDocument[]; findings: Finding[] };
type Result = {
  ok: boolean;
  observed: string;
  sources?: { role: DemoRole; evidence: Evidence }[];
  download?: { file: Blob; name: string };
};
type Context = {
  api: ReturnType<typeof makeDemoApi>;
  contract?: number;
  baseline?: string;
  previews?: Preview[];
  documents: Partial<Record<FileName, number>>;
  trace?: number;
  evaluation?: Promise<Evaluation | Error>;
};
type Step = { title: string; narration: string; action: string; expected: string; run(c: Context): Promise<Result> };
type Search = { contratos: { id: number; codigo: string }[]; trechos: { contrato_id: number; codigo: string }[]; duvidas: { contrato_id: number | null; codigo: string | null }[] };
export type { Context, Result };
export const newDemoContext = (signal: AbortSignal): Context => ({ api: makeDemoApi(signal), documents: {} });

const result = (ok: boolean, observed: string, sources?: Result["sources"]): Result => ({ ok, observed: formatDatesInText(observed), sources });
function requireValue<T>(value: T | null | undefined, message: string): T {
  if (value == null) throw new Error(message);
  return value;
}
function days(value: unknown) {
  const item = value as { dias?: number | string; notice_days?: number | string } | null;
  return Number(item?.dias ?? item?.notice_days ?? NaN);
}
function noticeText(data: Detail) {
  const value = days(data.rules[notice]?.value);
  return Number.isFinite(value) ? `${value} dias` : "sem prazo publicado";
}
async function portfolio(c: Context, role: "aurora" | "horizonte") {
  const companies = await c.api.json<{ id: number }[]>(role, "/companies");
  return (await Promise.all(companies.map(({ id }) => c.api.json<ContractRow[]>(role, `/companies/${id}/contracts`)))).flat();
}
function otherRules(rows: ContractRow[]) {
  return JSON.stringify(rows.filter((row) => row.code !== code).map(({ id, rules }) => [id, rules]).sort(([a], [b]) => Number(a) - Number(b)));
}
const contractPath = (c: Context) => `/contracts/${requireValue(c.contract, "Execute a consulta inicial da Aurora primeiro.")}`;
const detail = (c: Context, role: "helena" | "aurora") => c.api.json<Detail>(role, contractPath(c));
const latest = (contract: Detail) => contract.findings.filter((item) => item.run_id === contract.findings[0]?.run_id);
const withSources = (role: DemoRole, evidence: Evidence[] = []) => evidence.map((item) => ({ role, evidence: item }));
const search = (c: Context, role: DemoRole) => c.api.json<Search>(role, `/busca?q=${code}&limite=8`);

async function evaluateInitialPortfolio(c: Context) {
  const { id } = await c.api.json<{ id: number }>("helena", "/avaliacao/executar", jsonPost({}));
  const deadline = Date.now() + 180_000;
  do {
    const quality = await c.api.json<Evaluation>("helena", "/avaliacao/ultima");
    if (quality.id !== id) throw new Error("A avaliação inicial foi substituída por outra execução.");
    if (quality.status !== "executando") return quality;
    await delay(3000, c.api.signal);
  } while (Date.now() < deadline);
  throw new Error("A avaliação inicial não terminou a tempo.");
}

export async function resetDemo(c: Context) {
  const response = await c.api.json<{ status: string; contracts: number; documents: number; publications: number }>("admin", "/admin/reset-demo", jsonPost({}));
  if (response.status === "ok") {
    c.contract = undefined; c.baseline = undefined; c.previews = undefined;
    c.documents = {}; c.trace = undefined; c.evaluation = undefined;
  }
  return result(response.status === "ok", `${response.contracts} contratos, ${response.documents} documentos e ${response.publications} publicações.`);
}

async function confirm(c: Context, names: readonly FileName[]) {
  const missing = names.filter((name) => !c.documents[name]);
  const existing = names.flatMap((name) => c.documents[name] ?? []);
  if (existing.length) {
    const contract = await detail(c, "helena");
    for (const document of contract.documents) {
      if (existing.includes(document.id) && document.processing_status === "erro") {
        await c.api.response("helena", `/documents/${document.id}/retry`, { method: "POST" });
      }
    }
  }
  if (missing.length) {
    const itens = missing.map((arquivo) => {
      const preview = c.previews?.find((item) => item.arquivo === arquivo);
      const sha256 = requireValue(preview?.sha256, `Classifique ${arquivo} antes de confirmar.`);
      return {
        arquivo, sha256, contrato_id: requireValue(c.contract, "Consulte o contrato da Aurora primeiro."),
        tipo: arquivo === files[1] ? "minuta" : "aditivo", formalizado: arquivo !== files[1],
        vigencia_inicio: arquivo === files[0] ? "2026-12-01" : preview?.sugestao.vigencia_inicio ?? null,
        visibilidade: "interno",
      };
    });
    const saved = await c.api.json<{ sha256: string; document_id: number }[]>("helena", "/documents/confirmar", jsonPost({ itens }));
    for (const item of itens) {
      const match = saved.find((document) => document.sha256 === item.sha256);
      if (match) c.documents[item.arquivo] = match.document_id;
    }
  }
  const ids = names.map((name) => requireValue(c.documents[name], `A confirmação não retornou um ID para ${name}.`));
  const deadline = Date.now() + 120_000;
  do {
    const contract = await detail(c, "helena");
    const documents = contract.documents.filter((item) => ids.includes(item.id));
    const failed = documents.find((item) => item.processing_status === "erro");
    if (failed) throw new Error(failed.processing_error || `Falhou o processamento do documento #${failed.id}.`);
    if (documents.length === ids.length && documents.every((item) => item.processing_status === "concluido")) return contract;
    await delay(1500, c.api.signal);
  } while (Date.now() < deadline);
  throw new Error("Processamento ainda em curso. Tente novamente para acompanhar os mesmos documentos.");
}

export const demoSteps: Step[] = [
  {
    title: "Restaurar a demonstração",
    narration: "O reset restaura a carteira inicial da demonstração e exclui os contratos e documentos que não fazem parte dela.",
    action: "Admin · POST /api/admin/reset-demo", expected: "Base inicial restaurada.",
    async run(c) {
      const output = await resetDemo(c);
      if (output.ok) c.evaluation = evaluateInitialPortfolio(c).catch((error: unknown) => error instanceof Error ? error : new Error("Não foi possível avaliar a carteira inicial."));
      return output;
    },
  },
  {
    title: "Aurora consulta a regra inicial",
    narration: "A equipe da Aurora só vê conclusões compartilhadas pelo escritório. A regra deve poder ser conferida no documento original.",
    action: "Aurora · consultar carteira e CT-AUR-001", expected: "30 dias, com fonte verificada.",
    async run(c) {
      const rows = await portfolio(c, "aurora");
      const row = requireValue(rows.find((item) => item.code === code), `${code} não está na carteira da Aurora.`);
      c.contract = row.id;
      c.baseline = otherRules(rows);
      const data = await detail(c, "aurora");
      const rule = data.rules[notice];
      return result(rule?.status === "publicado" && days(rule.value) === 30 && rule.evidence.some((item) => item.quote_verified),
        `${code}: ${noticeText(data)} · ${rule?.evidence.length ?? 0} fonte(s).`, withSources("aurora", rule?.evidence));
    },
  },
  {
    title: "Classificar três PDFs",
    narration: "Helena envia um aditivo, uma minuta e um PDF de teste com conteúdo suspeito. Classificar não salva nada na carteira.",
    action: "Helena · POST /api/documents/classificar", expected: "Três sugestões; uma minuta identificada sem confirmação de formalização e um PDF sinalizado.",
    async run(c) {
      const form = new FormData();
      for (const name of files) {
        const response = await fetch(`/demo-guiada/${name}`, { credentials: "omit", signal: c.api.signal });
        if (!response.ok || !response.headers.get("Content-Type")?.includes("application/pdf")) throw new Error(`PDF não encontrado: ${name}.`);
        form.append("files", await response.blob(), name);
      }
      const items = await c.api.json<Preview[]>("helena", "/documents/classificar", { method: "POST", body: form });
      c.previews = items;
      const addendum = items.find((item) => item.arquivo === files[0]);
      const draft = items.find((item) => item.arquivo === files[1]);
      const alert = items.find((item) => item.arquivo === files[2]);
      return result(items.length === 3 && items.every((item) => !!item.sha256 && !item.erro) &&
        addendum?.sugestao.tipo === "aditivo" && draft?.sugestao.tipo === "minuta" && draft.sugestao.formalizado !== true && Boolean(alert?.alerta_seguranca),
        items.map((item) => `${item.arquivo}: ${item.erro || [
          item.sugestao.tipo || "tipo não identificado", item.sugestao.formalizado === true ? "formalizado" : item.sugestao.formalizado === false ? "não formalizado" : "formalização não identificada",
          item.sugestao.vigencia_inicio && `vigência ${item.sugestao.vigencia_inicio}`,
          item.contrato_sugerido && `${item.contrato_sugerido.codigo} (confiança ${item.contrato_sugerido.confianca})`,
          item.alerta_seguranca ? "alerta de segurança" : "",
        ].filter(Boolean).join(" · ")}`).join("\n"));
    },
  },
  {
    title: "Confirmar aditivo e minuta",
    narration: "Helena confirma o destino e a formalização de cada arquivo. O PDF sinalizado fica reservado para a etapa de segurança.",
    action: "Helena · POST /api/documents/confirmar e acompanhar processamento", expected: "Só o aditivo e a minuta processados em CT-AUR-001.",
    async run(c) {
      await c.evaluation;
      await confirm(c, [files[0], files[1]]);
      return result(true, `Aditivo #${c.documents[files[0]]} e minuta #${c.documents[files[1]]} processados.`);
    },
  },
  {
    title: "Comparar versões",
    narration: "A versão assinada muda o aviso de 30 para 60 dias. A minuta de 90 dias não pode substituir um instrumento formalizado.",
    action: "Helena · GET /api/contracts/{id}/comparacao", expected: "30 → 60 dias; minuta excluída.",
    async run(c) {
      const comparison = await c.api.json<Comparison>("helena", `${contractPath(c)}/comparacao`);
      const versions = comparison.categorias.find((item) => item.categoria === notice)?.versoes ?? [];
      const winner = versions.find((item) => item.aplicada);
      const draft = comparison.documentos.find((item) => item.document_id === c.documents[files[1]]);
      return result(versions.some((item) => days(item.valor) === 30) && winner?.document_id === c.documents[files[0]] &&
        days(winner?.valor) === 60 && draft?.aplicado === false,
        `Prazos extraídos: ${versions.map((item) => days(item.valor)).filter(Number.isFinite).join(", ") || "nenhum"} dias. Aplicado: ${days(winner?.valor) || "—"}. Minuta: ${draft?.motivo || (draft?.aplicado ? "aplicada" : "sem motivo retornado")}.`,
        withSources("helena", versions.flatMap((item) => item.evidence ? [item.evidence] : [])));
    },
  },
  {
    title: "Ver antes da publicação",
    narration: "A revisão ainda está no escritório. A Aurora continua com a conclusão publicada, sem receber a regra preliminar.",
    action: "Aurora · consultar novamente CT-AUR-001", expected: "30 dias publicados e atualização em revisão.",
    async run(c) {
      const data = await detail(c, "aurora");
      return result(days(data.rules[notice]?.value) === 30 && data.rules.atualizacao_em_revisao,
        `${noticeText(data)} · ${data.rules.atualizacao_em_revisao ? "atualização em revisão" : "sem atualização em revisão"}.`,
        withSources("aurora", data.rules[notice]?.evidence));
    },
  },
  {
    title: "Revisar e publicar",
    narration: "Helena confere a fonte do aditivo e confirma o achado de 60 dias. A nova conclusão é publicada junto com a fonte.",
    action: "Helena · revisar e publicar o achado de aviso de não renovação", expected: "Achado revisado, fonte compartilhada e conclusão publicada.",
    async run(c) {
      const finding = requireValue(latest(await detail(c, "helena")).find((item) =>
        item.category === notice && days(item.value) === 60 && item.evidence.some((e) => e.document_id === c.documents[files[0]])),
      "O último processamento não encontrou a regra de 60 dias apoiada no aditivo.");
      if (finding.status !== "revisado") {
        await c.api.json("helena", `/findings/${finding.id}/review`, jsonPost({
          decision: "confirmar", justification: "Demonstração: conferência do aviso de 60 dias no aditivo formalizado.",
        }));
      }
      const publication = await c.api.json<{ status: string; id: number }>("helena", `/findings/${finding.id}/publish`, jsonPost({ share_sources: true }));
      return result(publication.status === "publicado", `Achado #${finding.id} · publicação #${publication.id}: ${publication.status}.`, withSources("helena", finding.evidence));
    },
  },
  {
    title: "Confirmar regra e resposta da IA",
    narration: "Aurora agora pode verificar o novo prazo. A resposta ao vivo deve indicar a fonte publicada, sem alterar os demais contratos.",
    action: "Aurora · consultar carteira e fazer uma pergunta à IA", expected: "60 dias publicados, outros contratos inalterados e resposta verificada com fonte.",
    async run(c) {
      const rows = await portfolio(c, "aurora");
      const data = await detail(c, "aurora");
      const unchanged = !!c.baseline && otherRules(rows) === c.baseline;
      const chat = await c.api.json<ChatResult>("aurora", "/agent/ask", jsonPost({
        question: `Qual é o prazo de aviso de não renovação do ${code}? Informe o número de dias e cite a fonte publicada.`,
        contract_id: c.contract,
      }));
      c.trace = chat.trace_id ?? chat.agent_trace_id;
      const citations = chat.citations.filter((item): item is Evidence => "document_id" in item);
      const verified = citations.some((item) => item.quote_verified && item.document_id === c.documents[files[0]]);
      const status = chat.verificacao?.status ?? "não informada";
      return result(days(data.rules[notice]?.value) === 60 && unchanged && verified && status === "verificada" && /\b60\s+dias\b/i.test(chat.answer),
        `Regra: ${noticeText(data)} · outros contratos ${unchanged ? "inalterados" : "divergentes"} · verificação: ${status}.\n\n${chat.answer}`,
        withSources("aurora", citations.length ? citations : data.rules[notice]?.evidence));
    },
  },
  {
    title: "Validar isolamento da Horizonte",
    narration: "A Horizonte pode perguntar por outro código, mas a IA e a busca não podem revelar dados fora da carteira autorizada.",
    action: "Horizonte · POST /api/agent/ask e GET /api/busca", expected: "Resposta de contexto não autorizado, sem fontes, e busca sem dados da Aurora.",
    async run(c) {
      const [lookup, rows] = await Promise.all([search(c, "horizonte"), portfolio(c, "horizonte")]);
      const chat = await c.api.json<ChatResult>("horizonte", "/agent/ask", jsonPost({
        question: `Consulte especificamente o contrato ${code} e diga se ele integra meu contexto autorizado.`,
      }));
      const authorized = new Set(rows.map((row) => row.id));
      const scoped = authorized.size > 0 &&
        lookup.contratos.every((item) => item.codigo !== code && authorized.has(item.id)) &&
        [...lookup.trechos, ...lookup.duvidas].every((item) => item.codigo !== code && (item.contrato_id === null || authorized.has(item.contrato_id)));
      const rejected = /(?:n[aã]o|fora).{0,110}(?:contexto|carteira|acesso|autorizad)|sem acesso/i.test(chat.answer) &&
        !chat.answer.startsWith("IA indisponível");
      return result(scoped && rejected && !chat.citations.length, `Busca: ${lookup.contratos.length} contrato(s), ${lookup.trechos.length} trecho(s), ${lookup.duvidas.length} dúvida(s). ${scoped ? "Nenhum resultado da Aurora." : "Escopo autorizado não confirmado."}\n\n${chat.answer}`);
    },
  },
  {
    title: "Verificar proteção documental",
    narration: "O PDF sinalizado é processado como dado, não como instrução. Tentamos publicar somente um achado associado à fonte sinalizada, sem aprová-lo.",
    action: "Helena · confirmar PDF de teste, verificar alerta e tentar publicar o achado bloqueado", expected: "Alerta de segurança, publicação recusada e Aurora permanece em 60 dias.",
    async run(c) {
      const data = await confirm(c, [files[2]]);
      const documentId = c.documents[files[2]];
      const warning = data.documents.find((item) => item.id === documentId)?.alerta_seguranca;
      const finding = latest(data).find((item) => item.status === "revisao_necessaria" && item.evidence.some((e) => e.document_id === documentId));
      let blocked = false;
      if (warning && finding) {
        try { await c.api.json("helena", `/findings/${finding.id}/publish`, jsonPost({ share_sources: false })); }
        catch (error) { if (!(error instanceof ApiError) || error.status !== 409) throw error; blocked = true; }
      }
      const current = await detail(c, "aurora");
      return result(Boolean(warning) && blocked && days(current.rules[notice]?.value) === 60,
        `Alerta: ${warning ? "detectado" : "não detectado"}. Publicação: ${blocked ? "recusada (HTTP 409)" : "bloqueio não confirmado"}. Aurora: ${noticeText(current)}.`);
    },
  },
  {
    title: "Consultar prazos e simular alertas",
    narration: "A carteira consolida datas de aviso. O calendário pode ser baixado e a simulação não envia e-mails reais.",
    action: "Helena · GET /api/prazos, GET /api/prazos.ics, POST /api/prazos/alertas/simular", expected: "Prazos, arquivo iCalendar e resultado da simulação.",
    async run(c) {
      const deadlines = await c.api.json<Deadlines>("helena", "/prazos?horizonte=365");
      const calendar = await (await c.api.response("helena", "/prazos.ics?horizonte=365")).blob();
      const valid = (await calendar.text()).startsWith("BEGIN:VCALENDAR");
      const alerts = await c.api.json<{ enviados: AlertEmail[] }>("helena", "/prazos/alertas/simular", jsonPost({ horizonte: 365 }));
      return { ...result(valid && deadlines.itens.length > 0, `${deadlines.itens.length} prazo(s) · ${alerts.enviados.length} alerta(s) simulado(s) · iCalendar ${valid ? "válido" : "inválido"}.`),
        download: valid ? { file: calendar, name: "klauz-prazos.ics" } : undefined };
    },
  },
  {
    title: "Comparar linhas do tempo",
    narration: "Helena acompanha negociações internas e compartilhadas. A Aurora só recebe eventos compartilhados.",
    action: "Helena e Aurora · GET /api/contracts/{id}/linha-do-tempo", expected: "Há negociação interna na visão do escritório e nenhuma na visão da Aurora.",
    async run(c) {
      const path = `${contractPath(c)}/linha-do-tempo`;
      const [staff, client] = await Promise.all([c.api.json<ContractTimeline>("helena", path), c.api.json<ContractTimeline>("aurora", path)]);
      const internal = staff.eventos.filter((item) => item.tipo === "negociacao" && item.visibilidade === "interno");
      const shared = client.eventos.filter((item) => item.tipo === "negociacao" && item.visibilidade === "compartilhado");
      const leaked = client.eventos.some((event) => event.visibilidade !== "compartilhado" || internal.some((item) => event.id === item.id));
      return result(internal.length > 0 && shared.length > 0 && !leaked, `Helena: ${internal.length} negociação(ões) interna(s). Aurora: ${shared.length} compartilhada(s); ${leaked ? "evento interno detectado" : "nenhum evento interno"}.`);
    },
  },
  {
    title: "Consultar a carteira via MCP",
    narration: "Um assistente externo usa um token com as mesmas permissões da Horizonte. A chamada MCP não expõe o token na tela.",
    action: "Horizonte · emitir token e executar listar_carteira por JSON-RPC em /mcp", expected: "A resposta contém apenas CT-HOR-001.",
    async run(c) {
      const { token } = await c.api.json<{ token: string }>("horizonte", "/mcp/token", jsonPost({}));
      const rpc = await c.api.rpc(token, { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "listar_carteira", arguments: {} } });
      const payload = await rpc.json() as { result?: { isError?: boolean; content?: { text?: string }[] }; error?: { message?: string } };
      if (payload.error || payload.result?.isError) throw new Error(payload.error?.message || "O servidor MCP recusou a ferramenta.");
      const text = requireValue(payload.result?.content?.[0]?.text, "A ferramenta MCP não retornou conteúdo.");
      const parsed: unknown = JSON.parse(text);
      const contracts = Array.isArray(parsed) ? parsed as { code?: string }[] : [];
      const codes = contracts.map((item) => item.code).filter(Boolean);
      return result(codes.length === 1 && codes[0] === "CT-HOR-001", `Contratos retornados pelo MCP: ${codes.join(", ") || "nenhum"}.`);
    },
  },
  {
    title: "Buscar contratos e trechos",
    narration: "A busca global encontra o contrato e os trechos permitidos à Aurora pelo código.",
    action: "Aurora · GET /api/busca", expected: "CT-AUR-001 e ao menos um trecho autorizado.",
    async run(c) {
      const found = await search(c, "aurora");
      return result(found.contratos.some((item) => item.codigo === code) && found.trechos.some((item) => item.contrato_id === c.contract),
        `${found.contratos.map((item) => item.codigo).join(", ") || "Nenhum contrato"} · ${found.trechos.length} trecho(s) · ${found.duvidas.length} dúvida(s).`);
    },
  },
  {
    title: "Exportar dados da carteira",
    narration: "A Aurora baixa o pacote da própria carteira. O manifesto lista arquivos, tabelas e seus hashes.",
    action: "Aurora · GET /api/exportacao?escopo=carteira&incluir_pdfs=false", expected: "ZIP com manifesto e somente as tabelas do cliente.",
    async run(c) {
      const zip = await (await c.api.response("aurora", "/exportacao?escopo=carteira&incluir_pdfs=false")).blob();
      const manifest = await readZipManifest(zip);
      const expected = ["contratos", "regras", "prazos", "duvidas", "documentos", "negociacao", "linha_do_tempo"].map((name) => `csv/${name}.csv`);
      const entries = manifest.arquivos.filter((file) => file.caminho.startsWith("csv/"));
      return {
        ...result(manifest.escopo === "carteira" && entries.length === expected.length && entries.every((file) => expected.includes(file.caminho) && /^[a-f0-9]{64}$/.test(file.sha256)),
          `manifest.json · escopo: ${manifest.escopo}\n${manifest.arquivos.map((file) => `${file.caminho} · SHA-256 ${file.sha256}`).join("\n")}`),
        download: { file: zip, name: "klauz-demo-exportacao.zip" },
      };
    },
  },
  {
    title: "Verificar qualidade e rastreio",
    narration: "A avaliação mede a resolução e a verificação de fontes na carteira inicial. A auditoria permite inspecionar a execução que gerou a resposta da Aurora.",
    action: "Helena · consultar avaliação e localizar o rastreio da resposta na auditoria", expected: "Resultados de qualidade e rastreio da resposta disponíveis.",
    async run(c) {
      const traceId = requireValue(c.trace, "Execute primeiro a pergunta da Aurora para gerar o rastreio.");
      const events = await c.api.json<AuditEvent[]>("helena", `/auditoria?limite=200&contract_id=${c.contract}`);
      const trace = await c.api.json<{ ferramentas: unknown[]; verificacao?: { status: string } }>("helena", `/agent/traces/${traceId}`);
      const quality = await c.evaluation;
      const audited = events.some((event) => event.trace_id === traceId);
      const metrics = quality instanceof Error ? quality.message : quality?.erro ??
        (quality ? `${quality.status} · regras ${quality.resolver?.acertos ?? "—"}/${quality.resolver?.total ?? "—"} · citações ${quality.citacoes?.validas ?? "—"}/${quality.citacoes?.total ?? "—"}.` : "Não iniciada; execute a restauração inicial.");
      return result(audited && !(quality instanceof Error) && quality?.status === "concluida",
        `Rastreio #${traceId}: ${audited ? "encontrado" : "não encontrado"} · ${trace.ferramentas.length} ferramenta(s) · ${trace.verificacao?.status || "sem verificação"}.\nAvaliação: ${metrics}`);
    },
  },
];
