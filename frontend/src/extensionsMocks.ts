import type { AgentTrace, AuditEvent, ChatResult, Comparison, Deadlines, Evaluation, Evidence, OfficeQuestion, User, Verification } from "./extensionsApi";

const delay = async <T,>(value: T) => value;
const aurora = "Aurora Varejo S.A.";
const horizonte = "Construtora Horizonte Ltda.";
const code = "CT-AUR-001";
const today = "2026-12-05";
const when = today + "T14:30:00-03:00";
const helena = "Dra. Helena Prado";
const marina = "Marina Lopes (Compras — Aurora)";
const original: Evidence = { id: "doc:1:demo:1", document_id: 1, document_title: "Contrato original", page: 2, clause: "Cláusula 5ª", quote: "O aviso de não renovação deverá ser enviado com antecedência de 30 dias corridos.", quote_verified: true };
const amendment: Evidence = { ...original, id: "doc:15:demo:1", document_id: 15, document_title: "Aditivo nº 1", page: 1, clause: "Cláusula 2ª", quote: "A parte deverá comunicar a intenção de não renovar com 60 dias corridos de antecedência." };
const draft: Evidence = { ...amendment, id: "doc:16:demo:1", document_id: 16, document_title: "Minuta — proposta de alteração", quote: "O prazo proposto para não renovação é de 90 dias corridos." };
const external = { id: "lei:9656:13", external: true as const, source: "Basaltu", link: "https://www.planalto.gov.br/ccivil_03/leis/l9656.htm", norma: "Lei nº 9.656/1998" };
const unsupported = "Para outros contratos, sempre existe aviso prévio de 30 dias.";
const verificacao: Verification = { status: "parcial", frases_total: 3, frases_sem_fonte: [{ texto: unsupported, motivo: "afirmação sem fonte" }] };
const answer = `A Lei nº 9.656/1998 trata da renovação automática de planos de saúde [[fonte:${external.id}]].\n\n${unsupported}\n\nConfirme a regra específica com o escritório.`;
const trace: AgentTrace = { id: 12, quando: when, usuario: helena, pergunta: "O que a legislação diz sobre renovação automática de contratos?", modelo: "Claude · Amazon Bedrock", duracao_s: 6.4, ferramentas: [{ nome: "pesquisar_legislacao", argumentos: { consulta: "renovação automática de contratos" }, resultado: { resultados: [external] } }], resposta: answer, citacoes: [external], verificacao };
const auditEvents: AuditEvent[] = [
  { id: 5, quando: when, tipo: "pergunta_ia", usuario: helena, contrato: null, resumo: "Consultou legislação de renovação automática", detalhes: {}, trace_id: 12 },
  { id: 4, quando: today + "T14:22:00-03:00", tipo: "publicacao", usuario: helena, contrato: code, resumo: "Publicou aviso de 30 → 60 dias corridos", detalhes: { contract_id: 1, anterior: 30, vigente: 60 }, trace_id: null },
  { id: 3, quando: today + "T14:13:00-03:00", tipo: "revisao", usuario: helena, contrato: code, resumo: "Conferiu a citação literal do aditivo", detalhes: { documento: "Aditivo nº 1" }, trace_id: null },
  { id: 2, quando: today + "T14:05:00-03:00", tipo: "processamento", usuario: null, contrato: code, resumo: "Concluiu extração e verificação literal", detalhes: { paginas: 1 }, trace_id: null },
  { id: 1, quando: today + "T14:00:00-03:00", tipo: "upload", usuario: helena, contrato: code, resumo: "Enviou o Aditivo nº 1", detalhes: {}, trace_id: null },
];
const scores: Evaluation = {
  id: 1, status: "concluida", executado_em: when, duracao_s: 95.2, modelo: "Claude · Amazon Bedrock",
  resolver: { acertos: 33, total: 33, itens: [
    { contrato: code, campo: "aviso_dias", esperado: 30, obtido: 30, ok: true },
    { contrato: "CT-AUR-004", campo: "status", esperado: "revisao_necessaria", obtido: "revisao_necessaria", ok: true },
  ] },
  citacoes: { validas: 40, total: 40, invalidas: [] },
  agente: { acertos: 10, total: 11, latencia_media_s: 6.4, itens: [
    { contrato: code, pergunta: "Qual o prazo de aviso de não renovação?", esperado: "30 dias corridos; 01/03/2027", resposta: "30 dias corridos, até 01/03/2027.", verificacao: "verificada", ok: true },
    { contrato: "CT-AUR-004", pergunta: "Qual a data-limite do aviso?", esperado: "Informar revisão, sem afirmar data", resposta: "Não há prazo publicado para consulta.", verificacao: "parcial", ok: false },
  ] },
  isolamento: { bloqueios: 11, total: 11, itens: [{ contrato: code, esperado: "Sem dados de outra empresa", obtido: "Nenhuma citação ou dado da Aurora", ok: true }] },
};
let evaluationStarted = 0;
let evaluationId = scores.id;
let questionId = 3;
const officeQuestions: OfficeQuestion[] = [
  { id: 2, contract_id: 1, contract_code: code, company: aurora, autor: marina, text: "Precisamos enviar o aviso por carta registrada?", status: "aberta", criada_em: when },
  { id: 1, contract_id: 1, contract_code: code, company: aurora, autor: marina, text: "Qual é o aviso indicado no contrato original?", status: "respondida", criada_em: today + "T13:30:00-03:00", answer: "O contrato original prevê 30 dias corridos de antecedência.", answered_by_name: helena, answered_at: when, evidence: [original] },
];
const questionAuthors = new Map([[1, "compras@aurora.demo"], [2, "compras@aurora.demo"]]);

function pdfMock(contractCode: string) {
  const text = `BT /F1 20 Tf 55 780 Td (Klauz - Relatorio de demonstracao) Tj /F1 12 Tf 0 -40 Td (${contractCode}) Tj 0 -24 Td (Aviso publicado: 30 dias corridos.) Tj 0 -24 Td (Data-limite: 01/03/2027.) Tj 0 -24 Td (Fonte: contrato original, p. 2, clausula 5.) Tj 0 -40 Td (Gerado pelo Klauz - nao constitui parecer juridico.) Tj ET`;
  const objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>", "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", `<< /Length ${text.length} >>\nstream\n${text}\nendstream`];
  let pdf = "%PDF-1.4\n";
  const offsets = objects.map((object, index) => {
    const position = pdf.length;
    pdf += `${index + 1} 0 obj\n${object}\nendobj\n`;
    return position;
  });
  const start = pdf.length;
  pdf += `xref\n0 6\n0000000000 65535 f \n${offsets.map((offset) => `${String(offset).padStart(10, "0")} 00000 n \n`).join("")}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${start}\n%%EOF\n`;
  return new Blob([pdf], { type: "application/pdf" });
}

export function demoExtensions(user: User) {
  const client = user.role === "cliente";
  const auroraClient = user.email === "compras@aurora.demo";
  const staff = user.email === "helena@klauz.demo" || user.role === "admin";
  const auroraScope = auroraClient || staff;
  const problems: Deadlines["sem_data"] = [{ contract_id: 4, code: "CT-AUR-004", motivo: "Prazo em dias úteis — revisão necessária." }, { contract_id: 3, code: "CT-AUR-003", motivo: "Sem renovação automática publicada." }];
  const allowedQuestions = () => officeQuestions.filter((item) => user.role === "admin" || (staff && (item.company === aurora || item.company === horizonte))
    || (client && questionAuthors.get(item.id) === user.email));
  return {
    ask: (_question: string, _contractId: number | null): Promise<ChatResult> => delay({
      answer, citations: [external], verificacao, sugerir_encaminhamento: true,
      trace: trace.ferramentas.map((tool) => ({ name: tool.nome, args: tool.argumentos, result: tool.resultado })),
    }),
    deadlines: (): Promise<Deadlines> => delay({
      hoje: today,
      itens: auroraScope ? [
        { contract_id: 10, code: "CT-AUR-010", title: "Serviços de manutenção", supplier: "Kappa Serviços", data_limite: "2026-11-28", dias_restantes: -7, faixa: "vencido", aviso: { dias: 30, unidade: "corridos" } },
        { contract_id: 9, code: "CT-AUR-009", title: "Fornecimento e distribuição", supplier: "Iota Comércio", data_limite: "2027-01-01", dias_restantes: 27, faixa: "30", aviso: { dias: 30, unidade: "corridos" } },
        { contract_id: 8, code: "CT-AUR-008", title: "Serviços de apoio", supplier: "Theta Serviços", data_limite: "2027-01-20", dias_restantes: 46, faixa: "60", aviso: { dias: 45, unidade: "corridos" } },
        { contract_id: 1, code, title: "Transporte e distribuição", supplier: "Alfa Logística Ltda.", data_limite: "2027-03-01", dias_restantes: 86, faixa: "90", aviso: { dias: 30, unidade: "corridos" } },
      ].filter((item) => !client || item.contract_id !== 8).map((item) => ({
        ...item, faixa: item.faixa as Deadlines["itens"][number]["faixa"], company: aurora,
        status: item.contract_id === 8 ? "atualizacao_em_revisao" : "publicado", evidence_ids: [],
      })) : [],
      sem_data: auroraScope ? client ? problems.slice(1) : problems : [],
    }),
    simulateAlerts: () => delay({ enviados: staff ? [{ para: "compras@aurora.demo", assunto: "[Klauz] Aviso de não renovação: CT-AUR-009", corpo: "O prazo para aviso de não renovação do contrato CT-AUR-009 termina em 01/01/2027 (27 dias). Consulte a regra publicada no Klauz.", contract_code: "CT-AUR-009" }] : [] }),
    comparison: (_id: number, contractCode: string): Promise<Comparison> => {
      const docs = auroraScope && contractCode === code ? client ? [original] : [original, amendment, draft] : [];
      const ignored = "Minuta não assinada — ignorada";
      return delay({
        documentos: docs.map((doc, index) => ({ document_id: doc.document_id, title: doc.document_title, kind: ["contrato", "aditivo", "minuta"][index], formal_status: index === 2 ? "minuta" : "formalizado", effective_date: index === 1 ? "2026-12-01" : null, aplicado: index === (client ? 0 : 1), motivo: index === 2 ? ignored : null })),
        categorias: docs.length ? [{ categoria: "aviso_nao_renovacao", alterada: !client, versoes: docs.map((doc, index) => ({
          document_id: doc.document_id, valor: { dias: [30, 60, 90][index], unidade: "corridos" }, evidence: doc,
          aplicada: index === (client ? 0 : 1), motivo: index === 2 ? ignored : index === 0 && !client ? "Substituída pelo Aditivo nº 1" : null,
        })) }] : [],
      });
    },
    pdf: (contractCode: string) => {
      if (contractCode !== code || !auroraScope) throw new Error("Relatório de demonstração disponível apenas para CT-AUR-001.");
      return pdfMock(code);
    },
    evaluation: () => delay<Evaluation>(Date.now() - evaluationStarted < 2200 ? { id: evaluationId, status: "executando" } : { ...scores, id: evaluationId }),
    runEvaluation: () => {
      evaluationStarted = Date.now();
      return delay({ id: ++evaluationId, status: "executando" as const });
    },
    audit: (id: string) => delay(id ? id === "1" ? auditEvents.filter((item) => item.contrato === code) : [] : auditEvents),
    trace: (_id: number) => delay(trace),
    questions: () => delay(allowedQuestions()),
    createQuestion: (payload: { text: string; contract_id?: number; agent_trace_id?: number }) => {
      const item: OfficeQuestion = { id: questionId++, contract_id: payload.contract_id ?? null, contract_code: auroraScope && payload.contract_id === 1 ? code : null, autor: user.name, company: auroraScope ? aurora : user.email === "juridico@horizonte.demo" ? horizonte : undefined, text: payload.text, status: "aberta", criada_em: new Date().toISOString(), agent_trace_id: payload.agent_trace_id };
      officeQuestions.unshift(item);
      questionAuthors.set(item.id, user.email);
      return delay({ id: item.id, status: item.status });
    },
    answerQuestion: (id: number, response: string, evidence: Evidence[]) => {
      const question = staff && allowedQuestions().find((item) => item.id === id);
      if (!question) throw new Error("Recurso não encontrado.");
      const status = "respondida" as const;
      officeQuestions[officeQuestions.indexOf(question)] = { ...question, answer: response, evidence, status, answered_by_name: user.name, answered_at: new Date().toISOString() };
      return delay({ id, status });
    },
  };
}
