import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, History } from "lucide-react";
import { Link } from "react-router-dom";
import { api, formatDatesInText, labelCategories } from "./api";
import { extensions, User } from "./extensionsApi";
import { LoadNotice, localTime, Overlay, readable, seconds, SectionIntro, VerificationBadge } from "./ExtensionUi";

const names: Record<string, string> = { upload: "Envio de documento", processamento: "Processamento", revisao: "Revisão", publicacao: "Publicação", pergunta_ia: "Pergunta à IA", alerta_simulado: "Alerta simulado", reset: "Reinício da demonstração", resposta_escritorio: "Resposta do escritório", alerta_seguranca: "Alerta de segurança" };
type FilterContract = { id: number; code: string };

export default function AuditPage({ user, renderAnswer }: { user: User; renderAnswer: (trace: import("./extensionsApi").AgentTrace) => ReactNode }) {
  const [contract, setContract] = useState("");
  const [kind, setKind] = useState("");
  const [trace, setTrace] = useState<number | null>(null);
  const contracts = useQuery({
    queryKey: ["audit-contracts", user.id],
    queryFn: async () => {
      const companies = await api<{ id: number }[]>("/companies");
      const results = await Promise.all(companies.map(({ id }) => api<FilterContract[]>(`/companies/${id}/contracts`)));
      return results.flat().sort((a, b) => a.code.localeCompare(b.code));
    },
  });
  const events = useQuery({ queryKey: ["auditoria", user.id, contract], queryFn: () => extensions(user).audit(contract) });
  const rows = (events.data || []).filter((event) => !kind || event.tipo === kind);
  return <div className="grid extension-page">
    <SectionIntro label="Trilha de evidências" title="Histórico e auditoria" detail="Veja quem fez o quê, em qual contrato e quais dados a IA consultou." />
    <section className="card panel">
      <div className="extensions-filters">
        <label>Contrato<select className="input" value={contract} onChange={(e) => setContract(e.target.value)}><option value="">Todos os contratos</option>{contracts.data?.map((item) => <option value={item.id} key={item.id}>{item.code}</option>)}</select></label>
        <label>Tipo de evento<select className="input" value={kind} onChange={(e) => setKind(e.target.value)}><option value="">Todos os tipos</option>{Object.entries(names).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></label>
      </div>
      <LoadNotice loading={events.isLoading || contracts.isLoading} error={events.error || contracts.error} />
      {events.data && (!rows.length ? <p className="extension-empty">Nenhum evento corresponde aos filtros.</p> : <ol className="audit-timeline">{rows.map((event) => <li key={event.id}>
        <span className="audit-dot"><History size={14} /></span>
        <div><div className="audit-meta"><span className={`badge ${event.tipo === "alerta_seguranca" ? "badge-red" : "badge-blue"}`}>{names[event.tipo] || event.tipo}</span><time dateTime={event.quando}>{localTime(event.quando)}</time></div>
          <h3>{event.tipo === "upload" ? event.resumo : formatDatesInText(labelCategories(event.resumo))}</h3><p className="muted">{event.usuario || "Sistema"}{event.contrato && ` · ${event.contrato}`}</p>
          {!event.trace_id && Object.keys(event.detalhes || {}).length > 0 && <details className="extension-details"><summary>Detalhes do evento</summary><pre>{readable(event.detalhes)}</pre></details>}
        </div>
        {event.trace_id != null && <button className="btn btn-outline" data-audit-trace={event.trace_id} onClick={() => setTrace(event.trace_id)}>Abrir rastreio <ArrowRight size={15} /></button>}
      </li>)}</ol>)}
    </section>
    {trace != null && <TraceDrawer user={user} id={trace} close={() => setTrace(null)} renderAnswer={renderAnswer} />}
  </div>;
}

function TraceDrawer({ id, user, close, renderAnswer }: { id: number; user: User; close: () => void; renderAnswer: (trace: import("./extensionsApi").AgentTrace) => ReactNode }) {
  const trace = useQuery({ queryKey: ["agent-trace", user.id, id], queryFn: () => extensions(user).trace(id) });
  const result = trace.data;
  return <Overlay title="Rastreio da pergunta à IA" close={close} drawer>
    <LoadNotice loading={trace.isLoading} error={trace.error} />
    {result && <>
      <div className="audit-meta"><span>{localTime(result.quando)}</span><span>{result.usuario}</span><VerificationBadge verification={result.verificacao} /></div>
      <h3>{result.pergunta}</h3>
      <dl className="extension-meta"><div><dt>Modelo</dt><dd>{result.modelo || "—"}</dd></div><div><dt>Duração</dt><dd>{seconds(result.duracao_s)}</dd></div></dl>
      <h3>Ferramentas consultadas</h3>
      {result.ferramentas?.length ? result.ferramentas.map((tool, index) => <details className="extension-details" key={index}><summary>{tool.nome}</summary><h4>Argumentos</h4><pre>{readable(tool.argumentos)}</pre><h4>Resultado</h4><pre>{readable(tool.resultado)}</pre></details>) : <p className="muted">Nenhuma ferramenta registrada.</p>}
      <h3>Resposta e citações</h3><div className="extension-box preserve-text">{renderAnswer(result)}</div>
      {!!result.citacoes?.length && <ul className="extension-list">{result.citacoes.map((citation) => <li key={citation.id}>{("document_id" in citation) ? <a href={`/api/documents/${citation.document_id}/file#page=${citation.page}`} target="_blank" rel="noreferrer">{citation.document_title} · p. {citation.page}</a> : <span>{citation.norma || citation.rotulo || citation.id} · {citation.source || "Fonte externa"}</span>}</li>)}</ul>}
      {result.verificacao && <div className="extension-box"><strong>Verificação</strong><p>{result.verificacao.frases_total} frases analisadas.</p>{result.verificacao.frases_sem_fonte.map((item, index) => <p key={index}><mark className="answer-unsupported">{item.texto}</mark><br /><small>{item.motivo}</small></p>)}</div>}
      <p><Link to="/chat" onClick={close}>Voltar ao assistente</Link></p>
    </>}
  </Overlay>;
}
