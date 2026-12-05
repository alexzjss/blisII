import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, CalendarClock, Download, Mail } from "lucide-react";
import { Link } from "react-router-dom";
import { moneyDate } from "./api";
import { Deadline, extensions, User } from "./extensionsApi";
import { LoadNotice, Overlay, SectionIntro } from "./ExtensionUi";
import ContractCalendar from "./ContractCalendar";
import { useWorkspacePortfolio } from "./PortfolioData";
import { CalendarExport } from "./WorkspaceTools";
import { ManualBadge } from "./ManualDates";

const bands = [
  { id: "vencido", label: "Vencidos", tone: "red" },
  { id: "30", label: "Até 30 dias", tone: "amber" },
  { id: "60", label: "31 a 60 dias", tone: "blue" },
  { id: "90", label: "61 a 90 dias", tone: "gray" },
] as const;

function remaining(days: number) {
  if (days === 0) return "Vence hoje";
  const text = `${Math.abs(days)} ${Math.abs(days) === 1 ? "dia" : "dias"}`;
  return days > 0 ? `${text} restantes` : `${text} em atraso`;
}

export function useDeadlines(user: User) {
  return useQuery({ queryKey: ["prazos", user.id], queryFn: extensions(user).deadlines });
}

export function ClientDeadlines({ user }: { user: User }) {
  const deadlines = useDeadlines(user);
  const published = deadlines.data?.itens.filter((item) => item.status === "publicado" || item.origem === "manual").sort((a, b) => a.dias_restantes - b.dias_restantes) || [];
  return <section className="card panel extension-card">
    <div className="extension-section-head"><div><h2><CalendarClock size={17} /> Prazos</h2><p className="subtitle">Apenas datas-limite publicadas pelo escritório.</p></div><Link className="btn btn-outline" to="/prazos">Ver todos os prazos <ArrowRight size={15} /></Link></div>
    <LoadNotice loading={deadlines.isLoading} error={deadlines.error} />
    {deadlines.data && (!published.length ? <p className="muted">Nenhum prazo publicado no horizonte de 90 dias.</p> : <div className="deadline-preview">{published.slice(0, 3).map((item) =>
      <Link key={item.contract_id} to={`/contratos/${item.contract_id}`}><strong>{item.code}</strong><span>{moneyDate(item.data_limite)} · {remaining(item.dias_restantes)}{item.origem === "manual" && <> <ManualBadge justification={item.justificativa} /></>}</span></Link>)}</div>)}
  </section>;
}

export function DeadlinesPage({ user }: { user: User }) {
  const client = user.role === "cliente";
  const portfolio = useWorkspacePortfolio(user);
  const deadlines = useDeadlines(user);
  const simulation = useMutation({ mutationFn: extensions(user).simulateAlerts });
  const items = deadlines.data?.itens.filter((item) => !client || item.status === "publicado" || item.origem === "manual") || [];
  return <div className="grid extension-page">
    <SectionIntro label={client ? "Portal da empresa" : "Gestão de riscos"} title="Prazos de não renovação"
      detail={deadlines.data ? `Data de referência: ${moneyDate(deadlines.data.hoje)} · Horizonte de 90 dias` : "Acompanhe as datas-limite de aviso por contrato."}
      action={<div className="status-group"><CalendarExport />{!client && <button className="btn btn-gold" onClick={() => simulation.mutate()} disabled={simulation.isPending}><Mail size={17} /> {simulation.isPending ? "Simulando…" : "Simular alertas"}</button>}</div>} />
    <LoadNotice loading={deadlines.isLoading} error={deadlines.error || simulation.error} />
    {deadlines.data && <>
      <ContractCalendar today={deadlines.data.hoje} deadlines={items} contracts={portfolio.data?.rows || []} publishedOnly={client} />
      <div className="deadline-bands">{bands.map(({ id, label, tone }) => {
        const rows = items.filter((item) => item.faixa === id).sort((a, b) => a.dias_restantes - b.dias_restantes);
        return <section className={`card panel deadline-band deadline-${tone}`} key={id}>
          <div className="extension-section-head"><h2>{label}</h2><span className={`badge badge-${tone}`}>{rows.length}</span></div>
          {rows.length ? rows.map((item) => <DeadlineRow item={item} key={item.contract_id} />) : <p className="muted">Nenhum prazo nesta faixa.</p>}
        </section>;
      })}</div>
      <section className="card panel"><h2>Sem data-limite</h2>
        {deadlines.data.sem_data.length ? <ul className="extension-list">{deadlines.data.sem_data.map((item) => <li key={item.contract_id}><Link to={`/contratos/${item.contract_id}`}>{item.code}</Link><span>{item.motivo}</span></li>)}</ul> : <p className="muted">Nenhum contrato sem data nesta consulta.</p>}
      </section>
    </>}
    {simulation.data && <Overlay title="Simulação de alertas" close={simulation.reset}>
      <p className="subtitle">E-mails gerados para o horizonte de 30 dias. Nenhum e-mail foi enviado.</p>
      {simulation.data.enviados.length ? simulation.data.enviados.map((email, index) => <article className="extension-box" key={`${email.contract_code}:${index}`}>
        <span className="badge badge-blue">{email.contract_code}</span><h3>{email.assunto}</h3><p><strong>Para:</strong> {email.para}</p><p className="preserve-text">{email.corpo}</p>
      </article>) : <p className="extension-empty">Nenhum alerta a gerar neste período.</p>}
    </Overlay>}
  </div>;
}

function DeadlineRow({ item }: { item: Deadline }) {
  const pending = item.status === "atualizacao_em_revisao";
  return <article className="deadline-item"><Link to={`/contratos/${item.contract_id}`}><strong>{item.code}</strong> <ArrowRight size={13} /></Link>
    <span>{item.supplier} · {item.title}</span><strong>{moneyDate(item.data_limite)}{item.origem === "manual" && <> <ManualBadge justification={item.justificativa} /></>}</strong><span>{remaining(item.dias_restantes)}</span>
    <span className={`badge ${pending ? "badge-amber" : "badge-green"}`}>{pending ? "Atualização em revisão" : "Publicado"}</span>
  </article>;
}

export function ContractPdf({ user, id, code }: { user: User; id: number; code: string }) {
  const download = useMutation({
    mutationFn: () => extensions(user).pdf(id, code),
    onSuccess: (blob) => {
      const href = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = href;
      link.download = `Klauz-${code}.pdf`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(href), 1000);
    },
  });
  return <div><button className="btn btn-outline" onClick={() => download.mutate()} disabled={download.isPending}><Download size={15} /> {download.isPending ? "Preparando PDF…" : "Baixar relatório PDF"}</button><LoadNotice error={download.error} /></div>;
}
