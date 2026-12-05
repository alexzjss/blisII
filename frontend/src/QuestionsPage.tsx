import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, MessageSquareText, Send } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "./api";
import { Evidence, extensions, OfficeQuestion, User } from "./extensionsApi";
import { LoadNotice, localTime, SectionIntro } from "./ExtensionUi";

type ContractEvidence = {
  documents: { id: number; visibility: string }[];
  publications: { status: string; evidence?: Evidence[] }[];
};

export const useQuestions = (user: User, enabled = true) => useQuery({
  queryKey: ["questions", user.id], queryFn: extensions(user).questions, enabled,
});

export default function QuestionsPage({ user }: { user: User }) {
  const client = user.role === "cliente";
  const questions = useQuestions(user);
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState("");
  const [status, setStatus] = useState<OfficeQuestion["status"]>("aberta");
  const compose = client && params.get("nova") === "1";
  const rawContractId = Number(params.get("contract_id"));
  const contractId = Number.isSafeInteger(rawContractId) && rawContractId > 0 ? rawContractId : undefined;
  const contract = useQuery<{ id: number; code: string }>({ queryKey: ["contract", String(contractId)], queryFn: () => api(`/contracts/${contractId}`), enabled: compose && !!contractId });
  const service = extensions(user);
  const cache = useQueryClient();
  const create = useMutation({
    mutationFn: () => service.createQuestion({ text: text.trim(), contract_id: contract.data?.id, from_chat: false }),
    onSuccess: () => {
      setText("");
      setParams({});
      cache.invalidateQueries({ queryKey: ["questions"] });
      cache.invalidateQueries({ queryKey: ["painel"] });
    },
  });
  const requested = params.get("id");
  const rows = (questions.data || []).filter((question) => requested ? String(question.id) === requested : client || question.status === status);
  const open = questions.data?.filter((question) => question.status === "aberta").length;
  const answered = questions.data?.filter((question) => question.status === "respondida").length;
  return <div className="grid extension-page">
    <SectionIntro label={client ? "Portal da empresa" : "Atendimento jurídico"} title={client ? "Minhas dúvidas" : "Caixa de dúvidas"}
      detail={client ? "Acompanhe suas perguntas e confira as fontes compartilhadas nas respostas." : "Responda às perguntas das empresas e cite apenas evidências compartilhadas."}
      action={client && !compose ? <Link className="btn btn-gold" to="/duvidas?nova=1"><MessageSquareText size={16} /> Perguntar ao escritório</Link> : undefined} />
    {compose && <section className="card panel"><h2>Perguntar ao escritório</h2>
      {contract.data && <p className="subtitle">Sobre o contrato {contract.data.code}</p>}
      <LoadNotice loading={!!contractId && contract.isLoading} error={contract.error || create.error} />
      <form className="question-form" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
        <label>Sua pergunta<textarea className="input" rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="Escreva sua pergunta para o escritório…" required /></label>
        <div className="status-group"><button className="btn btn-gold" disabled={!text.trim() || create.isPending || (!!contractId && !contract.data)}><Send size={15} /> {create.isPending ? "Enviando…" : "Enviar pergunta"}</button><Link to="/duvidas" className="btn btn-quiet">Cancelar</Link></div>
      </form>
    </section>}
    <LoadNotice loading={questions.isLoading} error={questions.error} />
    {requested && <Link to="/duvidas" className="breadcrumb">Ver todas as dúvidas</Link>}
    {!client && !requested && <div className="tabs" aria-label="Filtrar dúvidas">
      <button className={`tab ${status === "aberta" ? "active" : ""}`} aria-pressed={status === "aberta"} onClick={() => setStatus("aberta")}>Abertas{open != null && ` · ${open}`}</button>
      <button className={`tab ${status === "respondida" ? "active" : ""}`} aria-pressed={status === "respondida"} onClick={() => setStatus("respondida")}>Respondidas{answered != null && ` · ${answered}`}</button>
    </div>}
    {questions.data && (rows.length ? rows.map((question) => <QuestionCard key={question.id} question={question} user={user} focused={Boolean(requested)} />) : <p className="card panel muted">{requested ? "Dúvida não encontrada." : `Nenhuma dúvida ${client ? "enviada" : status}.`}</p>)}
  </div>;
}

function QuestionCard({ question, user, focused }: { question: OfficeQuestion; user: User; focused: boolean }) {
  const responded = question.status === "respondida";
  return <article className="card panel library-question" aria-label={focused ? "Dúvida selecionada" : undefined}>
    <div className="extension-section-head"><div><h2>{question.text}</h2><div className="doc-subtitle">{[question.autor, question.company, question.criada_em && localTime(question.criada_em)].filter(Boolean).join(" · ")}</div>
      {question.contract_id != null && <Link className="breadcrumb" to={`/contratos/${question.contract_id}`}>{question.contract_code || "Abrir contrato"}</Link>}</div>
      <span className={`badge ${responded ? "badge-green" : "badge-amber"}`}>{responded ? "Respondida" : "Aberta"}</span></div>
    {question.answer && <div className="extension-box"><strong>Resposta do escritório</strong><p className="preserve-text">{question.answer}</p>
      <p className="doc-subtitle">{[question.answered_by_name, question.answered_at && localTime(question.answered_at)].filter(Boolean).join(" · ")}</p>
      {!!question.evidence?.length && <div className="question-citations">{question.evidence.map((item) => <a key={item.id} className="citation-chip" href={`/api/documents/${item.document_id}/file#page=${item.page}`} target="_blank" rel="noreferrer" title={item.quote}><FileText size={13} /> {item.document_title} · p. {item.page}</a>)}</div>}
    </div>}
    {user.role === "advogado" && !responded && <AnswerForm user={user} question={question} />}
  </article>;
}

function AnswerForm({ user, question }: { user: User; question: OfficeQuestion }) {
  const [open, setOpen] = useState(false);
  const [answer, setAnswer] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const cache = useQueryClient();
  const contract = useQuery({
    queryKey: ["contract", String(question.contract_id)],
    queryFn: () => api<ContractEvidence>(`/contracts/${question.contract_id}`),
    enabled: open && question.contract_id != null,
  });
  const documents = new Set(contract.data?.documents.filter((doc) => doc.visibility === "compartilhado").map((doc) => String(doc.id)));
  const evidence = Array.from(new Map(contract.data?.publications
    .flatMap((publication) => publication.evidence || [])
    .filter((item) => documents.has(String(item.document_id)))
    .map((item) => [item.id, item])).values());
  const chosen = evidence.filter((item) => selected.includes(item.id));
  const respond = useMutation({
    mutationFn: () => extensions(user).answerQuestion(question.id, answer.trim(), chosen.map((item) => item.id), chosen),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ["questions"] });
      void cache.invalidateQueries({ queryKey: ["painel"] });
    },
  });
  if (!open) return <button className="btn btn-outline" onClick={() => setOpen(true)}><MessageSquareText size={15} /> Escrever resposta</button>;
  return <form className="question-form" onSubmit={(e) => { e.preventDefault(); respond.mutate(); }}>
    <label>Resposta<textarea className="input" rows={3} value={answer} onChange={(e) => setAnswer(e.target.value)} required /></label>
    <fieldset><legend>Evidências compartilhadas</legend>
      <LoadNotice loading={question.contract_id != null && contract.isLoading} error={contract.error} />
      {!evidence.length && !contract.isFetching && !contract.error && <p className="muted">{question.contract_id ? "Nenhuma evidência publicada e compartilhada neste contrato." : "Esta pergunta não está vinculada a um contrato."}</p>}
      {evidence.map((item) => <label className="evidence-option" key={item.id}>
        <input type="checkbox" checked={selected.includes(item.id)} onChange={(e) => setSelected((ids) => e.target.checked ? [...ids, item.id] : ids.filter((id) => id !== item.id))} />
        <span><strong>{item.document_title} · p. {item.page} · {item.clause_ref || item.clause}</strong><small>“{item.quote}”</small></span>
      </label>)}
    </fieldset>
    <LoadNotice error={respond.error} />
    <div className="status-group"><button className="btn btn-gold" disabled={!answer.trim() || respond.isPending}><Send size={15} /> {respond.isPending ? "Enviando…" : "Responder"}</button><button className="btn btn-quiet" type="button" onClick={() => setOpen(false)}>Cancelar</button></div>
  </form>;
}
