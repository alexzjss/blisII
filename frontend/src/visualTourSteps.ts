import { api } from "./api";
import { delay, jsonPost, type DemoRole } from "./demoApi";
import { demoSteps, resetDemo, type Context } from "./demoSteps";
import type { Evidence } from "./extensionsApi";

export type TourContext = Context & { questionId?: number; publishedNotice?: boolean };
type Step = {
  perfil: DemoRole;
  rota: (c: TourContext) => string;
  seletor: string;
  titulo: string;
  texto: string;
  acao?: (c: TourContext) => Promise<string | void>;
  apresentar?: (c: TourContext, signal: AbortSignal) => Promise<HTMLElement | void>;
};
const step = (data: Step) => ({
  ...data,
  async show(c: TourContext, signal: AbortSignal) {
    const route = data.rota(c);
    await waitFor(() => location.pathname + location.search === route ? document.querySelector("main") : null, signal, route);
    const presented = await data.apresentar?.(c, signal);
    return presented ?? find(data.seletor, signal);
  },
});
const on = (route: string) => () => route;
const contract = (c: TourContext) => {
  if (!c.contract) throw new Error("O contrato de demonstração ainda não foi identificado.");
  return `/contratos/${c.contract}`;
};
const question = (c: TourContext) => {
  if (!c.questionId) throw new Error("A dúvida de demonstração ainda não foi enviada.");
  return `/duvidas?id=${c.questionId}`;
};
const useExisting = (index: number) => async (c: TourContext) => {
  const result = await demoSteps[index].run(c);
  if (!result.ok) throw new Error(result.observed);
};

async function waitFor<T>(get: () => T | null, signal: AbortSignal, label: string, timeout = 15000): Promise<T> {
  const end = Date.now() + timeout;
  while (!signal.aborted && Date.now() < end) {
    const value = get();
    if (value) return value;
    await delay(100, signal);
  }
  signal.throwIfAborted();
  throw new Error(`Não foi possível encontrar: ${label}.`);
}
function find(selector: string, signal: AbortSignal) {
  return waitFor(() => Array.from(document.querySelectorAll<HTMLElement>(selector)).find((element) => element.getClientRects().length) ?? null, signal, selector);
}
function fill(input: HTMLInputElement, value: string) {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set?.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}
async function showSource(_c: TourContext, signal: AbortSignal) {
  const button = await find('[data-rule="aviso_nao_renovacao"] button.evidence-quote', signal);
  if (!button.parentElement?.querySelector(".source-text")) button.click();
  await find('[data-rule="aviso_nao_renovacao"] .source-text mark, .mobile-evidence[open] .source-text mark', signal);
}
export function closeTourDialogs() {
  Array.from(document.querySelectorAll<HTMLDialogElement>(".assistant-sheet[open], .global-search-dialog[open], .mobile-evidence[open], .extension-drawer[open]"))
    .reverse().forEach((dialog) => dialog.dispatchEvent(new Event("cancel", { cancelable: true })));
}

export const tourSteps = [
  step({ perfil: "admin", rota: on("/admin"), seletor: ".admin-reset-card",
    titulo: "Uma carteira pronta para a demonstração",
    texto: "O administrador restaura a carteira inicial. A partir daqui, cada perfil usa o sistema real e só vê o que está autorizado a consultar.",
    acao: async (c) => { const data = await resetDemo(c); if (!data.ok) throw new Error(data.observed); return data.observed; } }),
  step({ perfil: "aurora", rota: on("/portal"), seletor: ".portfolio-table",
    titulo: "A carteira da Aurora",
    texto: "O portal é a página inicial do cliente. A equipe de compras acompanha seus contratos e os prazos publicados pelo escritório.",
    acao: useExisting(1) }),
  step({ perfil: "aurora", rota: contract, seletor: '[data-rule="aviso_nao_renovacao"]',
    titulo: "A regra inicial: 30 dias",
    texto: "Neste contrato, o aviso de não renovação é de 30 dias. A conclusão publicada vem acompanhada da cláusula que a sustenta." }),
  step({ perfil: "aurora", rota: contract, seletor: ".mobile-evidence[open] .source-text, [data-rule] .source-text",
    titulo: "A fonte por trás da conclusão",
    texto: "O visualizador abre a página original e destaca o trecho usado para verificar a regra.", apresentar: showSource }),
  step({ perfil: "aurora", rota: contract, seletor: ".assistant-sheet[open] .message.assistant:has(.citation-chip)",
    titulo: "A Aurora pergunta ao assistente",
    texto: "O assistente responde ao vivo com base no contrato autorizado. A resposta traz uma citação que pode ser aberta para conferência.",
    async apresentar(c, signal) {
      if (!document.querySelector(".assistant-sheet[open]")) (await find(".assistant-launcher", signal)).click();
      const replies = () => Array.from(document.querySelectorAll<HTMLElement>(
        ".assistant-sheet[open] .message.assistant[data-trace], .assistant-sheet[open] .message.assistant:has(.chat-unavailable)",
      ));
      const prior = replies();
      const verified = prior.find((answer) => c.trace != null && Number(answer.dataset.trace) === c.trace);
      if (verified) return verified;
      const input = await find(".assistant-sheet[open] .chat-input input", signal) as HTMLInputElement;
      fill(input, "Qual é o prazo de aviso de não renovação do CT-AUR-001? Informe o número de dias e cite a fonte publicada.");
      const button = await waitFor(() => document.querySelector<HTMLButtonElement>(".assistant-sheet[open] .chat-input button:not(:disabled)"), signal, "Enviar pergunta ao assistente");
      button.click();
      const answer = await waitFor(() => replies().find((reply) => !prior.includes(reply)) ?? null, signal, "Nova resposta do assistente", 90000);
      if (answer.querySelector(".chat-unavailable")) throw new Error("O assistente está indisponível. Tente novamente.");
      if (!answer.querySelector(".citation-chip") || !answer.textContent?.includes("30 dias") || !answer.textContent.includes("Resposta verificada")) {
        throw new Error("A resposta não confirmou os 30 dias com verificação.");
      }
      c.trace = Number(answer.dataset.trace);
      return answer;
    } }),
  step({ perfil: "aurora", rota: question, seletor: ".library-question",
    titulo: "Uma dúvida chega ao escritório",
    texto: "A equipe pede confirmação sobre o prazo. A dúvida fica vinculada ao contrato e à trilha da conversa com a IA.",
    async acao(c) {
      if (c.questionId != null) return;
      const result = await api<{ id: number }>("/questions", jsonPost({
        contract_id: c.contract, agent_trace_id: c.trace, text: "O escritório pode confirmar o prazo vigente para avisar a não renovação do contrato Alfa?"
      }));
      c.questionId = result.id;
    } }),
  step({ perfil: "helena", rota: on("/inicio"), seletor: ".overview-work > section:first-child",
    titulo: "A mesa de trabalho de Helena",
    texto: "No início da área jurídica, o escritório vê as pendências da carteira, como dúvidas, prazos e achados que precisam de revisão." }),
  step({ perfil: "helena", rota: on("/envio-em-lote"), seletor: ".batch-table",
    titulo: "Três PDFs, sugestões e um alerta",
    texto: "O Klauz sugere destino, tipo e vigência antes de salvar qualquer arquivo. O terceiro PDF é sinalizado e não entra no envio.",
    acao: useExisting(2) }),
  step({ perfil: "helena", rota: (c) => contract(c) + "?tab=documentos", seletor: "[data-tour-documents]",
    titulo: "Só o aditivo e a minuta são enviados",
    texto: "Helena confirma dois documentos e aguarda o processamento. O PDF sinalizado fica de fora do contrato.",
    acao: useExisting(3) }),
  step({ perfil: "helena", rota: (c) => contract(c) + "?tab=comparacao", seletor: ".comparison-table",
    titulo: "Da regra de 30 à proposta de 60 dias",
    texto: "O aditivo formalizado muda o prazo para 60 dias. A minuta de 90 dias aparece na comparação, mas não altera a conclusão.",
    acao: useExisting(4) }),
  step({ perfil: "helena", rota: on("/revisoes"), seletor: ".library-grid > section:first-child .library-row[href*='tab=achados']",
    titulo: "A fila de revisão do escritório",
    texto: "O achado aguarda a conferência do escritório. O cliente continua vendo a última conclusão publicada até a revisão humana." }),
  step({ perfil: "helena", rota: on("/revisoes"), seletor: ".library-grid > section:nth-child(2) .library-row",
    titulo: "Helena revisa e publica com a fonte",
    texto: "O escritório confirma os 60 dias no aditivo assinado e publica a conclusão e a evidência para a Aurora.",
    async acao(c) {
      await useExisting(6)(c);
      c.publishedNotice = true;
    } }),
  step({ perfil: "helena", rota: question, seletor: ".library-question .extension-box",
    titulo: "O escritório responde à Aurora",
    texto: "Helena responde à dúvida. Quando o prazo já foi publicado, a resposta inclui a conclusão e a fonte compartilhada.",
    async acao(c) {
      question(c);
      let evidence: Evidence | undefined;
      if (c.publishedNotice) {
        const detail = await api<{ rules: Record<string, { evidence: Evidence[] }> }>(contract(c).replace("/contratos/", "/contracts/"));
        evidence = detail.rules.aviso_nao_renovacao?.evidence.find((item) => item.quote_verified);
        if (!evidence) throw new Error("A publicação não retornou uma fonte verificada.");
      }
      await api(`/questions/${c.questionId}/answer`, jsonPost({
        answer: c.publishedNotice
          ? "Confirmamos: o prazo publicado para aviso de não renovação do contrato Alfa é de 60 dias, conforme o aditivo formalizado."
          : "Recebemos sua dúvida. Consulte a conclusão vigente na carteira; o escritório informará quando houver uma atualização publicada.",
        evidence_ids: evidence ? [evidence.id] : [],
      }));
    } }),
  step({ perfil: "helena", rota: on("/prazos"), seletor: ".workspace-calendar",
    titulo: "Prazos no calendário",
    texto: "O calendário separa a data-limite de aviso do fim da vigência. O escritório também pode exportar os eventos para seu calendário." }),
  step({ perfil: "helena", rota: on("/auditoria"), seletor: ".extension-drawer[open] .extension-dialog-body",
    titulo: "Da resposta ao rastreio",
    texto: "A auditoria registra quem fez a pergunta, quais ferramentas consultaram a carteira e como a IA verificou as citações.",
    async apresentar(c, signal) { (await find(`[data-audit-trace="${c.trace}"]`, signal)).click(); } }),
  step({ perfil: "horizonte", rota: on("/portal"), seletor: ".portfolio-table",
    titulo: "A Horizonte tem uma carteira separada",
    texto: "O portal da Horizonte contém apenas o contrato CT-HOR-001. A pessoa conectada não recebe dados da Aurora.",
    async acao() {
      const companies = await api<{ id: number }[]>("/companies");
      const rows = (await Promise.all(companies.map(({ id }) => api<{ code: string }[]>(`/companies/${id}/contracts`)))).flat();
      if (rows.length !== 1 || rows[0].code !== "CT-HOR-001") throw new Error("A carteira da Horizonte não corresponde à base de demonstração.");
    } }),
  step({ perfil: "horizonte", rota: on("/portal"), seletor: ".global-search-dialog[open] .extension-dialog-body",
    titulo: "A busca também respeita os acessos",
    texto: "A Horizonte procura CT-AUR-001, mas nenhum resultado da Aurora aparece. Sugestões de trechos, quando presentes, pertencem apenas à própria carteira.",
    async apresentar(_c, signal) {
      (await find(".global-search-trigger", signal)).click();
      fill(await find("#workspace-search", signal) as HTMLInputElement, "CT-AUR-001");
      await waitFor(() => document.querySelector(".global-search-dialog[open] p.sr-only[role=status]"), signal, "Resultados da busca");
      const results = Array.from(document.querySelectorAll("#workspace-search-results [role=option]"));
      if (results.some((item) => !item.textContent?.includes("CT-HOR-001") || item.textContent.includes("CT-AUR-001"))) {
        throw new Error("A busca retornou um item fora do contrato autorizado da Horizonte.");
      }
    } }),
  step({ perfil: "aurora", rota: contract, seletor: ".mobile-evidence[open] .source-text, [data-rule] .source-text",
    titulo: "A Aurora vê 60 dias e a nova fonte",
    texto: "De volta ao portal autorizado, a regra publicada já mostra 60 dias. O trecho em destaque vem do aditivo, não da minuta.",
    async apresentar(c, signal) {
      const rule = await find('[data-rule="aviso_nao_renovacao"]', signal);
      if (!rule.textContent?.includes("60 dias")) throw new Error("A Aurora ainda não vê a regra publicada de 60 dias.");
      await showSource(c, signal);
    } }),
  step({ perfil: "aurora", rota: question, seletor: ".library-question .extension-box",
    titulo: "A resposta do escritório está disponível",
    texto: "A Aurora vê a dúvida marcada como respondida e pode consultar o retorno do escritório." }),
];
