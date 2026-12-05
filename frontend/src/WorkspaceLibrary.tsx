import { useState } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { ArrowRight, BookOpen, FileCheck2, FileText, UploadCloud } from "lucide-react";
import { Link } from "react-router-dom";
import { api, categoryNames, formatDatesInText, labelCategories } from "./api";
import { LoadNotice, localTime, SectionIntro } from "./ExtensionUi";
import { extensions, type User } from "./extensionsApi";
import { hasCurrentPublication, reviewStatuses, useWorkspacePortfolio } from "./PortfolioData";

export default function WorkspaceLibrary({ user, mode }: { user: User; mode: "review" | "sources" }) {
  const isReview = mode === "review";
  const portfolio = useWorkspacePortfolio(user);
  const activity = useQuery({ queryKey: ["auditoria", user.id, ""], queryFn: () => extensions(user).audit(""), enabled: isReview });
  const [company, setCompany] = useState("");
  const [search, setSearch] = useState("");
  const fold = (value: string) => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase("pt-BR");
  const rows = (portfolio.data?.rows ?? []).filter((row) =>
    (!company || String(row.company_id) === company) && fold([row.code, row.title, row.supplier].join(" ")).includes(fold(search.trim())));
  const reviewed = isReview ? rows.filter((row) => Object.keys(categoryNames).some((key) => row.rules[key]?.status === "revisado")) : [];
  const details = useQueries({ queries: reviewed.map((row) => ({
    queryKey: ["contract", String(row.id)],
    queryFn: () => api<{ publications: Parameters<typeof hasCurrentPublication>[1] }>(`/contracts/${row.id}`),
  })) });
  const publicationsByContract = new Map(reviewed.map((row, index) => [row.id, details[index].data?.publications]));
  const rowsById = new Map(rows.map((row) => [row.id, row]));
  const published = (activity.data ?? []).flatMap((event) => {
    const { contract_id, company_id } = event.detalhes;
    if (event.tipo !== "publicacao" || typeof contract_id !== "number") return [];
    const row = rowsById.get(contract_id);
    return row && (company_id == null || row.company_id === company_id) ? [{ event, row }] : [];
  });
  const pending = rows.flatMap((row) => {
    const names = Object.entries(categoryNames).flatMap(([key, label]) => {
      const rule = row.rules[key];
      if (reviewStatuses.includes(rule?.status)) return [`${label} (revisar)`];
      const publications = publicationsByContract.get(row.id);
      if (rule?.status === "revisado" && publications && !hasCurrentPublication({ ...rule, category: key }, publications)) return [`${label} (publicar)`];
      return [];
    });
    return names.length ? [{ row, names }] : [];
  });
  return <div className="grid extension-page">
    <SectionIntro label={isReview ? "Controle do escritório" : "Acervo contratual"} title={isReview ? "Revisões e publicação" : "Fontes e evidências"}
      detail={isReview ? "Confira os documentos pendentes e acompanhe as conclusões publicadas." : "Confira trechos literais e abra o PDF na página da evidência."}
      action={isReview ? <Link to="/auditoria" className="btn btn-outline">Histórico de atividades <ArrowRight size={15} /></Link> : <Link to="/envio-em-lote" className="btn btn-primary"><UploadCloud size={16} /> Envio em lote</Link>} />
    <LoadNotice loading={portfolio.isLoading} error={portfolio.error} />
    {portfolio.data && <>
      <section className="card panel extensions-filters library-filters" aria-label="Filtrar contratos">
        <label>Buscar contrato<input type="search" className="input" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Código, título ou fornecedor" /></label>
        <label>Empresa<select className="input" value={company} onChange={(event) => setCompany(event.target.value)}><option value="">Todas as empresas</option>{portfolio.data.companies.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      </section>
      {!rows.length && <p className="card panel muted" role="status">Nenhum contrato encontrado.</p>}
      {isReview ? <div className="library-grid">
        <section className="card panel">
          <div className="extension-section-head"><h2><FileCheck2 size={17} /> Aguardando revisão ou publicação</h2><span className="badge badge-amber">{pending.length} contratos</span></div>
          <LoadNotice loading={details.some((detail) => detail.isLoading)} error={details.find((detail) => detail.error)?.error} />
          {pending.length ? pending.map(({ row, names }) => <Link className="library-row" key={row.id} to={`/contratos/${row.id}?tab=achados`}>
            <span><strong>{row.code} · {row.supplier}</strong><small>{names.join(" · ")}</small></span><ArrowRight size={16} />
          </Link>) : !details.some((detail) => detail.isLoading || detail.error) && <p className="muted">Nenhum contrato aguardando revisão ou publicação nesta seleção.</p>}
        </section>
        <section className="card panel">
          <div className="extension-section-head"><h2><BookOpen size={17} /> Publicações recentes</h2></div>
          <LoadNotice loading={activity.isLoading} error={activity.error} />
          {activity.data && (published.length ? published.map(({ row, event }) => <Link className="library-row" key={event.id} to={`/contratos/${row.id}?tab=historico`}>
            <span><strong>{row.code} · {formatDatesInText(labelCategories(event.resumo))}</strong><small>{localTime(event.quando)}{event.usuario && ` · ${event.usuario}`}</small></span><ArrowRight size={16} />
          </Link>) : <p className="muted">Nenhuma publicação nos eventos recentes desta seleção.</p>)}
        </section>
      </div> : rows.map((row) => {
        const evidence = [...new Map(Object.keys(categoryNames).flatMap((key) => row.rules[key]?.evidence || []).map((item) => [item.id, item])).values()];
        return <details className="card panel library-source" key={row.id}>
          <summary><BookOpen size={17} /><strong>{row.code} · {row.title || row.supplier}</strong><span className="badge badge-gray">{evidence.length} {evidence.length === 1 ? "evidência" : "evidências"}</span></summary>
          <Link className="btn btn-outline" to={`/contratos/${row.id}?tab=documentos`}><FileText size={15} /> Ver documentos</Link>
          {!evidence.length && <p className="muted">Nenhuma evidência vinculada a uma conclusão neste contrato.</p>}
          {evidence.map((item) => <div className="library-evidence" key={item.id}>
            <a className="contract-link" href={`/api/documents/${item.document_id}/file#page=${item.page}`} target="_blank" rel="noreferrer">{item.document_title} · p. {item.page}{item.clause_ref && ` · ${item.clause_ref}`}</a>
            <blockquote className="evidence-quote">{item.quote}</blockquote>
          </div>)}
        </details>;
      })}
    </>}
  </div>;
}
