import { FormEvent, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Archive, FileText, Flag, MessageSquareText, Plus, ShieldCheck } from "lucide-react";
import { categoryNames, moneyDate } from "./api";
import { LoadNotice, localTime } from "./ExtensionUi";
import { ContractStage, contractStages, extensions, Negotiation, negotiationKinds, User } from "./extensionsApi";

export const stageLabels: Record<ContractStage, string> = {
  cadastro: "Cadastro", negociacao: "Negociação", aguardando_formalizacao: "Aguardando formalização", vigente: "Vigente", encerrado: "Encerrado",
};
const kindLabels: Record<Negotiation["kind"], string> = { proposta: "Proposta", reuniao: "Reunião", aprovacao: "Aprovação", registro: "Registro" };
const eventTypes = { negociacao: MessageSquareText, documento: FileText, publicacao: ShieldCheck, etapa: Flag };
type TimelineDocument = { id: number; title: string; visibility?: string };

export function StageBadge({ stage }: { stage: ContractStage }) {
  return <span className={`badge stage-badge ${stage === "vigente" ? "badge-green" : stage === "aguardando_formalizacao" ? "badge-amber" : "badge-gray"}`}>{stageLabels[stage]}</span>;
}

export default function ContractTimeline({ user, id, documents, refresh }: {
  user: User; id: number; documents: TimelineDocument[]; refresh: () => void;
}) {
  const lawyer = user.role === "advogado";
  const service = extensions(user);
  const timeline = useQuery({ queryKey: ["linha-do-tempo", id, user.id], queryFn: () => service.timeline(id) });
  const data = timeline.data;
  const [visibility, setVisibility] = useState<Negotiation["visibility"]>("interno");
  const [selectedDocument, setSelectedDocument] = useState("");
  const [confirmArchive, setConfirmArchive] = useState<string | null>(null);
  const stageChange = useMutation({ mutationFn: (stage: ContractStage) => service.setStage(id, stage), onSuccess: refresh });
  const create = useMutation({
    mutationFn: ({ entry }: { entry: Negotiation; form: HTMLFormElement }) => service.registerNegotiation(id, entry),
    onSuccess: (_result, { form }) => { form.reset(); setVisibility("interno"); setSelectedDocument(""); refresh(); },
  });
  const archive = useMutation({
    mutationFn: (eventId: string) => service.archiveNegotiation(eventId),
    onSuccess: () => { setConfirmArchive(null); refresh(); },
  });
  const events = [...(data?.eventos || [])].filter((event) => user.role !== "cliente" || event.visibilidade === "compartilhado")
    .sort((a, b) => Date.parse(a.data) - Date.parse(b.data));
  const allowedDocuments = documents.filter((doc) => visibility === "interno" || doc.visibility === "compartilhado");
  const selectedEligible = allowedDocuments.some((doc) => String(doc.id) === selectedDocument) ? selectedDocument : "";
  const activeIndex = data ? contractStages.indexOf(data.etapa) : -1;
  const busy = stageChange.isPending || create.isPending || archive.isPending || timeline.isFetching;

  function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const content = String(fields.get("content") || "").trim();
    const kind = fields.get("kind") as Negotiation["kind"];
    const occurred_on = String(fields.get("occurred_on") || "");
    if (!content || !occurred_on || !negotiationKinds.includes(kind)) return;
    const documentId = Number(fields.get("document_id"));
    create.mutate({ form, entry: { occurred_on, kind, content, visibility, ...(documentId ? { document_id: documentId } : {}) } });
  }

  return <div className="grid contract-timeline">
    <section className="card panel">
      <div className="extension-section-head"><div><h2>Linha do tempo</h2><p className="subtitle">Da negociação à publicação, acompanhe a evolução do contrato.</p></div>
      </div>
      <LoadNotice loading={timeline.isLoading} error={timeline.error || stageChange.error} />
      {data && <>
        <ol className="stage-stepper" aria-label="Etapas do contrato">{contractStages.map((stage, i) => <li key={stage} aria-current={data.etapa === stage ? "step" : undefined} data-complete={i < activeIndex}>
          <span>{i + 1}</span><strong>{stageLabels[stage]}</strong>
        </li>)}</ol>
        {lawyer && <label className="stage-select">Alterar etapa
          <select className="input" value={stageChange.isPending ? stageChange.variables : data.etapa} disabled={busy}
            onChange={(event) => stageChange.mutate(event.target.value as ContractStage)}>
            {data.etapas_validas.map((stage) => <option key={stage} value={stage}>{stageLabels[stage]}</option>)}
          </select>
        </label>}
      </>}
    </section>
    {data && <div className={`grid timeline-columns${lawyer ? " timeline-editable" : ""}`}>
      <section className="card panel"><h2>Eventos do contrato</h2>
        <LoadNotice error={archive.error} />
        {!events.length ? <p className="extension-empty">Nenhum evento disponível.</p> : <ol className="audit-timeline contract-events">{events.map((event) => {
          const Icon = eventTypes[event.tipo];
          return <li key={`${event.tipo}:${event.id}`}><span className="audit-dot"><Icon size={15} /></span>
            <div><div className="audit-meta"><time dateTime={event.data}>{event.data.length === 10 ? moneyDate(event.data) : localTime(event.data)}</time>
              {(event.tipo === "negociacao" || event.tipo === "documento" || event.formalizado) && <span className={`badge ${event.formalizado ? "badge-green" : "badge-amber"}`}>{event.formalizado ? "Formalizado" : "Proposta — não formalizada"}</span>}
              {event.visibilidade === "interno" && <span className="badge badge-gray">Interno</span>}
            </div><h3>{event.tipo === "publicacao" ? `Publicação · ${categoryNames[event.titulo] || event.titulo}` : event.titulo}</h3>
            {event.descricao && event.tipo !== "documento" && event.tipo !== "publicacao" && <p className="preserve-text">{event.descricao.replace(/(cadastro|negociacao|aguardando_formalizacao|vigente|encerrado)/g, (stage) => event.tipo === "etapa" ? stageLabels[stage as ContractStage] : stage)}</p>}
            {event.autor && <small className="muted">{event.autor}</small>}
            {event.documento_id != null && documents.some((doc) => doc.id === event.documento_id) && <p><a className="breadcrumb" href={`/api/documents/${event.documento_id}/file`} target="_blank" rel="noreferrer"><FileText size={13} /> Abrir documento</a></p>}
            {lawyer && event.tipo === "negociacao" && (confirmArchive === event.id ? <div className="status-group">
              <button className="btn btn-danger" disabled={busy} onClick={() => archive.mutate(event.id)}>Confirmar arquivamento</button>
              <button className="btn btn-quiet" disabled={archive.isPending} onClick={() => { setConfirmArchive(null); archive.reset(); }}>Cancelar</button>
            </div> : <button className="btn btn-quiet timeline-archive" disabled={busy} onClick={() => { setConfirmArchive(event.id); archive.reset(); }}><Archive size={14} /> Arquivar negociação</button>)}
            </div>
          </li>;
        })}</ol>}
      </section>
      {lawyer && <section className="card panel negotiation-panel"><h2>Registrar negociação</h2>
        <p className="subtitle">Uma negociação não altera a regra publicada.</p>
        <form className="question-form" onSubmit={register}>
          <fieldset disabled={busy} className="negotiation-fields">
            <div className="negotiation-field-row">
              <label>Data<input name="occurred_on" type="date" className="input" required defaultValue={new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Sao_Paulo" }).format(new Date())} /></label>
              <label>Tipo<select name="kind" className="input">{negotiationKinds.map((kind) => <option key={kind} value={kind}>{kindLabels[kind]}</option>)}</select></label>
            </div>
            <label>Texto<textarea name="content" className="input" rows={3} required maxLength={2000} placeholder="Descreva o que foi discutido ou aprovado…" /></label>
            <label>Visibilidade<select className="input" value={visibility} onChange={(event) => {
              const next = event.target.value as Negotiation["visibility"];
              if (next === "compartilhado" && !documents.some((doc) => String(doc.id) === selectedDocument && doc.visibility === "compartilhado")) setSelectedDocument("");
              setVisibility(next);
            }}><option value="interno">Interno · só escritório</option><option value="compartilhado">Compartilhado com o cliente</option></select></label>
            <label>Documento (opcional)<select name="document_id" className="input" value={selectedEligible} onChange={(event) => setSelectedDocument(event.target.value)}><option value="">Sem documento vinculado</option>{allowedDocuments.map((doc) => <option value={doc.id} key={doc.id}>{doc.title}</option>)}</select></label>
            <button className="btn btn-gold" type="submit"><Plus size={15} /> {create.isPending ? "Registrando…" : "Registrar negociação"}</button>
          </fieldset>
          <LoadNotice error={create.error} />
        </form>
      </section>}
    </div>}
  </div>;
}
