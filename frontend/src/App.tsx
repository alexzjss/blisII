import { FormEvent, ReactNode, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle, ArrowLeft, ArrowRight, Building2, Check, CheckCircle2,
  ChevronRight, CircleHelp, Clock3, Download, FileCheck2, FileText, LoaderCircle,
  LogOut, MessageSquareText, Send, ShieldCheck, Sparkles, UploadCloud,
} from "lucide-react";
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, categoryNames, moneyDate } from "./api";

type User = { id: number; email: string; name: string; role: "advogado" | "cliente" | "admin"; company_id: number | null };
type Evidence = { id: string; document_id: number; document_title: string; page: number; clause_ref: string; quote: string; quote_verified: boolean };
type Rule = { value: any; status: string; evidence_count: number; evidence: Evidence[]; gap_reason?: string | null; calculation?: any };
type ContractRow = {
  id: number; company_id: number; code: string; supplier: string; title: string; end_date: string | null;
  deadline?: string | null; rules: Record<string, Rule> & { atualizacao_em_revisao: boolean; alterado: boolean };
};
type ChatResult = { answer: string; citations: Evidence[]; trace: any[]; suggest_question: boolean };

const landing = (user: User) => user.role === "cliente" ? "/portal" : user.role === "admin" ? "/admin" : "/clientes";
const cx = (...parts: (string | false | undefined)[]) => parts.filter(Boolean).join(" ");
const dateLabel = (value?: string | null) => moneyDate(value);

function LoadingState({ label = "Carregando informações..." }: { label?: string }) {
  return <div className="state-card loading"><LoaderCircle className="animate-spin" size={21} /> <span>{label}</span></div>;
}

function ErrorState({ error }: { error: Error }) {
  return <div className="state-card error"><AlertCircle size={20} /><p>{error.message}</p></div>;
}

function EmptyState({ title, detail }: { title: string; detail: string }) {
  return <div className="empty-state"><FileText size={25} /><h3>{title}</h3><p>{detail}</p></div>;
}

function HighlightedText({ text, ranges }: { text: string; ranges: { start: number; end: number }[] }) {
  if (!ranges.length) return <>{text}</>;
  const parts: ReactNode[] = [];
  let cursor = 0;
  [...ranges].sort((a, b) => a.start - b.start).forEach((range, index) => {
    if (range.start < cursor) return;
    parts.push(text.slice(cursor, range.start));
    parts.push(<mark key={index}>{text.slice(range.start, range.end)}</mark>);
    cursor = range.end;
  });
  parts.push(text.slice(cursor));
  return <>{parts}</>;
}

function App() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const session = useQuery<User>({
    queryKey: ["me"], queryFn: () => api("/me"), retry: false, refetchOnWindowFocus: false,
  });
  if (session.isLoading) return <LoadingState />;
  if (!session.data) {
    return location.pathname === "/login"
      ? <LoginPage onLogin={(user) => queryClient.setQueryData(["me"], user)} />
      : <Navigate to="/login" replace />;
  }
  if (location.pathname === "/login" || location.pathname === "/") {
    return <Navigate to={landing(session.data)} replace />;
  }
  return (
    <div className="app-shell">
      <Header user={session.data} onLogout={async () => {
        await api("/auth/logout", { method: "POST" });
        queryClient.clear();
      }} />
      <main className="main-content">
        <Routes>
          <Route path="/clientes" element={session.data.role === "advogado" ? <CompaniesPage /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/clientes/:id" element={session.data.role === "advogado" ? <CompanyPage /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/portal" element={session.data.role === "cliente" ? <PortalPage user={session.data} /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/admin" element={session.data.role === "admin" ? <AdminPage /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/contratos/:id" element={<ContractPage user={session.data} />} />
          <Route path="/duvidas" element={<QuestionsPage user={session.data} />} />
          <Route path="/chat" element={<ChatPage user={session.data} />} />
          <Route path="*" element={<Navigate to={landing(session.data)} replace />} />
        </Routes>
      </main>
    </div>
  );
}

function Header({ user, onLogout }: { user: User; onLogout: () => void }) {
  return (
    <header className="topbar">
      <Link to={landing(user)} className="brand" aria-label="Klauz, início">
        <span className="brand-mark">K</span> Klauz
      </Link>
      <nav className="main-nav" aria-label="Navegação principal">
        {user.role === "advogado" ? (
          <>
            <NavLink className={({ isActive }) => cx("nav-link", isActive && "active")} to="/clientes">Carteira</NavLink>
            <NavLink className={({ isActive }) => cx("nav-link", isActive && "active")} to="/duvidas">Dúvidas</NavLink>
            <NavLink className={({ isActive }) => cx("nav-link", isActive && "active")} to="/chat">Assistente IA</NavLink>
          </>
        ) : user.role === "admin" ? (
          <NavLink className={({ isActive }) => cx("nav-link", isActive && "active")} to="/admin">Administração</NavLink>
        ) : (
          <>
            <NavLink className={({ isActive }) => cx("nav-link", isActive && "active")} to="/portal">Meu portal</NavLink>
            <NavLink className={({ isActive }) => cx("nav-link", isActive && "active")} to="/chat">Assistente IA</NavLink>
            <NavLink className={({ isActive }) => cx("nav-link", isActive && "active")} to="/duvidas">Minhas dúvidas</NavLink>
          </>
        )}
      </nav>
      <div className="top-actions">
        <span className="user-pill">{user.name}</span>
        <button className="icon-btn" onClick={onLogout} title="Sair" aria-label="Sair"><LogOut size={16} /></button>
      </div>
    </header>
  );
}

function LoginPage({ onLogin }: { onLogin: (user: User) => void }) {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const login = useMutation({
    mutationFn: (payload: { email: string; password: string }) => api<User>("/auth/login", {
      method: "POST", body: JSON.stringify(payload),
    }),
    onSuccess: (user) => { onLogin(user); navigate(landing(user)); },
    onError: (err: Error) => setError(err.message),
  });
  const demoUsers = [
    { label: "Advogada — Helena Prado", email: "helena@klauz.demo" },
    { label: "Cliente — Aurora Varejo", email: "compras@aurora.demo" },
    { label: "Cliente — Construtora Horizonte", email: "juridico@horizonte.demo" },
    { label: "Administração", email: "admin@klauz.demo" },
  ];
  function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    login.mutate({ email, password });
  }
  return (
    <div className="login-page">
      <section className="login-brand-side">
        <Link to="/login" className="brand"><span className="brand-mark">K</span> Klauz</Link>
        <div className="login-message">
          <span className="eyebrow">Contexto jurídico confiável</span>
          <h1>Contratos claros. Decisões rastreáveis.</h1>
          <p>Uma ponte entre escritórios e empresas: regras revisadas por pessoas, respostas com fontes e contexto sempre visível.</p>
        </div>
        <div className="login-side-note">Ambiente de demonstração • Dados sintéticos</div>
      </section>
      <section className="login-form-side">
        <form className="card login-card" onSubmit={submit}>
          <span className="eyebrow">Acesso seguro</span>
          <h2>Entre na sua conta</h2>
          <p className="subtitle">Use seu e-mail e senha para continuar.</p>
          {error && <div className="alert error" role="alert">{error}</div>}
          <div className="login-fields">
            <div className="field"><label htmlFor="email">E-mail</label><input id="email" className="input" type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
            <div className="field"><label htmlFor="password">Senha</label><input id="password" className="input" type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></div>
            <button className="btn btn-primary" type="submit" disabled={login.isPending}>{login.isPending ? "Entrando..." : "Entrar"} <ArrowRight size={16} /></button>
          </div>
          <div className="demo-logins">
            <p>ENTRAR COMO — demonstração</p>
            {demoUsers.map((demo) => <button key={demo.email} type="button" className="demo-login" disabled={login.isPending} onClick={() => { setEmail(demo.email); setPassword("klauz2026"); setError(""); login.mutate({ email: demo.email, password: "klauz2026" }); }}>
              {demo.label}<ChevronRight size={14} style={{ float: "right" }} />
            </button>)}
          </div>
        </form>
      </section>
    </div>
  );
}

function AdminPage() {
  const reset = useMutation({
    mutationFn: () => api("/admin/reset-demo", { method: "POST" }),
  });
  return <div className="page narrow-page">
    <div className="page-intro"><div><span className="eyebrow">Ambiente de demonstração</span><h1>Administração</h1><p className="subtitle">Recrie a carteira sintética, extraia os documentos iniciais e publique as regras revisáveis.</p></div></div>
    <section className="card admin-reset-card">
      <div className="section-heading"><div><span className="eyebrow">Dados da demonstração</span><h2>Reiniciar carteira</h2></div><ShieldCheck size={22} color="#176b54" /></div>
      <p>Esta ação remove alterações feitas na demonstração e processa novamente os documentos iniciais. A extração usa o modelo configurado no servidor.</p>
      {reset.error && <div className="alert error" role="alert">{(reset.error as Error).message}</div>}
      {reset.data && <pre className="admin-result">{JSON.stringify(reset.data, null, 2)}</pre>}
      <button className="btn btn-primary" disabled={reset.isPending} onClick={() => {
        if (window.confirm("Reiniciar a carteira de demonstração e descartar as alterações?")) reset.mutate();
      }}>{reset.isPending ? <><LoaderCircle size={15} className="animate-spin" /> Processando documentos...</> : "Reiniciar demonstração"}</button>
    </section>
  </div>;
}

function CompaniesPage() {
  const companies = useQuery<any[]>({ queryKey: ["companies"], queryFn: () => api("/companies") });
  const openQuestions = useQuery<any[]>({ queryKey: ["questions"], queryFn: () => api("/questions") });
  if (companies.isLoading) return <LoadingState />;
  if (companies.error) return <ErrorState error={companies.error as Error} />;
  return <>
    <div className="page-intro"><div><span className="eyebrow">Escritório de advocacia</span><h1>Carteira de clientes</h1><p className="subtitle">Acompanhe as regras publicadas e os achados que precisam da sua revisão.</p></div><Link className="btn btn-gold" to="/chat"><Sparkles size={16} /> Perguntar à IA</Link></div>
    <div className="grid company-grid">
      {companies.data?.map((company) => <CompanyCard key={company.id} company={company} questions={openQuestions.data || []} />)}
      {!companies.data?.length && <div className="card"><EmptyState title="Nenhuma empresa atribuída" detail="As empresas vinculadas à sua carteira aparecerão aqui." /></div>}
    </div>
  </>;
}

function CompanyCard({ company, questions }: { company: any; questions: any[] }) {
  const contracts = useQuery<ContractRow[]>({
    queryKey: ["contracts", company.id], queryFn: () => api(`/companies/${company.id}/contracts`),
  });
  const pending = contracts.data?.filter((item) => item.rules.atualizacao_em_revisao).length || 0;
  const open = questions.filter((item) => item.status === "aberta").length;
  return <Link to={`/clientes/${company.id}`} className="card company-card">
    <div style={{ display: "flex", justifyContent: "space-between" }}><div className="brand-mark"><Building2 size={16} /></div><ArrowRight size={17} color="#98a3b0" /></div>
    <h2 style={{ marginTop: 17 }}>{company.name}</h2><span className="company-meta">CNPJ {company.cnpj}</span>
    <div className="company-counts"><span>{contracts.data?.length ?? "—"} contratos</span><span>{pending} revisões</span><span>{open} dúvidas</span></div>
  </Link>;
}

function CompanyPage() {
  const { id = "" } = useParams();
  return <Portfolio companyId={id} title="Carteira de contratos" isClient={false} />;
}

function PortalPage({ user }: { user: User }) {
  return <Portfolio companyId={String(user.company_id || "")} title="Contratos da sua empresa" isClient />;
}

function Portfolio({ companyId, title, isClient }: { companyId: string; title: string; isClient: boolean }) {
  const contracts = useQuery<ContractRow[]>({
    queryKey: ["contracts", companyId], queryFn: () => api(`/companies/${companyId}/contracts`),
    enabled: Boolean(companyId), refetchInterval: 4_000,
  });
  const questions = useQuery<any[]>({ queryKey: ["questions"], queryFn: () => api("/questions") });
  const rows = contracts.data || [];
  const autoRenew = rows.filter((row) => renewalValue(row.rules.renovacao?.value) === true).length;
  const upcoming = rows.filter((row) => {
    if (!row.deadline) return false;
    const days = (new Date(`${row.deadline}T12:00:00Z`).getTime() - Date.now()) / 86_400_000;
    return days >= 0 && days <= 90;
  }).length;
  const pending = rows.filter((row) => row.rules.atualizacao_em_revisao).length;
  const openQuestions = questions.data?.filter((item) => item.status === "aberta").length || 0;
  if (contracts.isLoading) return <LoadingState />;
  if (contracts.error) return <ErrorState error={contracts.error as Error} />;
  return <>
    <div className="page-intro">
      <div><span className="eyebrow">{isClient ? "Portal da empresa" : "Visão do escritório"}</span><h1>{title}</h1><p className="subtitle">{isClient ? "Conclusões publicadas pelo escritório, com acesso às fontes compartilhadas." : "Visão atualizada das regras, prazos e pendências de revisão."}</p></div>
      {!isClient && <Link className="btn btn-primary" to="/duvidas"><CircleHelp size={16} /> Caixa de dúvidas</Link>}
    </div>
    <div className="grid kpi-grid">
      <Kpi label="Contratos na carteira" value={rows.length} note="Empresas atribuídas" />
      <Kpi label="Renovação automática" value={autoRenew} note={`de ${rows.length} contratos`} />
      <Kpi label="Avisos nos próximos 90 dias" value={upcoming} note="Prazo calculado em dias corridos" />
      <Kpi label={isClient ? "Atualizações em revisão" : "Revisões pendentes"} value={pending} note={isClient ? "Aguardando o escritório" : "Ação necessária"} />
      <Kpi label="Dúvidas abertas" value={openQuestions} note="Aguardando retorno" />
    </div>
    {isClient && pending > 0 && <div className="alert"><Clock3 size={16} style={{ verticalAlign: "middle", marginRight: 8 }} />Há uma atualização em revisão pelo escritório. A regra publicada pode não estar atual.</div>}
    <section className="card table-card">
      <div className="section-heading"><h2>Regras contratuais</h2><span className="muted" style={{ fontSize: 12 }}>{rows.length} contratos</span></div>
      {!rows.length ? <EmptyState title="Nenhum contrato disponível" detail="Quando o escritório compartilhar uma conclusão, ela aparecerá nesta carteira." /> : <div className="table-wrap">
        <table><thead><tr><th>Fornecedor / contrato</th><th>Renovação automática</th><th>Aviso para não renovar</th><th>Data-limite do aviso</th><th>Situação</th><th>Fontes</th></tr></thead>
          <tbody>{rows.map((row) => <PortfolioRow key={row.id} row={row} />)}</tbody>
        </table>
      </div>}
    </section>
  </>;
}

function Kpi({ label, value, note }: { label: string; value: number; note: string }) {
  return <div className="card kpi-card"><span className="kpi-label">{label}</span><strong className="kpi-value">{value}</strong><span className="kpi-note">{note}</span></div>;
}

function renewalValue(value: any) {
  return value?.renovacao_automatica ?? value?.auto_renewal ?? null;
}

function noticeText(value: any) {
  if (!value) return "—";
  const days = value.dias ?? value.notice_days;
  const unit = value.unidade ?? value.unit;
  if (days == null) return value.marco?.startsWith("não aplicável") ? "Não aplicável" : "Em revisão";
  return `${days} dias ${unit === "uteis" ? "úteis" : unit === "corridos" ? "corridos" : ""}`.trim();
}

function StatusBadge({ status, pending }: { status: string; pending: boolean }) {
  if (pending || status === "revisao_necessaria") return <span className="badge badge-amber"><Clock3 size={12} /> Revisão necessária</span>;
  if (status === "aguardando_revisao") return <span className="badge badge-blue"><Clock3 size={12} /> Revisão pendente</span>;
  if (status === "revisado") return <span className="badge badge-green"><CheckCircle2 size={12} /> Revisado · pronto</span>;
  if (status === "publicado") return <span className="badge badge-green"><CheckCircle2 size={12} /> Publicado</span>;
  return <span className="badge badge-gray">Sem publicação</span>;
}

function PortfolioRow({ row }: { row: ContractRow }) {
  const renewal = renewalValue(row.rules.renovacao?.value);
  const notice = row.rules.aviso_nao_renovacao?.value;
  const rowPending = row.rules.atualizacao_em_revisao;
  const status = row.rules.aviso_nao_renovacao?.status || row.rules.renovacao?.status || "sem_publicacao";
  const sourceCount = row.rules.aviso_nao_renovacao?.evidence_count || row.rules.renovacao?.evidence_count || 0;
  return <tr className={cx(rowPending && "changed-row")}>
    <td><Link className="contract-link" to={`/contratos/${row.id}`}>{row.supplier}<br /><span className="muted">{row.code} · {row.title}</span></Link>{row.rules.alterado && <span className="changed-mark">alterado</span>}</td>
    <td><span className={renewal === null ? "muted" : "strong"}>{renewal === null ? "Em revisão" : renewal ? "Sim" : "Não"}</span></td>
    <td>{noticeText(notice)}</td>
    <td><span className="strong">{row.deadline ? dateLabel(row.deadline) : "—"}</span></td>
    <td><StatusBadge status={status} pending={rowPending} /></td>
    <td><span className="muted">{sourceCount ? `${sourceCount} ${sourceCount === 1 ? "fonte" : "fontes"}` : "—"}</span></td>
  </tr>;
}

function ContractPage({ user }: { user: User }) {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  const detail = useQuery<any>({
    queryKey: ["contract", id], queryFn: () => api(`/contracts/${id}`), refetchInterval: 2_000,
  });
  const [tab, setTab] = useState("Resumo");
  if (detail.isLoading) return <LoadingState label="Carregando contrato..." />;
  if (detail.error) return <ErrorState error={detail.error as Error} />;
  const contract = detail.data;
  const isClient = user.role === "cliente";
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["contract", id] });
    queryClient.invalidateQueries({ queryKey: ["contracts"] });
  };
  const tabs = isClient ? ["Resumo", "Documentos", "Histórico"] : ["Resumo", "Achados", "Documentos", "Histórico"];
  return <>
    <div className="detail-hero">
      <div><Link to={isClient ? "/portal" : `/clientes/${contract.company_id}`} className="muted" style={{ fontSize: 12 }}><ArrowLeft size={13} style={{ verticalAlign: "middle" }} /> Voltar à carteira</Link><div className="detail-code" style={{ marginTop: 14 }}>{contract.code} · {contract.supplier}</div><h1>{contract.title}</h1><p className="subtitle">Vigência: {dateLabel(contract.start_date)} a {dateLabel(contract.end_date)}</p></div>
      <Link className="btn btn-outline" to={`/chat?contract_id=${contract.id}`}><Sparkles size={16} /> Perguntar à IA</Link>
    </div>
    {contract.rules?.atualizacao_em_revisao && <div className="alert" style={{ marginTop: 20 }}><Clock3 size={15} style={{ verticalAlign: "middle", marginRight: 7 }} />Atualização em revisão pelo escritório — a regra publicada pode não estar atual.</div>}
    <div className="tabs" role="tablist">{tabs.map((item) => <button key={item} className={cx("tab", tab === item && "active")} onClick={() => setTab(item)} role="tab" aria-selected={tab === item}>{item}</button>)}</div>
    {tab === "Resumo" && <ContractSummary contract={contract} isClient={isClient} />}
    {tab === "Achados" && !isClient && <FindingsPanel contract={contract} onChanged={refresh} />}
    {tab === "Documentos" && <DocumentsPanel contract={contract} isClient={isClient} onChanged={refresh} />}
    {tab === "Histórico" && <HistoryPanel contractId={id} />}
  </>;
}

function ContractSummary({ contract, isClient }: { contract: any; isClient: boolean }) {
  const categories = isClient ? ["renovacao", "aviso_nao_renovacao", "vigencia"] : ["renovacao", "aviso_nao_renovacao", "vigencia", "rescisao", "limitacao_responsabilidade"];
  return <div className="grid summary-grid">
    {categories.map((category) => {
      const publication = contract.publications?.find((item: any) => item.category === category && item.status === "publicado");
      const finding = contract.findings?.find((item: any) => item.category === category);
      const current = isClient ? publication : finding || publication;
      const value = current?.value || current?.value_json;
      const evidence = current?.evidence || [];
      const display = formatRule(category, value);
      return <section className="card rule-detail" key={category}>
        <h3>{categoryNames[category]}</h3>
        <p>{display || (current?.gap_reason ? "Revisão necessária" : "Aguardando análise")}</p>
        {current?.gap_reason && <div className="alert" style={{ marginTop: 12 }}>{current.gap_reason}</div>}
        {current?.calculation?.resultado && <p className="muted" style={{ marginTop: 9 }}>Data-limite: <strong>{dateLabel(current.calculation.resultado)}</strong></p>}
        {evidence.slice(0, 2).map((item: Evidence) => <EvidenceCard key={item.id} evidence={item} />)}
      </section>;
    })}
  </div>;
}

function formatRule(category: string, value: any) {
  if (!value) return "";
  if (category === "renovacao") {
    const enabled = renewalValue(value);
    const period = value.periodo_renovacao_meses ?? value.renewal_period_months;
    return enabled === true ? `Sim${period ? `, por períodos de ${period} meses` : ""}` : enabled === false ? "Não há renovação automática" : "Não identificado";
  }
  if (category === "aviso_nao_renovacao") {
    const text = noticeText(value);
    const marker = value.marco || value.reference;
    return marker && text !== "—" ? `${text}${marker ? ` · ${marker}` : ""}` : text;
  }
  if (category === "vigencia") {
    const start = value.data_inicio ?? value.start_date;
    const end = value.data_termino ?? value.end_date;
    return `${dateLabel(start)} a ${dateLabel(end)}`;
  }
  return value.resumo ?? value.summary ?? value.limite ?? value.cap ?? "";
}

function EvidenceCard({ evidence }: { evidence: Evidence }) {
  const [selected, setSelected] = useState(false);
  const source = useQuery<any>({
    queryKey: ["source", evidence.document_id, evidence.page],
    queryFn: () => api(`/documents/${evidence.document_id}/source?page=${evidence.page}`),
    enabled: selected,
  });
  return <div style={{ marginTop: 12 }}>
    <button className="evidence-quote" style={{ width: "100%", textAlign: "left", cursor: "pointer" }} onClick={() => setSelected(!selected)}>
      “{evidence.quote}”
      <div className="evidence-meta">{evidence.document_title} · p. {evidence.page} · {evidence.clause_ref}</div>
    </button>
    {selected && <div className="source-text" style={{ padding: 12 }}>{source.isLoading ? "Carregando fonte..." : source.data?.text ? <HighlightedText text={source.data.text} ranges={source.data.highlight_ranges || []} /> : "Fonte indisponível"}</div>}
  </div>;
}

function FindingsPanel({ contract, onChanged }: { contract: any; onChanged: () => void }) {
  const findings = contract.findings || [];
  const publishAll = useMutation({
    mutationFn: () => api(`/contracts/${contract.id}/publish-reviewed`, {
      method: "POST", body: JSON.stringify({ share_sources: true }),
    }),
    onSuccess: onChanged,
  });
  return <section className="card panel">
    <div className="section-heading" style={{ padding: 0, marginBottom: 18 }}>
      <div><h2>Revisão dos achados</h2><p className="subtitle">Confirme as conclusões e compartilhe as fontes antes da publicação.</p></div>
      <button className="btn btn-gold" onClick={() => publishAll.mutate()} disabled={publishAll.isPending}><ShieldCheck size={16} /> Compartilhar fontes e publicar revisados</button>
    </div>
    {publishAll.error && <div className="alert error">{(publishAll.error as Error).message}</div>}
    {!findings.length && <EmptyState title="Nenhum achado disponível" detail="Os documentos estão aguardando processamento ou não há novas regras." />}
    {findings.map((finding: any) => <FindingCard key={finding.id} finding={finding} onChanged={onChanged} />)}
  </section>;
}

function FindingCard({ finding, onChanged }: { finding: any; onChanged: () => void }) {
  const [reviewError, setReviewError] = useState("");
  const review = useMutation({
    mutationFn: (payload: any) => api(`/findings/${finding.id}/review`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: onChanged,
    onError: (error: Error) => setReviewError(error.message),
  });
  const publish = useMutation({
    mutationFn: () => api(`/findings/${finding.id}/publish`, {
      method: "POST", body: JSON.stringify({ share_sources: true }),
    }),
    onSuccess: onChanged,
    onError: (error: Error) => setReviewError(error.message),
  });
  const askReview = (decision: string) => {
    const justification = window.prompt("Justificativa da revisão:");
    if (!justification?.trim()) return;
    let new_value = undefined;
    if (decision === "corrigir") {
      const raw = window.prompt("Novo valor em JSON:", JSON.stringify(finding.value || {}));
      if (!raw) return;
      try { new_value = JSON.parse(raw); } catch { setReviewError("O valor informado não é um JSON válido."); return; }
    }
    setReviewError("");
    review.mutate({ decision, justification, new_value });
  };
  return <article className="card finding">
    <div className="finding-head"><div><h3>{categoryNames[finding.category] || finding.category}</h3><div className="finding-value">{formatRule(finding.category, finding.value) || "Valor não identificado"}</div></div><StatusBadge status={finding.status} pending={false} /></div>
    {finding.gap_reason && <div className="alert">{finding.gap_reason}</div>}
    {(finding.evidence || []).map((item: Evidence) => <EvidenceCard key={item.id} evidence={item} />)}
    {!!finding.ignored?.length && <div className="evidence-meta" style={{ marginTop: 12 }}>Documentos ignorados: {finding.ignored.map((item: any) => item.reason).join(" · ")}</div>}
    {reviewError && <div className="alert error" style={{ marginTop: 12 }}>{reviewError}</div>}
    {finding.status !== "revisado" && <div className="finding-actions">
      {finding.status !== "revisao_necessaria" && <button className="btn btn-primary" onClick={() => askReview("confirmar")} disabled={review.isPending}><Check size={15} /> Confirmar</button>}
      <button className="btn btn-outline" onClick={() => askReview("corrigir")} disabled={review.isPending}>Corrigir valor</button>
      <button className="btn btn-quiet" onClick={() => askReview("manter_pendente")} disabled={review.isPending}>Manter pendente</button>
    </div>}
    {finding.status === "revisado" && <div className="finding-actions"><button className="btn btn-gold" onClick={() => publish.mutate()} disabled={publish.isPending}><ShieldCheck size={15} /> Compartilhar fontes e publicar</button></div>}
  </article>;
}

function DocumentsPanel({ contract, isClient, onChanged }: { contract: any; isClient: boolean; onChanged: () => void }) {
  const [message, setMessage] = useState("");
  const upload = useMutation({
    mutationFn: async (formData: FormData) => {
      const response = await fetch(`/api/contracts/${contract.id}/documents`, { method: "POST", body: formData, credentials: "same-origin" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Falha no envio.");
      return body;
    },
    onSuccess: (result) => { setMessage(result.processing_error || "Documento enviado; processamento iniciado."); onChanged(); },
    onError: (error: Error) => setMessage(error.message),
  });
  const retry = useMutation({
    mutationFn: (documentId: number) => api(`/documents/${documentId}/retry`, { method: "POST" }),
    onSuccess: onChanged,
  });
  function sendUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    upload.mutate(data);
    form.reset();
  }
  return <section className="card panel">
    <h2>Documentos do contrato</h2>
    {!isClient && <form className="upload-form" onSubmit={sendUpload}>
      <div className="field"><label htmlFor="file">Arquivo PDF</label><input className="input" id="file" name="file" type="file" accept="application/pdf,.pdf" required /></div>
      <div className="field"><label htmlFor="kind">Tipo</label><select className="input" name="kind" id="kind"><option value="aditivo">Aditivo</option><option value="contrato">Contrato</option><option value="minuta">Minuta</option></select></div>
      <div className="field"><label htmlFor="formal_status">Formalização</label><select className="input" name="formal_status" id="formal_status"><option value="formalizado">Formalizado</option><option value="minuta">Minuta / proposta</option></select></div>
      <div className="field"><label htmlFor="effective_date">Vigência a partir de</label><input className="input" name="effective_date" id="effective_date" type="date" /></div>
      <button className="btn btn-primary" type="submit" disabled={upload.isPending}><UploadCloud size={16} /> Enviar</button>
    </form>}
    {message && <div className={cx("alert", message.startsWith("Falha") && "error")}>{message}</div>}
    {!contract.documents?.length && <EmptyState title="Nenhum documento compartilhado" detail="Documentos liberados para consulta aparecerão aqui." />}
    {contract.documents?.map((document: any) => <div key={document.id} className="document-row">
      <div><div className="doc-title"><FileText size={14} style={{ verticalAlign: "middle", marginRight: 7 }} />{document.title}</div>
        <div className="doc-subtitle">{document.kind} · {document.pages || "—"} páginas · {document.visibility === "interno" ? "Interno" : "Compartilhado"}</div>
        {document.processing_error && <div className="evidence-meta">{document.processing_error}</div>}
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <span className={cx("badge", document.processing_status === "concluido" ? "badge-green" : document.processing_status === "erro" ? "badge-red" : "badge-blue")}>
          {document.processing_status === "concluido" ? "Processado" : document.processing_status === "erro" ? "Erro" : document.processing_status === "pendente" ? "Na fila" : "Processando"}
        </span>
        {document.processing_status === "erro" && !isClient && <button className="btn btn-outline" onClick={() => retry.mutate(document.id)}>Tentar novamente</button>}
        <a className="icon-btn" href={`/api/documents/${document.id}/file`} target="_blank" rel="noreferrer" title="Abrir PDF"><Download size={15} /></a>
      </div>
    </div>)}
  </section>;
}

function HistoryPanel({ contractId }: { contractId: string }) {
  const history = useQuery<any[]>({ queryKey: ["history", contractId], queryFn: () => api(`/contracts/${contractId}/history`) });
  if (history.isLoading) return <LoadingState />;
  if (history.error) return <ErrorState error={history.error as Error} />;
  return <section className="card panel"><h2>Histórico e publicações</h2>
    {!history.data?.length && <EmptyState title="Nenhuma atividade registrada" detail="Publicações e ações de revisão aparecerão aqui." />}
    {history.data?.map((item) => <div className="timeline-item" key={item.id}>
      <div><div className="strong">{item.action === "publicado" ? "Publicação disponível para consulta" : item.action}</div><div className="doc-subtitle">{item.data?.category ? categoryNames[item.data.category] : item.entity}</div></div>
      <span className="muted" style={{ fontSize: 11 }}>{item.created_at ? new Date(item.created_at).toLocaleString("pt-BR") : "—"}</span>
    </div>)}
  </section>;
}

function QuestionsPage({ user }: { user: User }) {
  const questions = useQuery<any[]>({ queryKey: ["questions"], queryFn: () => api("/questions") });
  const [answer, setAnswer] = useState<Record<number, string>>({});
  const queryClient = useQueryClient();
  const response = useMutation({
    mutationFn: ({ id, text }: { id: number; text: string }) => api(`/questions/${id}/answer`, { method: "POST", body: JSON.stringify({ answer: text }) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["questions"] }),
  });
  if (questions.isLoading) return <LoadingState />;
  if (questions.error) return <ErrorState error={questions.error as Error} />;
  const rows = questions.data || [];
  return <>
    <div className="page-intro"><div><span className="eyebrow">{user.role === "cliente" ? "Portal da empresa" : "Atendimento"}</span><h1>{user.role === "cliente" ? "Minhas dúvidas" : "Caixa de dúvidas"}</h1><p className="subtitle">Conversa organizada entre a empresa e o escritório.</p></div><Link to="/chat" className="btn btn-primary"><MessageSquareText size={16} /> Nova dúvida</Link></div>
    {!rows.length ? <section className="card"><EmptyState title="Nenhuma dúvida por aqui" detail="Quando houver uma solicitação, ela aparecerá nesta lista." /></section> :
      <div className="grid">{rows.map((question) => <article className="card panel" key={question.id}>
        <div className="finding-head"><h2 style={{ margin: 0, fontSize: 15 }}>{question.text}</h2><span className={cx("badge", question.status === "respondida" ? "badge-green" : "badge-amber")}>{question.status === "respondida" ? "Respondida" : "Aberta"}</span></div>
        {question.answer && <div className="evidence-quote" style={{ marginTop: 15 }}>{question.answer}</div>}
        {user.role === "advogado" && question.status === "aberta" && <div className="chat-input" style={{ padding: "15px 0 0", border: 0 }}>
          <input className="input" placeholder="Escreva uma resposta..." value={answer[question.id] || ""} onChange={(e) => setAnswer({ ...answer, [question.id]: e.target.value })} />
          <button className="btn btn-primary" onClick={() => response.mutate({ id: question.id, text: answer[question.id] || "" })}>Responder</button>
        </div>}
      </article>)}</div>}
  </>;
}

function ChatPage({ user }: { user: User }) {
  const [searchParams] = useSearchParams();
  const contractId = searchParams.get("contract_id");
  const contracts = useQuery<ContractRow[]>({
    queryKey: ["chat-contracts", user.company_id, user.role],
    queryFn: async () => {
      const companies = await api<any[]>("/companies");
      const sets = await Promise.all(companies.map((company) => api<ContractRow[]>(`/companies/${company.id}/contracts`)));
      return sets.flat();
    },
    enabled: !contractId,
  });
  const selected = contracts.data?.find((item) => String(item.id) === contractId);
  return <div>
    <div className="page-intro"><div><span className="eyebrow">Assistente jurídico</span><h1>Converse com o contexto</h1><p className="subtitle">Respostas baseadas em conclusões e fontes autorizadas para o seu perfil.</p></div><span className="badge badge-blue"><Sparkles size={12} /> IA com fontes</span></div>
    {!contractId && user.role === "advogado" && contracts.data && <div className="field" style={{ maxWidth: 360, marginBottom: 16 }}><label htmlFor="chat-contract">Contexto de contrato (opcional)</label><select className="input" id="chat-contract" value="" onChange={(e) => { if (e.target.value) window.history.replaceState({}, "", `/chat?contract_id=${e.target.value}`); window.dispatchEvent(new PopStateEvent("popstate")); }}><option value="">Toda a carteira atribuída</option>{contracts.data.map((item) => <option key={item.id} value={item.id}>{item.code} · {item.supplier}</option>)}</select></div>}
    {selected && <div className="alert">Contrato selecionado: <strong>{selected.code} — {selected.supplier}</strong></div>}
    <ChatWorkspace user={user} contractId={contractId ? Number(contractId) : null} />
  </div>;
}

function ChatWorkspace({ user, contractId }: { user: User; contractId: number | null }) {
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState("");
  const [lastQuestion, setLastQuestion] = useState("");
  const [messages, setMessages] = useState<{ role: "user" | "assistant"; text: string; result?: ChatResult }[]>([
    { role: "assistant", text: "Olá! Posso ajudar a consultar regras contratuais e explicar o que está publicado. As respostas incluem fontes para conferência." },
  ]);
  const [selectedEvidence, setSelectedEvidence] = useState<Evidence | null>(null);
  const [forwarded, setForwarded] = useState(false);
  const source = useQuery<any>({
    queryKey: ["chat-source", selectedEvidence?.document_id, selectedEvidence?.page],
    queryFn: () => api(`/documents/${selectedEvidence?.document_id}/source?page=${selectedEvidence?.page}`),
    enabled: Boolean(selectedEvidence),
  });
  const ask = useMutation({
    mutationFn: (text: string) => api<ChatResult>("/agent/ask", { method: "POST", body: JSON.stringify({ question: text, contract_id: contractId }) }),
    onSuccess: (result, text) => {
      setMessages((previous) => [...previous, { role: "assistant", text: result.answer, result }]);
      setLastQuestion(text);
    },
    onError: (error: Error) => setMessages((previous) => [...previous, { role: "assistant", text: error.message }]),
  });
  const forward = useMutation({
    mutationFn: () => api("/questions", { method: "POST", body: JSON.stringify({
      contract_id: contractId, text: lastQuestion, from_chat: true,
      chat_context: { answer: messages[messages.length - 1]?.text, trace: messages[messages.length - 1]?.result?.trace },
    }) }),
    onSuccess: () => { setForwarded(true); queryClient.invalidateQueries({ queryKey: ["questions"] }); },
  });
  function send(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text) return;
    setQuestion("");
    setForwarded(false);
    setMessages((previous) => [...previous, { role: "user", text }]);
    ask.mutate(text);
  }
  return <div className="chat-layout">
    <section className="card chat-window">
      <div className="chat-heading"><h2>{user.role === "cliente" ? "Conversa com o Klauz" : "Assistente da carteira"}</h2><span className="doc-subtitle">Fontes e contexto autorizados</span></div>
      <div className="chat-messages">
        {messages.map((message, index) => <div key={`${index}-${message.role}`} className={cx("message", message.role)}>
          {message.text}
          {message.result?.citations?.map((citation) => <button className="citation-chip" key={citation.id} onClick={() => setSelectedEvidence(citation)}>{citation.document_title} · p. {citation.page} · {citation.clause_ref}</button>)}
        </div>)}
        {ask.isPending && <div className="message assistant"><LoaderCircle size={14} className="animate-spin" /> Consultando o contexto autorizado...</div>}
      </div>
      <form className="chat-input" onSubmit={send}><input className="input" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ex.: Qual o prazo de aviso do contrato CT-AUR-001?" aria-label="Sua pergunta" /><button className="btn btn-primary" type="submit" disabled={!question.trim() || ask.isPending}><Send size={15} /> Enviar</button></form>
    </section>
    <aside>
      <section className="card source-panel">
        <div className="section-heading" style={{ padding: 0, marginBottom: 12 }}><h2 style={{ fontSize: 14 }}>Visualizador de fonte</h2>{selectedEvidence && <button className="btn btn-quiet" onClick={() => setSelectedEvidence(null)} aria-label="Fechar fonte">×</button>}</div>
        {!selectedEvidence ? <div className="empty-state" style={{ padding: "23px 10px" }}><FileCheck2 size={21} /><p>Selecione uma citação para abrir o documento de origem.</p></div> : <>
          <div className="doc-title">{selectedEvidence.document_title}</div><div className="doc-subtitle">Página {selectedEvidence.page} · {selectedEvidence.clause_ref}</div>
          {source.isLoading ? <LoadingState label="Carregando fonte..." /> : <><div className="highlight-quote">“{selectedEvidence.quote}”</div><div className="source-text"><HighlightedText text={source.data?.text || "Texto da página indisponível."} ranges={source.data?.highlight_ranges || []} /></div><a className="btn btn-outline" style={{ marginTop: 13 }} href={`/api/documents/${selectedEvidence.document_id}/file`} target="_blank" rel="noreferrer"><Download size={14} /> Abrir PDF</a></>}
        </>}
      </section>
      {messages.some((message) => message.result) && <details className="card trace">
        <summary><Sparkles size={13} style={{ verticalAlign: "middle", marginRight: 6 }} />O que a IA recebeu</summary>
        {messages.filter((message) => message.result).map((message, index) => <pre key={index}>{JSON.stringify(message.result?.trace, null, 2)}</pre>)}
      </details>}
      <div className="chat-footer">
        <span className="muted" style={{ fontSize: 11 }}>Fontes podem ser conferidas no original.</span>
        <button className="btn btn-outline" onClick={() => forward.mutate()} disabled={!lastQuestion || !contractId || forwarded || forward.isPending}>
          <MessageSquareText size={14} /> {forwarded ? "Dúvida encaminhada" : "Encaminhar dúvida ao escritório"}
        </button>
      </div>
      {forward.error && <div className="alert error" style={{ marginTop: 10 }}>{(forward.error as Error).message}</div>}
    </aside>
  </div>;
}

export default App;
