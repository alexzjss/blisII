import { api, ApiError } from "./api";
import { demoExtensions } from "./extensionsMocks";
import type { DateOrigin } from "./ManualDates";

export type User = { id: number; email: string; name: string; role: "advogado" | "cliente" | "admin"; company_id: number | null };
export type Evidence = { id: string; document_id: number; document_title: string; document_kind?: string; page: number; clause_ref?: string; clause?: string; quote: string; quote_verified: boolean };
export type ExternalCitation = { id: string; external?: true; source?: string; link?: string; norma?: string; rotulo?: string };
export type Citation = Evidence | ExternalCitation;
export type ToolCall = { name: string; args: Record<string, unknown>; result: unknown };
export type Verification = { status: "verificada" | "parcial"; frases_total: number; frases_sem_fonte: { texto: string; motivo: string }[] };
export type ChatResult = { answer: string; citations: Citation[]; trace: ToolCall[]; suggest_question?: boolean; sugerir_encaminhamento?: boolean; verificacao?: Verification; trace_id?: number; agent_trace_id?: number };

export type Deadline = DateOrigin & { contract_id: number; code: string; title: string; supplier: string; company: string; data_limite: string; dias_restantes: number; faixa: "30" | "60" | "90" | "vencido"; aviso: { dias: number; unidade: string }; status: "publicado" | "atualizacao_em_revisao"; evidence_ids: string[] };
export type Deadlines = { hoje: string; itens: Deadline[]; sem_data: { contract_id: number; code: string; motivo: string }[] };
export type AlertEmail = { para: string; assunto: string; corpo: string; contract_code: string };

export type Comparison = {
  documentos: { document_id: number; title: string; kind: string; formal_status: string; effective_date: string | null; aplicado: boolean; motivo: string | null }[];
  categorias: { categoria: string; alterada: boolean; versoes: { document_id: number; valor: unknown; evidence?: Evidence | null; aplicada: boolean; motivo: string | null }[] }[];
};

export type QualityItem = { contrato?: string; campo?: string; pergunta?: string; esperado?: unknown; obtido?: unknown; resposta?: string; verificacao?: string; ok?: boolean };
export type Evaluation = {
  id: number; status: "executando" | "concluida" | "erro"; executado_em?: string | null; duracao_s?: number | null; modelo?: string | null; erro?: string;
  resolver?: { acertos: number; total: number; itens: QualityItem[] };
  citacoes?: { validas: number; total: number; invalidas: unknown[] };
  agente?: { status?: string; acertos?: number; total?: number; latencia_media_s?: number | null; itens?: QualityItem[] };
  isolamento?: { bloqueios: number; total: number; itens: QualityItem[] };
};

export type AuditEvent = { id: number; quando: string; tipo: string; usuario: string | null; contrato: string | null; resumo: string; detalhes: Record<string, unknown>; trace_id: number | null };
export type AgentTrace = { id: number; quando: string; usuario: string; pergunta: string; modelo: string; duracao_s: number; ferramentas: { nome: string; argumentos: Record<string, unknown>; resultado: unknown }[]; resposta: string; citacoes: Citation[]; verificacao?: Verification | null };
export type CompanyOverview = {
  id: number; nome: string; contratos: number; revisoes_pendentes: number; documentos_pendentes?: number; duvidas_abertas: number;
  prazos: Record<"atrasados" | "30" | "60" | "90", number>; alertas_seguranca: number;
  proximo_prazo: { contrato_id: number; codigo: string; categoria: string; data: string; dias_restantes: number } | null;
};
export type PendingItem = DateOrigin & { tipo: "revisao" | "duvida" | "alerta_seguranca" | "prazo"; contrato_id: number | null; codigo: string | null; empresa: string; resumo: string; criado_em: string | null; link: string | null };
export type Overview = { empresas: CompanyOverview[]; pendencias: PendingItem[]; atividades: (Omit<AuditEvent, "id" | "quando"> & { id: string; quando: string | null })[] };
export type BusinessValue = {
  contratos_monitorados: number; documentos_analisados: number; clausulas_indexadas: number; citacoes_verificadas: number;
  regras_publicadas: number; prazos_monitorados: number; prazos_proximos_90: number; duvidas_respondidas: number;
  duvidas_tempo_medio_horas: number | null; respostas_ia: number; respostas_verificadas_pct: number | null;
  tempo_medio_analise_s: number | null;
  estimativa: { minutos_manuais_por_documento: number; horas_manuais: number; horas_klauz: number | null; horas_economizadas: number; premissa: string };
};
export const contractStages = ["cadastro", "negociacao", "aguardando_formalizacao", "vigente", "encerrado"] as const;
export type ContractStage = typeof contractStages[number];
export const negotiationKinds = ["proposta", "reuniao", "aprovacao", "registro"] as const;
export type Negotiation = { occurred_on: string; kind: typeof negotiationKinds[number]; content: string; visibility: "interno" | "compartilhado"; document_id?: number };
export type TimelineEvent = {
  id: string; tipo: "negociacao" | "documento" | "publicacao" | "etapa"; data: string; titulo: string; descricao: string;
  visibilidade: Negotiation["visibility"]; autor: string | null; formalizado: boolean; kind: string | null; documento_id: number | null;
};
export type ContractTimeline = { etapa: ContractStage; etapas_validas: ContractStage[]; eventos: TimelineEvent[] };
export type OfficeQuestion = {
  id: number; contract_id: number | null; contract_code?: string | null; company?: string; autor?: string; text: string; status: "aberta" | "respondida"; criada_em?: string; answer?: string | null; answered_by_name?: string | null; answered_at?: string | null; evidence?: Evidence[]; agent_trace_id?: number | null;
};
type NewQuestion = { text: string; contract_id?: number; from_chat: boolean; agent_trace_id?: number };
type QuestionStatus = { id: number; status: OfficeQuestion["status"] };

const mockSetting = (import.meta as ImportMeta & { env: Record<string, string | undefined> }).env.VITE_KLAUZ_MOCKS;
type MockFeature = "chat" | "prazos" | "comparacao" | "pdf" | "avaliacao" | "auditoria" | "duvidas" | "regras" | "seguranca";
export const isMocked = (feature: MockFeature) => mockSetting === "true" || mockSetting?.split(",").some((name) => name.trim() === feature) === true;
export const extensionsMock = ["chat", "prazos", "comparacao", "pdf", "avaliacao", "auditoria", "duvidas", "regras", "seguranca"].some((feature) => isMocked(feature as MockFeature));
const post = (value?: unknown): RequestInit => ({ method: "POST", body: value === undefined ? undefined : JSON.stringify(value) });

function latestEvaluation() {
  return api<Evaluation | null>("/avaliacao/ultima").catch((error: unknown) => {
    if (error instanceof ApiError && error.status === 404 && error.message === "Nenhuma avaliação executada.") return null;
    throw error;
  });
}

export function extensions(user: User) {
  const demo = demoExtensions(user);
  const useMock = <T,>(feature: MockFeature, handler: () => T) => isMocked(feature) ? handler() : undefined;
  return {
    overview: () => api<Overview>("/painel"),
    businessValue: () => api<BusinessValue>("/valor"),
    timeline: (id: number) => api<ContractTimeline>(`/contracts/${id}/linha-do-tempo`),
    setStage: (id: number, stage: ContractStage) => api(`/contracts/${id}`, { ...post({ stage }), method: "PATCH" }),
    registerNegotiation: (id: number, entry: Negotiation) => api(`/contracts/${id}/negociacoes`, post(entry)),
    archiveNegotiation: (id: string) => api(`/negociacoes/${encodeURIComponent(id.replace(/^neg-/, ""))}`, { method: "DELETE" }),
    ask: (question: string, contractId: number | null) => useMock("chat", () => demo.ask(question, contractId))
      ?? api<ChatResult>("/agent/ask", post({ question, contract_id: contractId })),
    deadlines: () => useMock("prazos", demo.deadlines) ?? api<Deadlines>("/prazos?horizonte=90"),
    simulateAlerts: () => useMock("prazos", demo.simulateAlerts) ?? api<{ enviados: AlertEmail[] }>("/prazos/alertas/simular", post({ horizonte: 30 })),
    comparison: (id: number, code: string) => useMock("comparacao", () => demo.comparison(id, code)) ?? api<Comparison>(`/contracts/${id}/comparacao`),
    pdf: async (id: number, code: string) => {
      if (isMocked("pdf")) return demo.pdf(code);
      const response = await fetch(`/api/contracts/${id}/relatorio.pdf`);
      if (!response.ok || !response.headers.get("content-type")?.includes("application/pdf")) {
        throw new Error("O relatório PDF não está disponível para este contrato.");
      }
      return response.blob();
    },
    evaluation: () => useMock("avaliacao", demo.evaluation) ?? latestEvaluation(),
    runEvaluation: () => useMock("avaliacao", demo.runEvaluation) ?? api<Pick<Evaluation, "id" | "status">>("/avaliacao/executar", post()),
    audit: (id: string) => useMock("auditoria", () => demo.audit(id)) ?? api<AuditEvent[]>(`/auditoria?limite=50${id ? `&contract_id=${encodeURIComponent(id)}` : ""}`),
    trace: (id: number) => useMock("auditoria", () => demo.trace(id)) ?? api<AgentTrace>(`/agent/traces/${id}`),
    questions: () => useMock("duvidas", demo.questions) ?? api<OfficeQuestion[]>("/questions"),
    createQuestion: (payload: NewQuestion) => useMock("duvidas", () => demo.createQuestion(payload)) ?? api<QuestionStatus>("/questions", post(payload)),
    answerQuestion: (id: number, answer: string, evidence_ids: string[], evidence: Evidence[]) => useMock("duvidas", () => demo.answerQuestion(id, answer, evidence))
      ?? api<QuestionStatus>(`/questions/${id}/answer`, post({ answer, evidence_ids })),
  };
}
