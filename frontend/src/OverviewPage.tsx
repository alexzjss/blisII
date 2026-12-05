import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Building2, CalendarClock, Clock3, FileCheck2, History, MessageSquareText, ShieldAlert, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { categoryNames, formatDatesInText, labelCategories, moneyDate } from "./api";
import { LoadNotice, localTime } from "./ExtensionUi";
import { BusinessValue, CompanyOverview, contractStages, extensions, PendingItem, User } from "./extensionsApi";
import ContractCalendar from "./ContractCalendar";
import { stageLabels } from "./ContractTimeline";
import { useDeadlines } from "./DeadlinePage";
import { useWorkspacePortfolio, type ContractRow } from "./PortfolioData";
import { useQuestions } from "./QuestionsPage";
import { ManualBadge } from "./ManualDates";

const number = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
const metric = (value: number | null, suffix = "") => value == null ? "—" : number.format(value) + suffix;
const pendingTypes = {
  revisao: { icon: FileCheck2, label: "Revisão", tone: "amber" },
  duvida: { icon: MessageSquareText, label: "Dúvida", tone: "blue" },
  alerta_seguranca: { icon: ShieldAlert, label: "Segurança", tone: "red" },
  prazo: { icon: CalendarClock, label: "Prazo", tone: "blue" },
};

function ValueStrip({ value }: { value: BusinessValue }) {
  return <section className="value-strip" aria-label="Valor da operação">
    <div className="value-lead">
      <span className="overline"><Clock3 size={15} /> Tempo economizado</span>
      <strong>{metric(value.estimativa.horas_economizadas, " h")}</strong>
      <p><b>Estimativa:</b> {value.estimativa.premissa.replace(/^Estimativa:\s*/i, "")}</p>
    </div>
    {[
      ["Citações verificadas", metric(value.citacoes_verificadas)],
      ["Prazos monitorados", metric(value.prazos_monitorados)],
      ["Respostas verificadas", metric(value.respostas_verificadas_pct, "%")],
      ["Tempo médio de análise", metric(value.tempo_medio_analise_s, " s")],
    ].map(([label, amount]) => <div key={label} className="value-metric"><strong>{amount}</strong><span>{label}</span></div>)}
  </section>;
}

function CompanyCard({ company, contracts }: { company: CompanyOverview; contracts: ContractRow[] }) {
  const deadline = company.proximo_prazo;
  const contract = deadline && contracts.find((row) => row.id === deadline.contrato_id && row.deadline === deadline.data);
  return <Link className="card overview-company" to={`/clientes/${company.id}`}>
    <div className="extension-section-head">
      <span className="kpi-icon"><Building2 size={17} /></span>
      <span className="overview-company-link">Abrir carteira <ArrowRight size={14} /></span>
    </div>
    <h3>{company.nome}</h3>
    <dl className="overview-counts">
      {[
        ["Contratos", company.contratos], ["Documentos em revisão", company.documentos_pendentes ?? company.revisoes_pendentes],
        ["Dúvidas abertas", company.duvidas_abertas], ["Alertas de segurança", company.alertas_seguranca],
      ].map(([label, count]) => <div key={label}><dt>{label}</dt><dd>{count}</dd></div>)}
    </dl>
    <div className="overview-bands" aria-label="Prazos por faixa">
      <span className="badge badge-red">{company.prazos.atrasados} atrasados</span>
      <span className="badge badge-amber">{company.prazos["30"]} até 30 d</span>
      <span className="badge badge-blue">{company.prazos["60"]} em 31–60 d</span>
      <span className="badge badge-gray">{company.prazos["90"]} em 61–90 d</span>
    </div>
    <div className="overview-deadline">
      <CalendarClock size={16} aria-hidden="true" />
      <div><strong>Próximo prazo</strong><small>{deadline ? `${deadline.codigo} · ${labelCategories(deadline.categoria)} · ${moneyDate(deadline.data)} (${deadline.dias_restantes} d)` : "Nenhum prazo previsto."}{contract && contract.deadline_origem === "manual" && <> <ManualBadge justification={contract.rules.aviso_nao_renovacao?.ajuste_manual?.justificativa} /></>}</small></div>
    </div>
  </Link>;
}

function PendingRow({ item, questionId }: { item: PendingItem; questionId?: number }) {
  const { icon: Icon, label, tone } = pendingTypes[item.tipo];
  const summary = formatDatesInText(item.tipo === "revisao" ? labelCategories(item.resumo) : item.resumo);
  const contractLink = item.contrato_id == null ? undefined : `/contratos/${item.contrato_id}`;
  const href = item.tipo === "duvida" ? questionId ? `/duvidas?id=${questionId}` : "/duvidas"
    : item.tipo === "revisao" && contractLink ? contractLink + "?tab=achados"
    : item.tipo === "alerta_seguranca" && contractLink ? contractLink + "?tab=documentos"
    : item.link && /^\/(?![\/\\])/.test(item.link) ? item.link : contractLink;
  return <li>
    <span className={`badge badge-${tone}`}><Icon size={14} /> {label}</span>
    <div>{href ? <Link to={href}>{summary} <ArrowRight size={13} /></Link> : <strong>{summary}</strong>}{item.origem === "manual" && <> <ManualBadge justification={item.justificativa} /></>}
      <small>{[item.empresa, item.codigo, localTime(item.criado_em)].filter(Boolean).join(" · ")}</small>
    </div>
  </li>;
}

function Indicator({ label, count, total, detail, to }: { label: string; count: number | null; total?: number; detail: string; to: string }) {
  const percent = total && count != null ? Math.min(100, count / total * 100) : 0;
  return <Link to={to} className="card overview-indicator">
    <svg viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="25" className="indicator-track" /><circle cx="32" cy="32" r="25" className="indicator-fill" pathLength="100" strokeDasharray={`${percent} 100`} /><text x="32" y="37" textAnchor="middle">{metric(count)}</text></svg>
    <span><strong>{label}</strong><small>{detail}</small></span><ArrowRight size={15} />
    <span className="sr-only">: {metric(count)}</span>
  </Link>;
}

export default function OverviewPage({ user }: { user: User }) {
  const service = extensions(user);
  const panel = useQuery({ queryKey: ["painel", user.id], queryFn: service.overview });
  const value = useQuery({ queryKey: ["valor", user.id], queryFn: service.businessValue });
  const portfolio = useWorkspacePortfolio(user);
  const deadlines = useDeadlines(user);
  const data = panel.data;
  const officeQuestions = useQuestions(user, Boolean(data?.pendencias.some((item) => item.tipo === "duvida")));
  function findQuestion(item: PendingItem) {
    if (item.tipo !== "duvida") return undefined;
    const matches = officeQuestions.data?.filter((question) => question.status === "aberta" &&
      question.contract_id === item.contrato_id && question.company === item.empresa && question.text.slice(0, 240) === item.resumo &&
      (question.criada_em ?? null) === item.criado_em);
    return matches?.length === 1 ? matches[0].id : undefined;
  }
  const rows = portfolio.data?.rows || [];
  const revisions = data?.empresas.reduce((sum, company) => sum + (company.documentos_pendentes ?? company.revisoes_pendentes), 0);
  const questions = data?.empresas.reduce((sum, company) => sum + company.duvidas_abertas, 0);
  const countWithSource = rows.filter((row) => Object.keys(categoryNames).some((name) => row.rules[name]?.evidence_count > 0)).length;
  const countWithoutGap = rows.filter((row) => Object.keys(categoryNames).every((name) => row.rules[name]?.evidence_count > 0 && !row.rules[name]?.gap_reason)).length;
  const stages = contractStages.map((stage) => ({ stage, count: rows.filter((row) => row.stage === stage).length }));
  const peak = Math.max(1, ...stages.map(({ count }) => count));
  const reference = deadlines.data?.hoje;
  const weekAgo = Date.now() - 7 * 86_400_000;
  const recentPublications = data?.atividades.filter((item) => item.tipo === "publicacao" && item.quando && Date.parse(item.quando) >= weekAgo).length;
  return <div className="grid overview-page">
    <section className="welcome-hero">
      <div>
        <p>Olá, <strong>{user.name}</strong> <span>· Início</span></p>
        <h1>{revisions && user.role !== "admin" ? <>{revisions} {revisions === 1 ? "documento espera" : "documentos esperam"}<br /> a sua <em>revisão</em></> : <>Sua carteira, <em>em contexto.</em></>}</h1>
        <div className="hero-actions">
          <Link className="btn btn-primary" to={revisions && user.role !== "admin" ? "/revisoes" : "/contratos"}>{revisions && user.role !== "admin" ? "Revisar agora" : "Abrir contratos"} <ArrowRight size={16} /></Link>
          <Link className="btn btn-outline" to="/chat"><Sparkles size={16} /> Perguntar ao Klauz</Link>
        </div>
      </div>
      {recentPublications != null && <div className="hero-review-count"><strong>{recentPublications}</strong><span>Publicações nos últimos 7 dias</span><small>Entre os eventos recentes do painel</small></div>}
    </section>
    <LoadNotice loading={panel.isLoading || value.isLoading || portfolio.isLoading || deadlines.isLoading} error={panel.error || value.error || portfolio.error || deadlines.error} />
    <div className="overview-indicators">
      <Indicator count={value.data?.regras_publicadas ?? null} label="Conclusões publicadas" detail="Regras publicadas na carteira" to={user.role === "admin" ? "/contratos" : "/revisoes"} />
      <Indicator count={portfolio.data ? countWithSource : null} total={rows.length} label="Contratos com fonte" detail={portfolio.data ? `${countWithSource} de ${rows.length} com fontes vinculadas` : "Fontes vinculadas"} to="/fontes" />
      <Indicator count={questions ?? null} label="Dúvidas em aberto" detail="Aguardando resposta do escritório" to="/duvidas" />
    </div>
    <div className="dashboard-panels">
      <section className="card panel stages-panel">
        <div className="extension-section-head"><h2>Carteira de contratos</h2><Link className="overview-company-link" to="/contratos">Ver todos <ArrowRight size={14} /></Link></div>
        <p className="muted">{portfolio.data ? `${rows.length} contratos não arquivados` : "Contratos não arquivados"}</p>
        {portfolio.data && <div className="stage-bars" aria-label="Contratos por etapa">{stages.map(({ stage, count }) =>
          <Link to={`/contratos?etapa=${stage}`} key={stage} title={stageLabels[stage]} aria-label={`${stageLabels[stage]}: ${count} contratos. Filtrar carteira`}>
            <strong>{count}</strong><span className={count === peak ? "is-leading" : ""} style={{ height: Math.max(4, count / peak * 76) }} /><small>{stage === "aguardando_formalizacao" ? "Formalização" : stageLabels[stage]}</small>
          </Link>)}</div>}
      </section>
      {reference && <ContractCalendar today={reference} deadlines={deadlines.data?.itens || []} contracts={rows} />}
      <section className="card panel context-health">
        <h2>Saúde do contexto</h2>
        <p className="muted">Completude documental, não nota de risco jurídico.</p>
        <dl>
          <div><dt>Fontes vinculadas</dt><dd>{portfolio.data ? `${countWithSource} de ${rows.length}` : "—"} contratos</dd></div>
          <div><dt>Sem lacuna nas categorias analisadas</dt><dd>{portfolio.data ? `${countWithoutGap} de ${rows.length}` : "—"} contratos</dd></div>
          <div><dt>Conclusões publicadas</dt><dd>{metric(value.data?.regras_publicadas ?? null)} regras</dd></div>
        </dl>
        <Link to="/fontes" className="overview-company-link">Fontes e evidências <ArrowRight size={14} /></Link>
      </section>
    </div>
    {value.data && <ValueStrip value={value.data} />}
    {data && <>
      <section aria-labelledby="overview-companies">
        <h2 className="overview-heading" id="overview-companies">Empresas monitoradas</h2>
        {data.empresas.length ? <div className="grid overview-companies">{data.empresas.map((company) => <CompanyCard key={company.id} company={company} contracts={rows} />)}</div>
          : <p className="card panel muted">Nenhuma empresa monitorada.</p>}
      </section>
      <div className="grid overview-work">
        <section className="card panel"><h2>Pendências</h2>
          {data.pendencias.length ? <ul className="overview-list">{data.pendencias.map((item, i) => <PendingRow key={`${item.tipo}:${item.contrato_id}:${i}`} item={item} questionId={findQuestion(item)} />)}</ul>
            : <p className="extension-empty">Nenhuma pendência no momento.</p>}
        </section>
        <section className="card panel"><div className="extension-section-head"><h2>Atividade recente</h2><Link to="/auditoria" className="overview-company-link">Abrir auditoria <ArrowRight size={14} /></Link></div>
          {data.atividades.length ? <ul className="overview-list">{data.atividades.map((event) => <li key={event.id}>
            <span className="audit-dot"><History size={14} /></span><div><strong>{event.tipo === "upload" ? event.resumo : formatDatesInText(labelCategories(event.resumo))}</strong><small>{[event.contrato, event.usuario || "Sistema", localTime(event.quando)].filter(Boolean).join(" · ")}</small></div>
          </li>)}</ul> : <p className="extension-empty">Nenhuma atividade registrada.</p>}
        </section>
      </div>
    </>}
  </div>;
}
