import { FormEvent, ReactNode, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle, ArrowLeft, ArrowRight, Building2, CalendarClock, Check, CheckCircle2,
  ChevronRight, CircleHelp, Clock3, Download, ExternalLink, FileCheck2, FileText, LoaderCircle, ScanLine,
  BookOpen, House, LogOut, MessageSquareText, Moon, Play, RotateCcw, Scale, Send, Settings, ShieldCheck, Sparkles, Sun, UploadCloud, X,
} from "lucide-react";
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, categoryNames, moneyDate } from "./api";
import AdminDirectory from "./AdminDirectory";
import Alerts from "./Alerts";
import { ManualBadge, ManualDates, useManualDates } from "./ManualDates";
import "./admin-dates-alerts.css";
import { ContractActions, ContractForm, RemoveDocument } from "./ContractForm";
import DecisionPipeline from "./DecisionPipeline";
import ComparisonPanel from "./ComparisonPanel";
import ContractTimeline, { StageBadge, stageLabels } from "./ContractTimeline";
import { ClientDeadlines, ContractPdf, DeadlinesPage } from "./DeadlinePage";
import { annotateAnswer, localTime, VerificationBadge } from "./ExtensionUi";
import { AgentTrace, ChatResult, Citation, contractStages, Evidence, extensions, extensionsMock, ExternalCitation, isMocked, OfficeQuestion, User } from "./extensionsApi";
import AuditPage from "./AuditPage";
import QualityPage from "./QualityPage";
import OverviewPage from "./OverviewPage";
import QuestionsPage, { useQuestions } from "./QuestionsPage";
import { findingWarning, LegalRuleFields, legalRuleValue, SecurityBadge, SecurityPreview } from "./LegalRules";
import { ContractRow, hasCurrentPublication, reviewStatuses, Rule, useWorkspacePortfolio } from "./PortfolioData";
import SuggestedQuestions, { suggestions } from "./SuggestedQuestions";
import AssistantVoice from "./AssistantVoice";
import BatchUpload from "./BatchUpload";
import GlobalSearch from "./GlobalSearch";
import { CalendarExport, McpPanel } from "./WorkspaceTools";
import DataExport, { ExportDataLink } from "./DataExport";
import WorkspaceLibrary from "./WorkspaceLibrary";
import GuidedDemo from "./GuidedDemo";
import { TourButton, useVisualTour } from "./VisualTour";
import MobileNavigation from "./MobileNavigation";
import MobileEvidence, { useMobileKeyboard } from "./MobileEvidence";
import AccessibilityPanel, { RouteHeadingFocus } from "./AccessibilityPanel";

type Publisher = string | { name?: string } | null;
type Publication = { id: number; category: string; value: any; status: string; published_at?: string | null; published_by_name?: string | null; publisher?: Publisher; published_by?: Publisher | number };

const landing = (user: User) => user.role === "cliente" ? "/portal" : "/inicio";
const cx = (...parts: (string | false | undefined)[]) => parts.filter(Boolean).join(" ");
const dateLabel = (value?: string | null) => moneyDate(value);

function LoadingState({ label = "Carregando informações..." }: { label?: string }) {
  return <div className="state-card loading" role="status"><LoaderCircle className="animate-spin" size={21} /> <span>{label}</span></div>;
}

function ErrorState({ error }: { error: Error }) {
  return <div className="state-card error" role="alert"><AlertCircle size={20} /><p>{error.message}</p></div>;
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
  useMobileKeyboard();
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [signedOut, setSignedOut] = useState(false);
  const acceptLogin = (user: User) => {
    queryClient.setQueryData(["me"], user);
    setSignedOut(false);
  };
  const tour = useVisualTour(acceptLogin);
  const session = useQuery<User>({
    queryKey: ["me"], queryFn: () => api("/me"), enabled: !signedOut, retry: false, refetchOnWindowFocus: false,
  });
  if (session.isLoading) return <LoadingState />;
  if (signedOut || !session.data) {
    if (location.pathname === "/demo-guiada") return <><DemoEntry onStart={tour.onStart} standalone />{tour.overlay}</>;
    return location.pathname === "/login"
      ? <><LoginPage onLogin={acceptLogin} onTour={tour.onStart} />{tour.overlay}</>
      : <Navigate to="/login" replace />;
  }
  if (location.pathname === "/login" || location.pathname === "/") {
    return <Navigate to={landing(session.data)} replace />;
  }
  return <>
    <div className="app-shell" key={session.data.id} data-session-user={session.data.id}>
      <Header user={session.data} onTour={tour.onStart} onLogout={async () => {
        await tour.stop();
        await api("/auth/logout", { method: "POST" });
        setSignedOut(true);
        queryClient.clear();
        navigate("/login", { replace: true });
      }} />
      <main className="main-content" id="conteudo" tabIndex={-1}>
        <Routes>
          <Route path="/inicio" element={session.data.role !== "cliente" ? <OverviewPage user={session.data} /> : <Navigate to="/portal" replace />} />
          <Route path="/clientes" element={session.data.role === "advogado" ? <CompaniesPage user={session.data} /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/clientes/:id" element={session.data.role !== "cliente" ? <CompanyPage user={session.data} /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/contratos" element={session.data.role !== "cliente" ? <WorkspaceContracts user={session.data} /> : <Navigate to="/portal" replace />} />
          <Route path="/revisoes" element={session.data.role === "advogado" ? <WorkspaceLibrary user={session.data} mode="review" /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/fontes" element={session.data.role !== "cliente" ? <WorkspaceLibrary user={session.data} mode="sources" /> : <Navigate to="/portal" replace />} />
          <Route path="/envio-em-lote" element={session.data.role !== "cliente" ? <BatchUpload user={session.data} tourPreviews={tour.previews} /> : <Navigate to="/portal" replace />} />
          <Route path="/exportar-dados" element={<DataExport key={location.search} user={session.data} />} />
          <Route path="/demo-guiada" element={<DemoEntry onStart={tour.onStart} />} />
          <Route path="/como-decide" element={session.data.role === "advogado" ? <DecisionPipeline /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/portal" element={session.data.role === "cliente" ? <PortalPage user={session.data} /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/admin" element={session.data.role === "admin" ? <AdminPage /> : <Navigate to={landing(session.data)} replace />} />
          <Route path="/contratos/:id" element={<ContractPage user={session.data} />} />
          <Route path="/prazos" element={<DeadlinesPage user={session.data} />} />
          <Route path="/qualidade" element={session.data.role === "cliente" ? <Navigate to="/portal" replace /> : <QualityPage user={session.data} />} />
          <Route path="/auditoria" element={session.data.role === "cliente" ? <Navigate to="/portal" replace /> : <AuditPage user={session.data} renderAnswer={renderTraceAnswer} />} />
          <Route path="/duvidas" element={<QuestionsPage user={session.data} />} />
          <Route path="/chat" element={<ChatPage user={session.data} />} />
          <Route path="*" element={<Navigate to={landing(session.data)} replace />} />
        </Routes>
        <RouteHeadingFocus />
      </main>
      <FloatingAssistant key={session.data.id} user={session.data} />
    </div>{tour.overlay}
  </>;
}

function DemoEntry({ onStart, standalone }: { onStart: () => void; standalone?: boolean }) {
  const [technical, setTechnical] = useState(false);
  return <div className="tour-entry grid">
    <section className="card panel"><h1>Demonstração guiada</h1>
      <p>Veja o Klauz em ação, da carteira do cliente à revisão e publicação pelo escritório.</p>
      <div className="tour-controls"><TourButton onStart={onStart} /><button className="btn btn-outline" onClick={() => setTechnical(!technical)} aria-expanded={technical}>Modo técnico</button>
        {standalone && <Link to="/login" className="btn btn-quiet">Voltar ao login</Link>}</div>
    </section>
    {technical && <GuidedDemo standalone={standalone} />}
  </div>;
}

function Header({ user, onLogout, onTour }: { user: User; onLogout: () => Promise<void>; onTour: () => void }) {
  const logout = useMutation({ mutationFn: async () => onLogout() });
  const questions = useQuestions(user, user.role === "advogado");
  const open = questions.data?.filter((question) => question.status === "aberta").length || 0;
  const [dark, setDark] = useState(document.documentElement.dataset.theme === "dark");
  const client = user.role === "cliente";
  const admin = user.role === "admin";
  const links = [
    { to: landing(user), label: client ? "Meu portal" : "Início", icon: House, tab: client ? "Portal" : "Início" },
    ...(!client ? [{ to: "/contratos", label: "Contratos", icon: FileText, tab: "Contratos" }] : []),
    ...(!client && !admin ? [{ to: "/revisoes", label: "Revisões e publicação", icon: ShieldCheck }] : []),
    ...(!client ? [{ to: "/fontes", label: "Fontes e evidências", icon: BookOpen }] : []),
    ...(!client ? [{ to: "/envio-em-lote", label: "Envio em lote", icon: UploadCloud }] : []),
    { to: "/prazos", label: "Prazos e avisos", icon: CalendarClock, tab: "Prazos" },
    { to: "/duvidas", label: client ? "Minhas dúvidas" : "Dúvidas", icon: MessageSquareText, count: open, tab: client ? "Dúvidas" : undefined },
    ...(!client ? [{ to: "/auditoria", label: "Auditoria", icon: Clock3 }, { to: "/qualidade", label: "Qualidade", icon: FileCheck2 }] : []),
    ...(!client && !admin ? [{ to: "/como-decide", label: "Como o Klauz decide", icon: Scale }] : []),
    ...(!client ? [{ to: "/demo-guiada", label: "Demo guiada", icon: Play }] : []),
    ...(admin ? [{ to: "/admin", label: "Administração", icon: Settings }] : []),
    { to: "/exportar-dados", label: "Exportar dados", icon: Download },
    { to: "/chat", label: "Perguntar ao Klauz", icon: Sparkles, tab: "Chat" },
  ];
  function toggleTheme() {
    const next = !dark;
    document.documentElement.dataset.theme = next ? "dark" : "light";
    try { localStorage.setItem("klauz-theme", next ? "dark" : "light"); } catch { /* optional storage */ }
    setDark(next);
  }
  return <>
    <a className="skip-link" href="#conteudo">Ir para o conteúdo</a>
    <header className="workspace-top">
      <Link to={landing(user)} className="mobile-brand" aria-label="Klauz, início"><img src="/klaus-symbol.svg" alt="" /> <span>Klauz</span></Link>
      <span className="workspace-top-label"><Building2 size={16} /> {client ? "Portal da empresa" : "Gestão contratual"}</span>
      <div className="workspace-tools">
        <GlobalSearch userId={user.id} />
        <TourButton compact onStart={onTour} />
        <span className="workspace-date">{new Date().toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" })}</span>
        <Alerts key={user.id} user={user} />
        <AccessibilityPanel />
        <button className="icon-btn" type="button" onClick={toggleTheme} aria-label="Modo escuro" aria-pressed={dark} title={dark ? "Ativar tema claro" : "Ativar tema escuro"}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
      </div>
    </header>
    <aside className="workspace-sidebar">
      <Link to={landing(user)} className="brand" aria-label="Klauz, início">
        <img className="brand-symbol" src="/klaus-symbol.svg" alt="" /> Klauz
      </Link>
      <div className="sidebar-context"><small>ESPAÇO DE TRABALHO</small><strong>{client ? "Minha empresa" : admin ? "Administração" : "Escritório de advocacia"}</strong></div>
      <nav className="main-nav" aria-label="Navegação principal">
        {links.map(({ to, label, icon: Icon, count }) => <NavLink key={to} to={to}
          className={({ isActive }) => cx("nav-link", isActive && "active", to === "/chat" && "nav-assistant")}>
          <Icon size={17} aria-hidden="true" /><span>{label}</span>{Boolean(count) && <span className="nav-count" aria-label={`${count} abertas`}>{count}</span>}
        </NavLink>)}
      </nav>
      <div className="top-actions">
        {extensionsMock && <span className="badge badge-amber nav-demo">Dados simulados</span>}
        <span className="user-pill">{user.name}</span>
        <button className="icon-btn" onClick={() => logout.mutate()} disabled={logout.isPending} title="Sair" aria-label="Sair"><LogOut size={16} /></button>
        {logout.isError && <p className="alert error logout-error" role="alert">Não foi possível sair. Tente novamente.</p>}
      </div>
    </aside>
    <MobileNavigation links={links} userName={user.name} logout={() => logout.mutate()} pending={logout.isPending} failed={logout.isError} />
  </>;
}

function LoginPage({ onLogin, onTour }: { onLogin: (user: User) => void; onTour: () => void }) {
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
    { label: "Advogada Helena", detail: "Carteira e revisão", email: "helena@klauz.demo", icon: Scale },
    { label: "Compras Aurora", detail: "Portal do cliente", email: "compras@aurora.demo", icon: Building2 },
    { label: "Jurídico Horizonte", detail: "Portal do cliente", email: "juridico@horizonte.demo", icon: FileCheck2 },
    { label: "Admin", detail: "Reiniciar demonstração", email: "admin@klauz.demo", icon: ShieldCheck },
  ];
  function enterDemo(demoEmail: string) {
    const demoPassword = "klauz2026";
    setEmail(demoEmail);
    setPassword(demoPassword);
    setError("");
    login.mutate({ email: demoEmail, password: demoPassword });
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    login.mutate({ email, password });
  }
  return (
    <main className="login-page" id="conteudo" tabIndex={-1}>
      <a className="skip-link" href="#login-form">Ir para o conteúdo</a>
      <section className="login-brand-side">
        <Link to="/login" className="brand"><img className="brand-symbol" src="/klaus-symbol.svg" alt="" /> Klauz</Link>
        <div className="login-message">
          <span className="eyebrow">Escritório e empresas · contexto jurídico</span>
          <h1>Respostas com fonte.</h1>
          <p>O Klauz transforma contratos em regras revisadas pelo escritório, prontas para consulta pela empresa.</p>
          <ol className="login-flow" aria-label="Do documento à resposta">
            <li><FileText size={17} /> Contrato</li>
            <li><ShieldCheck size={17} /> Regra revisada</li>
            <li><MessageSquareText size={17} /> Resposta verificável</li>
          </ol>
        </div>
        <div className="login-side-note">Ambiente de demonstração • Dados sintéticos</div>
      </section>
      <section className="login-form-side">
        <form className="card login-card" id="login-form" tabIndex={-1} onSubmit={submit}>
          <div className="login-a11y"><AccessibilityPanel login /></div>
          <span className="eyebrow">Acesso ao Klauz</span>
          <h2>Entre na sua conta</h2>
          <p className="subtitle">Abra um perfil da demonstração ou entre com suas credenciais.</p>
          {error && <div className="alert error" role="alert">{error}</div>}
          <section className="demo-logins" aria-labelledby="demo-profile-title">
            <h3 id="demo-profile-title">Perfis de demonstração</h3>
            <div className="demo-profile-grid">
              {demoUsers.map(({ icon: Icon, ...demo }) => <button key={demo.email} type="button" className="demo-login" disabled={login.isPending} onClick={() => enterDemo(demo.email)}>
                <Icon size={17} aria-hidden="true" />
                <span><strong>{demo.label}</strong><small>{demo.detail}</small></span>
                <ChevronRight className="demo-chevron" size={14} aria-hidden="true" />
              </button>)}
            </div>
            <Link to="/demo-guiada" className="breadcrumb"><Play size={14} /> Abrir demo guiada</Link>
            <TourButton onStart={onTour} />
          </section>
          <div className="login-fields">
            <div className="field"><label htmlFor="email">E-mail</label><input id="email" className="input" type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
            <div className="field"><label htmlFor="password">Senha</label><input id="password" className="input" type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></div>
            <button className="btn btn-primary" type="submit" disabled={login.isPending}>{login.isPending ? "Entrando..." : "Entrar"} <ArrowRight size={16} /></button>
          </div>
        </form>
      </section>
    </main>
  );
}

function AdminPage() {
  const confirmation = useRef<HTMLDialogElement>(null);
  const [toastVisible, setToastVisible] = useState(false);
  const reset = useMutation({
    mutationFn: async () => {
      const started = performance.now();
      const summary = await api<{ contracts: number; documents: number; publications: number }>("/admin/reset-demo", { method: "POST" });
      const elapsed = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 }).format((performance.now() - started) / 1000);
      return { summary, elapsed };
    },
    onSuccess: () => setToastVisible(true),
  });
  return <div className="page narrow-page">
    <div className="page-intro workspace-page-banner"><div><span className="eyebrow">Configurações do ambiente</span><h1>Administração</h1><p className="subtitle">Gerencie empresas, usuários, acessos e o ambiente de demonstração.</p></div></div>
    <AdminDirectory />
    <section className="card admin-reset-card">
      <div className="admin-reset-heading"><span className="kpi-icon"><RotateCcw size={20} /></span><div><h2>Carteira inicial</h2><p className="subtitle">Somente dados sintéticos</p></div></div>
      <p>Os envios, as revisões e as publicações da sessão serão descartados. A carteira original será restaurada e os documentos iniciais serão processados novamente.</p>
      {reset.error && <div className="alert error" role="alert">{reset.error.message}</div>}
      {reset.data && <dl className="admin-stats">
        <div><dt>Contratos</dt><dd>{reset.data.summary.contracts}</dd></div>
        <div><dt>Documentos</dt><dd>{reset.data.summary.documents}</dd></div>
        <div><dt>Publicações</dt><dd>{reset.data.summary.publications}</dd></div>
      </dl>}
      <button className="btn btn-primary" disabled={reset.isPending} onClick={() => confirmation.current?.showModal()}>
        {reset.isPending ? <><LoaderCircle size={16} className="animate-spin" /> Restaurando carteira…</> : <><RotateCcw size={16} /> Reiniciar demonstração</>}
      </button>
      {reset.isPending && <p className="admin-progress" role="status">Aguarde o processamento dos documentos iniciais.</p>}
    </section>
    <McpPanel />
    <dialog className="review-dialog card" ref={confirmation} aria-labelledby="reset-confirm-title">
      <span className="eyebrow">Confirmação</span><h2 id="reset-confirm-title">Reiniciar demonstração?</h2>
      <p className="subtitle">Isso apaga as alterações da sessão e restaura a carteira original.</p>
      <div className="finding-actions">
        <button className="btn btn-outline" onClick={() => confirmation.current?.close()} autoFocus>Cancelar</button>
        <button className="btn btn-gold" onClick={() => { confirmation.current?.close(); reset.mutate(); }}>Confirmar reinício</button>
      </div>
    </dialog>
    {reset.data && toastVisible && <div className="reset-toast card">
      <div role="status"><CheckCircle2 size={21} /><div><strong>Demonstração reiniciada</strong><p>Carteira restaurada em {reset.data.elapsed} s.</p></div></div>
      <button className="btn btn-quiet" aria-label="Fechar notificação" onClick={() => setToastVisible(false)}>×</button>
    </div>}
  </div>;
}

function CompaniesPage({ user }: { user: User }) {
  const companies = useQuery<any[]>({ queryKey: ["companies"], queryFn: () => api("/companies") });
  const openQuestions = useQuestions(user);
  if (companies.isLoading) return <LoadingState />;
  if (companies.error) return <ErrorState error={companies.error as Error} />;
  return <>
    <div className="page-intro"><div><span className="eyebrow">Escritório de advocacia</span><h1>Carteira de clientes</h1><p className="subtitle">Acompanhe as regras publicadas e os documentos que precisam da sua revisão.</p></div><div className="detail-actions"><ContractForm /><Link className="btn btn-outline" to="/chat"><Sparkles size={16} /> Perguntar à IA</Link></div></div>
    <div className="grid company-grid">
      {companies.data?.map((company) => <CompanyCard key={company.id} company={company} questions={openQuestions.data || []} />)}
      {!companies.data?.length && <div className="card"><EmptyState title="Nenhuma empresa atribuída" detail="As empresas vinculadas à sua carteira aparecerão aqui." /></div>}
    </div>
  </>;
}

function CompanyCard({ company, questions }: { company: any; questions: OfficeQuestion[] }) {
  const contracts = useQuery<ContractRow[]>({
    queryKey: ["contracts", company.id], queryFn: () => api(`/companies/${company.id}/contracts`),
  });
  const pending = contracts.data?.filter((item) => item.rules.atualizacao_em_revisao).length || 0;
  const open = questions.filter((item) => item.status === "aberta" && (item.company ? item.company === company.name
    : contracts.data?.some((row) => row.id === item.contract_id))).length;
  return <Link to={`/clientes/${company.id}`} className="card company-card">
    <div style={{ display: "flex", justifyContent: "space-between" }}><div className="brand-mark"><Building2 size={16} /></div><ArrowRight size={17} color="#98a3b0" /></div>
    <h2 style={{ marginTop: 17 }}>{company.name}</h2><span className="company-meta">CNPJ {company.cnpj}</span>
    <div className="company-counts"><span>{contracts.data?.length ?? "—"} contratos</span><span>{pending} revisões</span><span>{open} dúvidas</span></div>
  </Link>;
}

function CompanyPage({ user }: { user: User }) {
  const { id = "" } = useParams();
  return <Portfolio companyId={id} isClient={false} backTo={user.role === "admin" ? "/inicio" : "/clientes"} />;
}

function PortalPage({ user }: { user: User }) {
  return <Portfolio companyId={String(user.company_id || "")} isClient deadlinesCard={<ClientDeadlines user={user} />} />;
}

function WorkspaceContracts({ user }: { user: User }) {
  const portfolio = useWorkspacePortfolio(user);
  return <>
    <div className="page-intro"><div><span className="eyebrow">Gestão contratual</span><h1>Contratos</h1><p className="subtitle">Busque por código, título ou fornecedor e filtre por etapa ou situação.</p></div>
      <div className="portfolio-actions"><CalendarExport />{user.role === "advogado" && <Link className="btn btn-outline" to="/clientes">Carteira de clientes</Link>}<ContractForm /></div>
    </div>
    {portfolio.isLoading ? <LoadingState /> : portfolio.error ? <ErrorState error={portfolio.error} /> :
      <PortfolioTable rows={portfolio.data?.rows || []} isClient={false} />}
  </>;
}

function Portfolio({ companyId, isClient, deadlinesCard, backTo = "/clientes" }: { companyId: string; isClient: boolean; deadlinesCard?: ReactNode; backTo?: string }) {
  const companies = useQuery<{ id: number; name: string }[]>({ queryKey: ["companies"], queryFn: () => api("/companies") });
  const contracts = useQuery<ContractRow[]>({
    queryKey: ["contracts", companyId], queryFn: () => api(`/companies/${companyId}/contracts`),
    enabled: Boolean(companyId), refetchInterval: 4_000,
  });
  const rows = contracts.data || [];
  const company = companies.data?.find((item) => String(item.id) === companyId);
  const today = Date.parse(`${new Date().toISOString().slice(0, 10)}T00:00:00Z`);
  const upcoming = rows.filter((row) => {
    if (!row.deadline) return false;
    const days = (Date.parse(`${row.deadline}T00:00:00Z`) - today) / 86_400_000;
    return days >= 0 && days <= 90;
  }).length;
  const pending = rows.filter((row) => row.rules.atualizacao_em_revisao).length;
  const reviews = new Set(rows.flatMap((row) => Object.keys(categoryNames).flatMap((category) => {
    const rule = row.rules[category];
    if (!["aguardando_revisao", "revisao_necessaria"].includes(rule?.status)) return [];
    const docs = (rule.evidence || []).map((item: any) => `doc:${item.document_id}`);
    return docs.length ? docs : [`contrato:${row.id}`];
  }))).size;
  if (contracts.isLoading) return <LoadingState />;
  if (contracts.error) return <ErrorState error={contracts.error as Error} />;
  return <>
    {!isClient && <Link className="breadcrumb" to={backTo}><ArrowLeft size={14} /> {backTo === "/inicio" ? "Início" : "Carteira de clientes"}</Link>}
    <section className="portfolio-hero">
      <div>
        <span className="eyebrow">{isClient ? "Portal da empresa" : "Carteira de contratos"}{company && ` · ${company.name}`}</span>
        <h1>{isClient ? "Conclusões contratuais" : "Visão da carteira"}</h1>
        <p>{isClient ? "Consulte regras publicadas pelo escritório e confira as fontes de cada conclusão." : "Acompanhe os prazos de aviso, revise os achados e publique regras para a empresa."}</p>
      </div>
      <div className="portfolio-actions">{!isClient && <ContractForm key={companyId} companyId={companyId} />}
        <ExportDataLink companyId={Number(companyId)} />
        <Link className={cx("btn", isClient ? "btn-gold" : "btn-outline")} to={isClient ? "/chat" : "/duvidas"}>{isClient ? <Sparkles size={17} /> : <CircleHelp size={17} />}{isClient ? "Perguntar à IA" : "Caixa de dúvidas"}</Link>
      </div>
    </section>
    {isClient && pending > 0 && <div className="alert review-banner" role="status"><Clock3 size={20} /><div><strong>Atualização em revisão pelo escritório</strong><p>{pending === 1 ? "Um contrato tem atualização em análise." : `${pending} contratos têm atualizações em análise.`} As conclusões abaixo são as últimas publicadas.</p></div></div>}
    <div className={cx("grid kpi-grid", isClient && "client-kpis")}>
      <Kpi icon={<FileText size={18} />} label="Contratos na carteira" value={rows.length} note="Nesta empresa" />
      <Kpi icon={<CalendarClock size={18} />} label="Prazos nos próximos 90 dias" value={upcoming} note="Data-limite do aviso" />
      {!isClient && <Kpi icon={<FileCheck2 size={18} />} label="Documentos em revisão" value={reviews} note="Documentos que precisam do escritório" />}
      <Kpi icon={<Clock3 size={18} />} label="Atualizações em revisão" value={pending} note="Contratos com pendências" />
    </div>
    {deadlinesCard}
    <PortfolioTable rows={rows} isClient={isClient} />
  </>;
}

function PortfolioTable({ rows, isClient }: { rows: ContractRow[]; isClient: boolean }) {
  const [params, setParams] = useSearchParams();
  const stage = params.get("etapa") || "";
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const normalized = (value: string) => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase("pt-BR");
  const matches = rows.filter((row) => {
    if (stage && row.stage !== stage) return false;
    const rules = Object.keys(categoryNames).map((category) => row.rules[category]);
    if (status === "revisao" && !rules.some((rule) => reviewStatuses.includes(rule?.status))) return false;
    if (status === "nao_analisado" && rules.some((rule) => rule?.status && rule.status !== "sem_publicacao")) return false;
    return normalized([row.code, row.supplier, row.title].join(" ")).includes(normalized(search.trim()));
  });
  return <section className="card table-card">
    <div className="section-heading"><div><h2>{isClient ? "Conclusões publicadas" : "Regras contratuais"}</h2>
      <p className="subtitle">Abra um contrato para ver {isClient ? "as fontes compartilhadas" : "a cadeia de evidências"}.</p></div>
      <span className="badge badge-blue">{matches.length} {matches.length === 1 ? "contrato" : "contratos"}</span></div>
    {!isClient && <div className="portfolio-filters">
      <label>Buscar contrato<input className="input" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Código, título ou fornecedor" /></label>
      <label>Etapa<select className="input" value={stage} onChange={(event) => { const next = new URLSearchParams(params); if (event.target.value) next.set("etapa", event.target.value); else next.delete("etapa"); setParams(next, { replace: true }); }}><option value="">Todas as etapas</option>{contractStages.map((key) => <option key={key} value={key}>{stageLabels[key]}</option>)}</select></label>
      <label>Análise<select className="input" value={status} onChange={(event) => setStatus(event.target.value)}><option value="">Todas as situações</option><option value="revisao">Em revisão</option><option value="nao_analisado">Não analisado</option></select></label>
    </div>}
    {!matches.length ? <EmptyState title="Nenhum contrato encontrado" detail={isClient ? "As conclusões aparecem aqui após publicação pelo escritório." : "Nenhum contrato corresponde à seleção atual."} /> : <div className="table-wrap" tabIndex={0} role="region" aria-label="Tabela de contratos">
        <table className="portfolio-table" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Fornecedor / contrato</th><th role="columnheader">Renovação automática</th><th role="columnheader">Aviso para não renovar</th><th role="columnheader">Data-limite do aviso</th><th role="columnheader">Situação</th><th role="columnheader">Fontes</th><th role="columnheader">Rescisão / responsabilidade</th></tr></thead>
          <tbody role="rowgroup">{matches.map((row) => <PortfolioRow key={row.id} row={row} isClient={isClient} />)}</tbody>
        </table>
      </div>}
  </section>;
}

function Kpi({ icon, label, value, note }: { icon: ReactNode; label: string; value: number; note: string }) {
  return <div className="card kpi-card"><span className="kpi-icon" aria-hidden="true">{icon}</span><div><span className="kpi-label">{label}</span><strong className="kpi-value">{value}</strong><span className="kpi-note">{note}</span></div></div>;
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

function OcrBadge() {
  return <span className="badge badge-amber"><ScanLine size={13} /> OCR — conferir com original</span>;
}

function PortfolioRow({ row, isClient }: { row: ContractRow; isClient: boolean }) {
  const renewal = renewalValue(row.rules.renovacao?.value);
  const notice = row.rules.aviso_nao_renovacao?.value;
  const rowPending = row.rules.atualizacao_em_revisao === true;
  const status = row.rules.aviso_nao_renovacao?.status || row.rules.renovacao?.status || "sem_publicacao";
  const sourceCount = row.rules.aviso_nao_renovacao?.evidence_count || row.rules.renovacao?.evidence_count || 0;
  return <tr role="row" className={cx(rowPending && "changed-row")}>
    <td role="cell"><Link className="contract-link" to={`/contratos/${row.id}`}>{row.supplier || "Fornecedor não informado"} <ChevronRight size={14} /><br /><span className="muted">{row.code}{row.title && ` · ${row.title}`}</span></Link>{!isClient && row.rules.alterado && <span className="changed-mark">alterado</span>}</td>
    <td role="cell" data-label="Renovação automática"><span className={renewal === null ? "muted" : "strong"}>{renewal === null ? "—" : renewal ? "Sim" : "Não"}</span></td>
    <td role="cell" data-label="Aviso para não renovar" className="strong">{noticeText(notice)}</td>
    <td role="cell" data-label="Data-limite do aviso"><span className="strong">{dateLabel(row.deadline)}</span>{row.deadline_origem === "manual" && <> <ManualBadge justification={row.rules.aviso_nao_renovacao?.ajuste_manual?.justificativa} /></>}</td>
    <td role="cell" data-label="Situação">{!isClient && Object.keys(categoryNames).every((category) => !row.rules[category] || row.rules[category].status === "sem_publicacao") ? <span className="badge badge-gray"><CircleHelp size={13} aria-hidden="true" /> Não analisado</span> : <StatusBadge status={status} pending={false} />}
      {row.stage && <div className="portfolio-stage"><StageBadge stage={row.stage} /></div>}{rowPending && <span className="row-review"><Clock3 size={12} /> {isClient ? "Atualização em revisão" : "Atualização pendente"}</span>}</td>
    <td role="cell" data-label="Fontes"><span className="muted">{sourceCount ? `${sourceCount} ${sourceCount === 1 ? "fonte" : "fontes"}` : "—"}</span></td>
    <td role="cell" data-label="Rescisão / responsabilidade"><PortfolioLegalRules rules={row.rules} code={row.code} isClient={isClient} /></td>
  </tr>;
}

function PortfolioLegalRules({ rules, code, isClient }: { rules: ContractRow["rules"]; code: string; isClient: boolean }) {
  const categories = ["rescisao", "limitacao_responsabilidade"].filter((category) => rules[category]?.value && (!isClient || rules[category]?.status === "publicado"));
  return categories.length ? <details className="portfolio-legal"><summary>Ver regras</summary>{categories.map((category) => <div key={category}>
    <strong>{categoryNames[category]}</strong><LegalRuleFields category={category} value={legalRuleValue(category, rules[category].value, code)} />
    <p>{formatRule(category, rules[category].value)}</p>
  </div>)}</details> : <span className="muted">—</span>;
}

function ContractPage({ user }: { user: User }) {
  const { id = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const queryClient = useQueryClient();
  const detail = useQuery<any>({
    queryKey: ["contract", id], queryFn: () => api(`/contracts/${id}`), refetchInterval: 2_000,
  });
  const dates = useManualDates(Number(id), Boolean(detail.data));
  if (detail.isLoading) return <LoadingState label="Carregando contrato..." />;
  if (detail.error) return <ErrorState error={detail.error as Error} />;
  const contract = detail.data;
  const isClient = user.role === "cliente";
  const activeDates = dates.data?.filter((row) => !row.revogado_em) || [];
  const startOverride = activeDates.find((row) => row.campo === "inicio_vigencia" && row.valor === contract.start_date);
  const endOverride = activeDates.find((row) => row.campo === "termino_vigencia" && row.valor === contract.end_date);
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["contract", id] });
    queryClient.invalidateQueries({ queryKey: ["contracts"] });
    queryClient.invalidateQueries({ queryKey: ["history", id] });
    queryClient.invalidateQueries({ queryKey: ["comparacao", contract.id] });
    queryClient.invalidateQueries({ queryKey: ["prazos"] });
    queryClient.invalidateQueries({ queryKey: ["datas-manuais", contract.id] });
    queryClient.invalidateQueries({ queryKey: ["alertas"] });
    queryClient.invalidateQueries({ queryKey: ["linha-do-tempo", contract.id] });
    queryClient.invalidateQueries({ queryKey: ["painel"] });
    queryClient.invalidateQueries({ queryKey: ["valor"] });
    queryClient.invalidateQueries({ queryKey: ["auditoria"] });
  };
  const tabs = [
    ["visao-geral", "Visão geral"], ["documentos", "Documentos"], ...(!isClient ? [["achados", "Achados"]] : []),
    ["negociacao", "Negociação"], ["historico", "Histórico"], ["comparacao", "Comparar versões"],
  ];
  const requested = params.get("tab");
  const tab = tabs.some(([key]) => key === requested) ? requested : "visao-geral";
  const setTab = (value: string) => { const next = new URLSearchParams(params); next.set("tab", value); setParams(next, { replace: true }); };
  const processing = !isClient && contract.documents?.some((doc: any) => ["pendente", "processando"].includes(doc.processing_status));
  const latestRun = contract.findings?.[0]?.run_id;
  const findings = contract.findings?.filter((item: any) => item.run_id === latestRun) || [];
  return <>
    <div className="detail-hero">
      <div><Link to={isClient ? "/portal" : `/clientes/${contract.company_id}`} className="breadcrumb"><ArrowLeft size={13} /> Voltar à carteira</Link><div className="detail-code">{contract.code}{contract.supplier && ` · ${contract.supplier}`}</div><h1>{contract.title || "Contrato sem título"}</h1><p className="subtitle">Vigência: {dateLabel(contract.start_date)}{startOverride && <> <ManualBadge justification={startOverride.justificativa} /></>} a {dateLabel(contract.end_date)}{endOverride && <> <ManualBadge justification={endOverride.justificativa} /></>}</p>
        {contract.stage && <div className="portfolio-stage"><StageBadge stage={contract.stage} /></div>}</div>
      <div className="detail-actions">
        {user.role === "advogado" && <Link className="btn btn-outline" to="/como-decide" state={{ contractId: contract.id }}>Como o Klauz decide <ArrowRight size={15} /></Link>}
        <Link className="btn btn-outline" to={`/chat?contract_id=${contract.id}`}><Sparkles size={16} /> Perguntar ao Klauz</Link>
        <ContractPdf user={user} id={contract.id} code={contract.code} />
        <CalendarExport contractId={contract.id} code={contract.code} />
        <ExportDataLink contractId={contract.id} />
        {isClient && <Link className="btn btn-gold" to={`/duvidas?nova=1&contract_id=${contract.id}`}><MessageSquareText size={16} /> Perguntar ao escritório</Link>}
        {!isClient && <button className="btn btn-gold" onClick={() => setTab("documentos")}><UploadCloud size={16} /> Enviar documento</button>}
        {!isClient && <ContractActions key={contract.id} contract={contract} onChanged={refresh} isAdmin={user.role === "admin"} />}
        {!isClient && <ManualDates key={`manual-dates:${contract.id}`} id={contract.id} changed={refresh} />}
      </div>
    </div>
    {contract.rules?.atualizacao_em_revisao && isClient && <div className="alert review-banner" role="status"><Clock3 size={20} /><div><strong>Atualização em revisão pelo escritório</strong><p>As conclusões abaixo são as últimas publicadas.</p></div></div>}
    {processing && <div className="alert review-banner" role="status"><LoaderCircle size={19} className="animate-spin" /><div><strong>Documento em processamento</strong><p>Os dados serão atualizados automaticamente quando a análise terminar.</p></div></div>}
    {!isClient && contract.documents?.some((doc: any) => doc.processing_status === "erro") && <div className="alert error" role="alert"><p>Não foi possível processar um documento. Veja os detalhes na aba Documentos.</p></div>}
    <nav className="tabs" aria-label="Seções do contrato">{tabs.map(([key, label]) => <button key={key} className={cx("tab", tab === key && "active")} onClick={() => setTab(key)} aria-current={tab === key ? "page" : undefined}>{label}</button>)}</nav>
    {tab === "visao-geral" && <><NoticeChain contract={contract} finding={findings.find((item: any) => item.category === "aviso_nao_renovacao")} isClient={isClient} onReview={() => setTab("achados")} /><ContractSummary contract={contract} isClient={isClient} /><ContractAsk user={user} contract={contract} /></>}
    {tab === "comparacao" && <ComparisonPanel user={user} contractId={contract.id} code={contract.code} publications={contract.publications || []} formatRule={formatRule} />}
    {tab === "negociacao" && <ContractTimeline key={contract.id} user={user} id={contract.id} documents={contract.documents || []} refresh={refresh} />}
    {tab === "achados" && !isClient && <FindingsPanel contract={contract} findings={findings} onChanged={refresh} />}
    {tab === "documentos" && <div data-tour-documents><DocumentsPanel contract={contract} isClient={isClient} onChanged={refresh} /></div>}
    {tab === "historico" && <HistoryPanel contractId={id} publications={contract.publications || []} isClient={isClient} />}
  </>;
}

function noticeFromQuote(quote: string) {
  return quote.match(/\b(\d+)\s*(?:\([^)]+\)\s*)?dias(?:\s+(?:corridos|úteis))?\b/iu)?.[0]
    .replace(/\s*\([^)]+\)/u, "") || "Consultar cláusula";
}

function NoticeChain({ contract, finding, isClient, onReview }: { contract: any; finding?: any; isClient: boolean; onReview: () => void }) {
  const rule: Rule | undefined = contract.rules?.aviso_nao_renovacao;
  const evidence = [...(rule?.evidence || [])].reverse();
  const ignored: { document_id: number; reason: string }[] = isClient ? [] : finding?.ignored || [];
  const documents = contract.documents || [];
  const gap = rule?.gap_reason;
  const last = evidence[evidence.length - 1];
  if (!evidence.length && !ignored.length) return null;
  return <section className="card chain-card" aria-labelledby="chain-title">
    <div className="chain-heading">
      <div><span className="eyebrow">Como a regra foi determinada</span><h2 id="chain-title">Cadeia de evidências</h2><p className="subtitle">Prazo de aviso para não renovar</p></div>
      {isClient ? <span className="badge badge-green"><ShieldCheck size={13} /> Conclusão publicada</span> : <button className="btn btn-outline" onClick={onReview}><FileCheck2 size={15} /> Abrir revisão</button>}
    </div>
    {evidence.length > 0 && <ol className="chain">
      {evidence.map((item, index) => {
        const doc = documents.find((document: any) => String(document.id) === String(item.document_id));
        const isAmendment = item.document_kind === "aditivo" || doc?.kind === "aditivo";
        const amendmentNumber = item.document_title.match(/aditivo(?:\s+n[º°o.]?\s*|[-_])(\d+)/iu)?.[1];
        return <li className="chain-step" key={item.id}>
          <span className="chain-index">{String(index + 1).padStart(2, "0")}</span>
          <div><span>{isAmendment ? `Aditivo${amendmentNumber ? ` nº ${amendmentNumber}` : ""}` : "Contrato-base"}</span>
          <strong>{noticeFromQuote(item.quote)}</strong>
          <small>{doc?.effective_date ? `Vigência: ${dateLabel(doc.effective_date)}` : `${item.clause_ref || item.clause || "Cláusula não identificada"} · p. ${item.page}`}</small></div>
        </li>;
      })}
      <li className="chain-step chain-result"><span className="chain-index"><ShieldCheck size={16} /></span><div>
        <span>{isClient ? "Regra publicada" : gap ? "Regra em revisão" : "Regra vigente"}</span>
        <strong>{noticeText(rule?.value)}</strong>
        <small>{contract.deadline ? `Data-limite: ${dateLabel(contract.deadline)}` : last?.clause_ref || last?.clause}{contract.deadline_origem === "manual" && <> <ManualBadge justification={rule?.ajuste_manual?.justificativa} /></>}</small>
      </div></li>
    </ol>}
    {gap && <div className="alert chain-gap" role="status"><AlertCircle size={15} /> {gap}</div>}
    {!!ignored.length && <div className="excluded-sources"><h3>Não entram na regra</h3><ul>
      {ignored.map((item) => <li key={`${item.document_id}-${item.reason}`}><FileText size={15} /><div><strong>{documents.find((doc: any) => String(doc.id) === String(item.document_id))?.title || "Documento sem título disponível"}</strong><span>{item.reason === "minuta/proposta não formalizada" ? "Minuta não assinada ou não formalizada" : item.reason}</span></div></li>)}
    </ul></div>}
  </section>;
}

function ContractSummary({ contract, isClient }: { contract: any; isClient: boolean }) {
  const manualNotice = contract.deadline_origem === "manual" ? contract.rules?.aviso_nao_renovacao?.ajuste_manual : undefined;
  const categories = Object.keys(categoryNames).filter((category) => !isClient || contract.rules?.[category]?.status === "publicado" || (category === "aviso_nao_renovacao" && manualNotice));
  if (!categories.length) return <section className="card"><EmptyState title="Nenhuma conclusão publicada" detail="As regras ficam visíveis aqui depois da revisão do escritório." /></section>;
  return <div className="grid summary-grid">
    {categories.map((category) => {
      const publication = contract.publications?.find((item: any) => item.category === category && item.status === "publicado");
      const current = isClient ? publication : contract.rules?.[category];
      const value = current?.value || current?.value_json;
      const evidence = current?.evidence || [];
      const display = formatRule(category, value);
      return <section className="card rule-detail" key={category} data-rule={category}>
        <h3>{categoryNames[category]}</h3>
        <p>{display || (current?.gap_reason ? "Revisão necessária" : "Aguardando análise")}</p>
        <LegalRuleFields category={category} value={legalRuleValue(category, value, contract.code)} />
        {current?.gap_reason && <div className="alert" style={{ marginTop: 12 }}>{current.gap_reason}</div>}
        {category === "aviso_nao_renovacao" && manualNotice
          ? <p className="muted" style={{ marginTop: 9 }}>Data-limite: <strong>{dateLabel(manualNotice.valor)}</strong> <ManualBadge justification={manualNotice.justificativa} /></p>
          : current?.calculation?.resultado && <p className="muted" style={{ marginTop: 9 }}>Data-limite: <strong>{dateLabel(current.calculation.resultado)}</strong></p>}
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
      <div className="evidence-meta">{evidence.document_title} · p. {evidence.page} · {evidence.clause_ref || evidence.clause}</div>
    </button>
    {selected && <MobileEvidence open={selected} close={() => setSelected(false)}><div className="source-text" style={{ padding: 12 }} aria-live="polite">{source.isLoading ? "Carregando fonte..." : source.data?.text ? <HighlightedText text={source.data.text} ranges={source.data.highlight_ranges || []} /> : "Fonte indisponível"}</div></MobileEvidence>}
  </div>;
}

function FindingsPanel({ contract, findings, onChanged }: { contract: any; findings: any[]; onChanged: () => void }) {
  const isPublished = (finding: any) => hasCurrentPublication(finding, contract.publications);
  const canPublish = findings.some((finding) => finding.status === "revisado" && !isPublished(finding));
  const publishAll = useMutation({
    mutationFn: () => api(`/contracts/${contract.id}/publish-reviewed`, {
      method: "POST", body: JSON.stringify({ share_sources: true }),
    }),
    onSuccess: onChanged,
  });
  return <section className="card panel">
    <div className="section-heading" style={{ padding: 0, marginBottom: 18 }}>
      <div><h2>Revisão dos achados</h2><p className="subtitle">Confirme as conclusões e compartilhe as fontes antes da publicação.</p></div>
      <button className="btn btn-gold" onClick={() => publishAll.mutate()} disabled={publishAll.isPending || !canPublish}><ShieldCheck size={16} /> Compartilhar fontes e publicar revisados</button>
    </div>
    {publishAll.error && <div className="alert error">{(publishAll.error as Error).message}</div>}
    {isMocked("seguranca") && contract.code === "CT-AUR-001" && <SecurityPreview finding />}
    {!findings.length && <EmptyState title="Nenhum achado disponível" detail="Os documentos estão aguardando processamento ou não há novas regras." />}
    {findings.map((finding) => <FindingCard key={finding.id} finding={finding} warning={findingWarning(finding, contract.documents || [])} published={finding.status === "revisado" && isPublished(finding)} onChanged={onChanged} />)}
  </section>;
}

function FindingCard({ finding, published, warning, onChanged }: { finding: any; published: boolean; warning?: string | null; onChanged: () => void }) {
  const [reviewError, setReviewError] = useState("");
  const [decision, setDecision] = useState("confirmar");
  const dialog = useRef<HTMLDialogElement>(null);
  const review = useMutation({
    mutationFn: (payload: any) => api(`/findings/${finding.id}/review`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => { dialog.current?.close(); onChanged(); },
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
    setDecision(decision);
    setReviewError("");
    dialog.current?.querySelector("form")?.reset();
    dialog.current?.showModal();
  };
  function submitReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const justification = String(data.get("justification") || "").trim();
    if (!justification) return setReviewError("Informe a justificativa da revisão.");
    let new_value = undefined;
    if (decision === "corrigir") {
      if (finding.category === "aviso_nao_renovacao") {
        new_value = { ...finding.value, dias: Number(data.get("dias")), unidade: data.get("unidade"), marco: data.get("marco") };
      } else {
        try { new_value = JSON.parse(String(data.get("value"))); } catch { setReviewError("O valor informado não é um JSON válido."); return; }
      }
    }
    setReviewError("");
    review.mutate({ decision, justification, new_value });
  }
  return <article className="card finding">
    <div className="finding-head"><div><h3>{categoryNames[finding.category] || finding.category}</h3><div className="finding-value">{formatRule(finding.category, finding.value) || "Valor não identificado"}</div><LegalRuleFields category={finding.category} value={finding.value} /></div><div className="status-group"><StatusBadge status={published ? "publicado" : finding.status} pending={false} />{finding.ocr === true && <OcrBadge />}<SecurityBadge warning={warning} /></div></div>
    {finding.gap_reason && <div className="alert">{finding.gap_reason}</div>}
    {(finding.evidence || []).map((item: Evidence) => <EvidenceCard key={item.id} evidence={item} />)}
    {!!finding.ignored?.length && <div className="evidence-meta" style={{ marginTop: 12 }}>Documentos ignorados: {finding.ignored.map((item: any) => item.reason).join(" · ")}</div>}
    {publish.error && <div className="alert error" role="alert">{publish.error.message}</div>}
    {finding.status !== "revisado" && <div className="finding-actions">
      {!finding.gap_reason && finding.status !== "revisao_necessaria" && <button className="btn btn-primary" onClick={() => askReview("confirmar")} disabled={review.isPending}><Check size={15} /> Confirmar</button>}
      <button className="btn btn-outline" onClick={() => askReview("corrigir")} disabled={review.isPending}>Corrigir valor</button>
      <button className="btn btn-quiet" onClick={() => askReview("manter_pendente")} disabled={review.isPending}>Manter pendente</button>
    </div>}
    {finding.status === "revisado" && !published && <div className="finding-actions"><button className="btn btn-gold" onClick={() => { setReviewError(""); publish.mutate(); }} disabled={publish.isPending}><ShieldCheck size={15} /> Compartilhar fontes e publicar</button></div>}
    <dialog className="review-dialog card" ref={dialog} aria-label="Revisar achado">
      <form onSubmit={submitReview}>
        <span className="eyebrow">Revisão do escritório</span><h2>{decision === "corrigir" ? "Corrigir valor" : decision === "confirmar" ? "Confirmar conclusão" : "Manter revisão pendente"}</h2>
        <p className="subtitle">{categoryNames[finding.category]}</p>
        {decision === "corrigir" && (finding.category === "aviso_nao_renovacao" ? <>
          <div className="field"><label htmlFor={`dias-${finding.id}`}>Antecedência (dias)</label><input className="input" id={`dias-${finding.id}`} name="dias" type="number" min="0" required defaultValue={finding.value?.dias ?? finding.value?.notice_days} /></div>
          <div className="field"><label htmlFor={`unidade-${finding.id}`}>Unidade</label><select className="input" id={`unidade-${finding.id}`} name="unidade" defaultValue={finding.value?.unidade ?? finding.value?.unit}><option value="corridos">Dias corridos</option><option value="uteis">Dias úteis</option></select></div>
          <div className="field"><label htmlFor={`marco-${finding.id}`}>Marco do aviso</label><input className="input" id={`marco-${finding.id}`} name="marco" defaultValue={finding.value?.marco || finding.value?.reference} /></div>
        </> : <div className="field"><label htmlFor={`value-${finding.id}`}>Novo valor (JSON)</label><textarea className="input" id={`value-${finding.id}`} name="value" rows={4} defaultValue={JSON.stringify(finding.value || {}, null, 2)} required /></div>)}
        <div className="field"><label htmlFor={`justification-${finding.id}`}>Justificativa</label><textarea className="input" id={`justification-${finding.id}`} name="justification" rows={3} required /></div>
        {reviewError && <div className="alert error" role="alert">{reviewError}</div>}
        <div className="finding-actions"><button className="btn btn-outline" type="button" onClick={() => dialog.current?.close()}>Cancelar</button><button className="btn btn-primary" disabled={review.isPending} type="submit">{review.isPending ? "Salvando…" : "Salvar revisão"}</button></div>
      </form>
    </dialog>
  </article>;
}

function DocumentsPanel({ contract, isClient, onChanged }: { contract: any; isClient: boolean; onChanged: () => void }) {
  const [params] = useSearchParams();
  const selectedDoc = params.get("documento");
  const selectedPage = params.get("pagina");
  const [message, setMessage] = useState("");
  const upload = useMutation({
    mutationFn: (formData: FormData) => api(`/contracts/${contract.id}/documents`, { method: "POST", body: formData }),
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
    setMessage("");
    upload.mutate(data, { onSuccess: () => form.reset() });
  }
  return <section className="card panel">
    <h2>Documentos do contrato</h2>
    {!isClient && <form className="upload-form" onSubmit={sendUpload}>
      <div className="field"><label htmlFor="file">Arquivo PDF</label><input className="input" id="file" name="file" type="file" accept="application/pdf,.pdf" required /></div>
      <div className="field"><label htmlFor="kind">Tipo</label><select className="input" name="kind" id="kind"><option value="aditivo">Aditivo</option><option value="contrato">Contrato</option><option value="minuta">Minuta</option></select></div>
      <div className="field"><label htmlFor="formal_status">Formalização</label><select className="input" name="formal_status" id="formal_status"><option value="formalizado">Formalizado</option><option value="minuta">Minuta / proposta</option></select></div>
      <div className="field"><label htmlFor="effective_date">Vigência a partir de</label><input className="input" name="effective_date" id="effective_date" type="date" /></div>
      <button className="btn btn-primary" type="submit" disabled={upload.isPending}>{upload.isPending ? <><LoaderCircle size={16} className="animate-spin" /> Enviando…</> : <><UploadCloud size={16} /> Enviar</>}</button>
    </form>}
    {message && <div className={cx("alert", (upload.isError || upload.data?.processing_status === "erro") && "error")} role={upload.isError ? "alert" : "status"}>{message}</div>}
    {retry.error && <ErrorState error={retry.error} />}
    {isMocked("seguranca") && !isClient && contract.code === "CT-AUR-001" && <SecurityPreview />}
    {!contract.documents?.length && <EmptyState title={isClient ? "Nenhum documento compartilhado" : "Nenhum documento enviado"} detail={isClient ? "Documentos liberados para consulta aparecerão aqui." : "Envie um PDF para iniciar a análise do contrato."} />}
    {contract.documents?.map((document: any) => <div key={document.id} className={cx("document-row", selectedDoc === String(document.id) && "document-search-match")}>
      <div><div className="doc-title"><FileText size={14} style={{ verticalAlign: "middle", marginRight: 7 }} />{document.title}</div>
        <div className="doc-subtitle">{document.kind} · {document.pages || "—"} páginas · {document.visibility === "interno" ? "Interno" : "Compartilhado"}</div>
        {document.processing_error && <div className="evidence-meta">{document.processing_error}</div>}
      </div>
      <div className="status-group">
        {document.ocr === true && <OcrBadge />}
        <SecurityBadge warning={document.alerta_seguranca} />
        <span className={cx("badge", document.processing_status === "concluido" ? "badge-green" : document.processing_status === "erro" ? "badge-red" : "badge-blue")}>
          {document.processing_status === "concluido" ? "Processado" : document.processing_status === "erro" ? "Erro" : document.processing_status === "pendente" ? "Na fila" : "Processando"}
        </span>
        {document.processing_status === "erro" && !isClient && <button className="btn btn-outline" onClick={() => retry.mutate(document.id)}>Tentar novamente</button>}
        <a className="icon-btn" href={`/api/documents/${document.id}/file${selectedDoc === String(document.id) && selectedPage && /^\d+$/.test(selectedPage) ? `#page=${selectedPage}` : ""}`} target="_blank" rel="noreferrer" aria-label="Abrir PDF" title="Abrir PDF"><Download size={15} /></a>
        {!isClient && <RemoveDocument id={document.id} title={document.title} onChanged={onChanged} />}
      </div>
    </div>)}
  </section>;
}

function HistoryPanel({ contractId, publications, isClient }: { contractId: string; publications: Publication[]; isClient: boolean }) {
  const history = useQuery<any[]>({ queryKey: ["history", contractId], queryFn: () => api(`/contracts/${contractId}/history`), enabled: !isClient });
  const activity = history.data?.filter((item) => item.entity !== "publication");
  const actions: Record<string, string> = { uploaded: "Documento enviado", confirmar: "Achado confirmado", corrigir: "Achado corrigido", manter_pendente: "Achado mantido em revisão", contrato_criado: "Contrato criado", contrato_editado: "Contrato editado", documento_removido: "Documento removido" };
  const versions = [...publications].sort((a, b) =>
    (b.published_at || "").localeCompare(a.published_at || "") || b.id - a.id);
  return <div className="grid"><section className="card panel"><h2>Histórico de publicações</h2>
    {!publications.length && <EmptyState title="Nenhuma publicação registrada" detail="As versões publicadas pelo escritório aparecerão aqui." />}
    {versions.map((item, index) => {
      const previous = versions.slice(index + 1).find((version) => version.category === item.category);
      const format = (value: any) => (item.category === "aviso_nao_renovacao" ? noticeText(value) : formatRule(item.category, value)) || "Valor não identificado";
      const author = item.published_by_name ?? item.publisher ?? item.published_by;
      const publisher = typeof author === "string" ? author : typeof author === "object" ? author?.name : undefined;
      return <div className="timeline-item" key={item.id}>
        <div><div className="strong">{categoryNames[item.category]}</div>
          <div className="publication-change">
            {previous && <><span><span className="sr-only">Antes: </span>{format(previous.value)}</span><span aria-hidden="true">→</span></>}
            <strong><span className="sr-only">{previous ? "Depois: " : "Valor: "}</span>{format(item.value)}</strong>
          </div>
          <small className="doc-subtitle">{publisher ? `Publicado por ${publisher}` : "Responsável pela publicação não informado"}</small>
        </div>
        <div className="publication-label"><span className={cx("badge", item.status === "publicado" ? "badge-green" : "badge-gray")}>{item.status === "publicado" ? "Publicação atual" : "Versão substituída"}</span><small>{item.published_at ? localTime(item.published_at) : "Data não informada"}</small></div>
      </div>;
    })}
  </section>
  {!isClient && <section className="card panel"><h2>Atividade do escritório</h2>
    {history.isLoading && <LoadingState />}
    {history.error && <ErrorState error={history.error} />}
    {activity?.length === 0 && <EmptyState title="Nenhuma atividade registrada" detail="Envios e ações de revisão aparecerão aqui." />}
    {activity?.map((item) => <div className="timeline-item" key={item.id}>
      <div><div className="strong">{actions[item.action] || "Atividade registrada"}</div>{item.data?.justification && <div className="doc-subtitle">{item.data.justification}</div>}</div>
      <span className="muted" style={{ fontSize: 11 }}>{localTime(item.created_at)}</span>
    </div>)}
  </section>}</div>;
}

function ContractAsk({ user, contract }: { user: User; contract: ContractRow }) {
  const navigate = useNavigate();
  const portfolio = useWorkspacePortfolio(user);
  const company = portfolio.data?.companies.find((item) => item.id === contract.company_id);
  return <section className="card panel contract-ask"><h2>Perguntar ao Klauz</h2>
    <SuggestedQuestions questions={suggestions(user.role, contract, company?.name)} onSend={(question) => navigate(`/chat?contract_id=${contract.id}`, { state: { question } })} />
  </section>;
}

function ChatPage({ user }: { user: User }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const contractId = searchParams.get("contract_id");
  const location = useLocation();
  const navigate = useNavigate();
  const portfolio = useWorkspacePortfolio(user);
  const contracts = portfolio.data?.rows || [];
  const selected = contracts.find((item) => String(item.id) === contractId);
  const companies = portfolio.data?.companies || [];
  const company = selected ? companies.find((item) => item.id === selected.company_id) : companies.length === 1 ? companies[0] : undefined;
  const initialQuestion = typeof location.state?.question === "string" ? location.state.question : undefined;
  return <div className="chat-page">
    <div className="page-intro chat-intro"><div><span className="eyebrow">Assistente jurídico</span><h1>Perguntar ao Klauz</h1><p className="subtitle">{user.role === "cliente" ? "Pergunte sobre as conclusões publicadas e confira as fontes no documento original." : "Consulte as regras e fontes da carteira atribuída ao escritório."}</p></div><span className="badge badge-blue"><Sparkles size={13} /> IA com fontes</span></div>
    {user.role === "advogado" && portfolio.data && <div className="field chat-contract"><label htmlFor="chat-contract">Contexto de contrato</label><select className="input" id="chat-contract" value={contractId || ""} onChange={(e) => setSearchParams(e.target.value ? { contract_id: e.target.value } : {})}><option value="">Toda a carteira atribuída</option>{contracts.map((item) => <option key={item.id} value={item.id}>{item.code} · {item.supplier}</option>)}</select></div>}
    {selected && user.role === "cliente" && <Link className="breadcrumb" to={`/contratos/${selected.id}`}><ArrowLeft size={14} /> {selected.code} · {selected.supplier}</Link>}
    <ChatWorkspace key={contractId || "all"} user={user} contractId={contractId && Number(contractId) > 0 ? Number(contractId) : null}
      selected={selected} company={company?.name} contracts={contracts} initialQuestion={initialQuestion}
      clearInitial={() => navigate(location.pathname + location.search, { replace: true, state: null })} />
  </div>;
}

function externalLink(link?: string) {
  if (!link) return null;
  try {
    const url = new URL(link);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

function normalizedQuote(text: string) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/\s+/g, " ").trim();
}

function CitedAnswer({ answer, citations, onSource }: { answer: string; citations: Citation[]; onSource: (citation: Evidence) => void }) {
  return <>{answer.split(/(\[\[fonte:[^\]]+\]\]|\*\*[^*\n]+\*\*)/g).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (!part.startsWith("[[fonte:")) return part;
    const id = part.slice(8, -2);
    const citation = citations.find((item) => item.id === id);
    const kind = id.startsWith("lei:") ? "legislação" : id.startsWith("prec:") ? "precedente" : null;
    if (kind || (citation && "external" in citation && citation.external)) {
      const source = citation as ExternalCitation | undefined;
      const href = externalLink(source?.link);
      const label = kind ? `Fonte externa · ${kind}` : "Fonte externa";
      return href ? <a key={index} className="citation-chip citation-external" href={href} target="_blank" rel="noopener noreferrer" title={source?.source ? `${source.source} · abre em nova aba` : "Abre em nova aba"}><ExternalLink size={12} /> {label}</a>
        : <span key={index} className="citation-chip citation-external">Fonte externa indisponível</span>;
    }
    return citation && "document_id" in citation ? <button type="button" key={index} className="citation-chip" onClick={() => onSource(citation)} aria-label={`Abrir fonte: ${citation.document_title}, página ${citation.page}, ${citation.clause_ref || citation.clause || "cláusula não identificada"}`}><FileText size={12} /> Fonte {citations.indexOf(citation) + 1} · p. {citation.page}</button> : <span key={index} className="muted">[Fonte indisponível]</span>;
  })}</>;
}

function VerifiedAnswer({ result, onSource }: { result: ChatResult; onSource: (citation: Evidence) => void }) {
  return <>
    {result.verificacao && <div className="answer-verification"><VerificationBadge verification={result.verificacao} /></div>}
    {annotateAnswer(result.answer, result.verificacao).map(({ text, motivo }, index) => {
      const content = <CitedAnswer answer={text} citations={result.citations} onSource={onSource} />;
      return motivo ? <span key={index}><mark className="answer-unsupported">{content}</mark> <span className="badge badge-amber" title={motivo}>sem fonte</span></span>
        : <CitedAnswer key={index} answer={text} citations={result.citations} onSource={onSource} />;
    })}
  </>;
}

function renderTraceAnswer(trace: AgentTrace) {
  return <CitedAnswer answer={trace.resposta} citations={trace.citacoes || []} onSource={(citation) => {
    window.open(`/api/documents/${encodeURIComponent(citation.document_id)}/file#page=${encodeURIComponent(citation.page)}`, "_blank", "noopener,noreferrer");
  }} />;
}

function FloatingAssistant({ user }: { user: User }) {
  const location = useLocation();
  const hidden = /^\/chat\/?$/.test(location.pathname);
  const [open, setOpen] = useState(false);
  const launcher = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const portfolio = useWorkspacePortfolio(user);
  const contracts = portfolio.data?.rows || [];
  const id = Number(/^\/contratos\/(\d+)\/?$/.exec(location.pathname)?.[1]) || null;
  const selected = contracts.find((item) => item.id === id);
  const company = portfolio.data?.companies.find((item) => item.id === selected?.company_id);
  useEffect(() => {
    const panel = dialog.current;
    if (!panel) return;
    if (open && !hidden && !panel.open) panel.showModal();
    if ((!open || hidden) && panel.open) panel.close();
  }, [open, hidden]);
  useEffect(() => {
    if (hidden) setOpen(false);
    const key = (event: KeyboardEvent) => {
      if (hidden || !event.altKey || event.ctrlKey || event.metaKey || event.key.toLowerCase() !== "k") return;
      event.preventDefault();
      setOpen((visible) => !visible);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [hidden]);
  return <>
    {!hidden && <button ref={launcher} type="button" className="assistant-launcher" aria-label="Abrir assistente Klauz" aria-keyshortcuts="Alt+K"
      aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(true)}><img src="/klaus-symbol.svg" alt="" /><span>Assistente Klauz</span></button>}
    <dialog ref={dialog} className="assistant-sheet" aria-labelledby="assistant-title"
      onCancel={(event) => { event.preventDefault(); setOpen(false); }}
      onClose={() => { if (!dialog.current?.open) { setOpen(false); launcher.current?.focus(); } }}>
      <header className="assistant-header">
        <img src="/klaus-symbol.svg" alt="" />
        <div><h2 id="assistant-title">Assistente Klauz</h2><p>{selected?.code || (id ? "Contrato aberto" : "Carteira autorizada")}</p></div>
        <Link to={`/chat${id ? `?contract_id=${id}` : ""}`} onClick={() => setOpen(false)}>Abrir em tela cheia</Link>
        <button type="button" className="icon-btn" aria-label="Fechar assistente" onClick={() => setOpen(false)}><X size={18} /></button>
      </header>
      <ChatWorkspace user={user} contractId={id} selected={selected} company={company?.name} contracts={contracts} compact active={open && !hidden} />
    </dialog>
  </>;
}

function ChatWorkspace({ user, contractId, selected, company, contracts, initialQuestion, clearInitial, compact = false, active = true }: {
  user: User; contractId: number | null; selected?: ContractRow; company?: string; contracts: ContractRow[]; initialQuestion?: string; clearInitial?: () => void; compact?: boolean; active?: boolean;
}) {
  const contractCode = selected?.code;
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState("");
  const [lastQuestion, setLastQuestion] = useState("");
  const [lastContractId, setLastContractId] = useState(contractId);
  const [messages, setMessages] = useState<{ role: "user" | "assistant"; text: string; result?: ChatResult }[]>([
    { role: "assistant", text: "Olá! Posso ajudar a consultar regras contratuais e explicar o que está publicado. As respostas incluem fontes para conferência." },
  ]);
  const [selectedEvidence, setSelectedEvidence] = useState<Evidence | null>(null);
  const [forwarded, setForwarded] = useState(false);
  const [chooseForwardContract, setChooseForwardContract] = useState(false);
  const [forwardContract, setForwardContract] = useState("");
  const result = messages[messages.length - 1]?.result;
  const shouldForward = result?.sugerir_encaminhamento ?? result?.suggest_question;
  const scrollArea = useRef<HTMLDivElement>(null);
  const sourcePage = useRef<HTMLDivElement>(null);
  const autoSent = useRef(false);
  const source = useQuery<{ text: string; highlight_ranges: { start: number; end: number }[] }>({
    queryKey: ["chat-source", selectedEvidence?.document_id, selectedEvidence?.page],
    queryFn: () => api(`/documents/${selectedEvidence?.document_id}/source?page=${selectedEvidence?.page}`),
    enabled: Boolean(selectedEvidence),
  });
  const selectedRanges = selectedEvidence && source.data?.highlight_ranges?.filter((range) =>
    normalizedQuote(source.data.text.slice(range.start, range.end)) === normalizedQuote(selectedEvidence.quote));
  const ask = useMutation({
    mutationFn: (text: string) => extensions(user).ask(
      contractCode && !text.toUpperCase().includes(contractCode.toUpperCase()) ? `Contrato selecionado: ${contractCode}. ${text}` : text,
      contractId,
    ),
    onSuccess: (result) => {
      setMessages((previous) => [...previous, { role: "assistant", text: result.answer, result }]);
    },
    onError: () => setMessages((previous) => [...previous, { role: "assistant", text: "IA indisponível — conteúdo publicado continua acessível." }]),
  });
  useEffect(() => {
    const area = scrollArea.current;
    if (area) area.scrollTop = area.scrollHeight;
  }, [messages, ask.isPending]);
  useEffect(() => {
    const page = sourcePage.current;
    const highlight = page?.querySelector("mark");
    if (page && highlight) page.scrollTop += highlight.getBoundingClientRect().top - page.getBoundingClientRect().top - 12;
  }, [source.data, selectedEvidence]);
  const forward = useMutation({
    mutationFn: () => extensions(user).createQuestion({
      contract_id: lastContractId ?? (forwardContract ? Number(forwardContract) : undefined), text: lastQuestion, from_chat: true,
      agent_trace_id: result?.trace_id ?? result?.agent_trace_id,
    }),
    onSuccess: () => { setForwarded(true); setChooseForwardContract(false); queryClient.invalidateQueries({ queryKey: ["questions"] }); },
  });
  function send(value: string, showTranscript = false) {
    const text = value.trim();
    if (!text || ask.isPending) return;
    setQuestion(showTranscript ? text : "");
    setLastQuestion(text);
    setLastContractId(contractId);
    setForwarded(false);
    setChooseForwardContract(false);
    setForwardContract("");
    setMessages((previous) => [...previous, { role: "user", text }]);
    ask.mutate(text);
  }
  useEffect(() => {
    if (!initialQuestion || autoSent.current) return;
    autoSent.current = true;
    send(initialQuestion);
    clearInitial?.();
  }, [initialQuestion]);
  return <div className={cx("chat-layout", compact && "compact-chat")}>
    <section className="card chat-window">
      {!compact && <div className="chat-heading"><span className="kpi-icon"><img className="chat-symbol" src="/klaus-symbol.svg" alt="" /></span><div><h2>{user.role === "cliente" ? "Conversa com o Klauz" : "Assistente da carteira"}</h2><span className="doc-subtitle">Fontes e contexto autorizados</span></div></div>}
      <div className="chat-messages" ref={scrollArea} role="log" aria-label="Conversa">
        {messages.map((message, index) => <div key={`${index}-${message.role}`} className={cx("message", message.role)} data-trace={message.result?.trace_id ?? message.result?.agent_trace_id}>
          {message.result ? <VerifiedAnswer result={message.result} onSource={setSelectedEvidence} />
            : message.text.startsWith("IA indisponível") ? <div className="chat-unavailable"><AlertCircle size={16} /><div><strong>IA indisponível — conteúdo publicado continua acessível.</strong><Link to={landing(user)} className="breadcrumb">Consultar carteira <ArrowRight size={13} /></Link></div></div>
            : message.text}
        </div>)}
        {(messages.length === 1 || compact) && <SuggestedQuestions questions={suggestions(user.role, selected, company)} disabled={ask.isPending || Boolean(contractId && !contractCode)} onSend={send} />}
        {ask.isPending && <div className="message assistant"><LoaderCircle size={14} className="animate-spin" /> Consultando o contexto autorizado...</div>}
      </div>
      <div className="chat-composer">
        <form className="chat-input" onSubmit={(event) => { event.preventDefault(); send(question); }}><input className="input" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Escreva uma pergunta sobre seus contratos..." aria-label="Sua pergunta" /><button className="btn btn-primary" type="submit" disabled={!question.trim() || ask.isPending}><Send size={15} /> Enviar</button></form>
        <AssistantVoice active={active} busy={ask.isPending} textToRead={result?.answer} onTranscript={(text) => send(text, true)} />
      </div>
    </section>
    <aside>
      {(!compact || selectedEvidence) && <MobileEvidence open={Boolean(selectedEvidence)} close={() => setSelectedEvidence(null)}><section className="card source-panel">
        <div className="section-heading" style={{ padding: 0, marginBottom: 12 }}><h2 style={{ fontSize: 14 }}>Visualizador de fonte</h2>{selectedEvidence && <button className="btn btn-quiet" onClick={() => setSelectedEvidence(null)} aria-label="Fechar fonte">×</button>}</div>
        {!selectedEvidence ? <div className="empty-state" style={{ padding: "23px 10px" }}><FileCheck2 size={21} /><p>Selecione uma citação para abrir o documento de origem.</p></div> : <>
          <div className="doc-title">{selectedEvidence.document_title}</div><div className="doc-subtitle">Página {selectedEvidence.page} · {selectedEvidence.clause_ref || selectedEvidence.clause}</div>
          <span className={cx("badge source-badge", selectedEvidence.quote_verified ? "badge-green" : "badge-amber")}>{selectedEvidence.quote_verified ? <ShieldCheck size={13} /> : <AlertCircle size={13} />}{selectedEvidence.quote_verified ? "Citação verificada" : "Citação não verificada"}</span>
          <blockquote className="highlight-quote">“{selectedEvidence.quote}”</blockquote>
          {source.isLoading ? <LoadingState label="Carregando fonte..." /> : source.error ? <ErrorState error={source.error} /> : <div className="source-text page-text" ref={sourcePage}><HighlightedText text={source.data?.text || "Texto da página indisponível."} ranges={selectedRanges || []} /></div>}
          <a className="btn btn-outline" style={{ marginTop: 13 }} href={`/api/documents/${selectedEvidence.document_id}/file#page=${selectedEvidence.page}`} target="_blank" rel="noreferrer"><Download size={14} /> Abrir PDF</a>
        </>}
      </section></MobileEvidence>}
      {(!compact || messages.some((message) => message.result?.trace?.length)) && <details className="card trace">
        <summary><Sparkles size={14} />O que a IA recebeu</summary>
        <p>Ferramentas consultadas e dados autorizados enviados ao modelo.</p>
        {!messages.some((message) => message.result?.trace?.length) && <p>Nenhuma chamada de ferramenta disponível nesta conversa.</p>}
        {messages.flatMap((message) => message.result?.trace || []).map((call, index) => <details key={index} className="trace-call"><summary>{index + 1}. {call.name}</summary>
          <strong>Parâmetros</strong><pre>{JSON.stringify(call.args, null, 2)}</pre><strong>Resultado</strong><pre>{JSON.stringify(call.result, null, 2)}</pre>
        </details>)}
      </details>}
      <div className="chat-footer">
        <span className="muted" style={{ fontSize: 11 }}>Fontes podem ser conferidas no original.</span>
        {user.role === "cliente" && !lastQuestion && <Link className="btn btn-outline" to={`/duvidas?nova=1${contractId ? `&contract_id=${contractId}` : ""}`}><MessageSquareText size={14} /> Perguntar ao escritório</Link>}
        {lastQuestion && (user.role === "cliente" || shouldForward) && <button className={`btn ${shouldForward ? "btn-gold" : "btn-outline"}`}
          onClick={() => user.role !== "cliente" && !lastContractId && !forwardContract ? setChooseForwardContract(true) : forward.mutate()}
          disabled={forwarded || forward.isPending || ask.isPending}>
          <MessageSquareText size={14} /> {forwarded ? "Dúvida encaminhada" : shouldForward ? "Encaminhar ao escritório" : "Perguntar ao escritório"}
        </button>}
      </div>
      {chooseForwardContract && <div className="field extension-card"><label htmlFor={compact ? "assistant-forward-contract" : "forward-contract"}>Contrato da dúvida</label>
        <select autoFocus className="input" id={compact ? "assistant-forward-contract" : "forward-contract"} value={forwardContract} onChange={(e) => setForwardContract(e.target.value)}>
          <option value="">{contracts.length ? "Selecione antes de encaminhar" : "Nenhum contrato disponível"}</option>
          {contracts.map((item) => <option key={item.id} value={item.id}>{item.code} · {item.supplier}</option>)}
        </select></div>}
      {forward.error && <div className="alert error" style={{ marginTop: 10 }}>{(forward.error as Error).message}</div>}
    </aside>
  </div>;
}

export default App;
