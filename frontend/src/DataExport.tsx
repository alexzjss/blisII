import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Download, FileArchive, FileSpreadsheet } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError, downloadApi } from "./api";
import { LoadNotice, SectionIntro } from "./ExtensionUi";
import type { User } from "./extensionsApi";
import { useWorkspacePortfolio } from "./PortfolioData";

type Scope = "carteira" | "empresa" | "contrato";
const baseTables = { contratos: "Contratos", regras: "Regras", prazos: "Prazos", duvidas: "Dúvidas", documentos: "Documentos", negociacao: "Negociação", linha_do_tempo: "Linha do tempo" };
const officeTables = { achados: "Achados", auditoria: "Auditoria", rastreios_ia: "Rastreios da IA" };
const adminTables = { empresas: "Empresas", usuarios: "Usuários", atribuicoes: "Atribuições", avaliacoes: "Avaliações" };

export function ExportDataLink({ companyId, contractId }: { companyId?: number; contractId?: number }) {
  const search = contractId ? `?escopo=contrato&contrato_id=${contractId}` : companyId ? `?escopo=empresa&empresa_id=${companyId}` : "";
  return <Link className="btn btn-outline" to={`/exportar-dados${search}`}><Download size={15} /> Exportar dados</Link>;
}

export default function DataExport({ user }: { user: User }) {
  const [params] = useSearchParams();
  const initial = params.get("escopo");
  const [scope, setScope] = useState<Scope>(initial === "empresa" || initial === "contrato" ? initial : "carteira");
  const [company, setCompany] = useState(params.get("empresa_id") || "");
  const [contract, setContract] = useState(params.get("contrato_id") || "");
  const [includePdfs, setIncludePdfs] = useState(false);
  const portfolio = useWorkspacePortfolio(user);
  const companies = portfolio.data?.companies || [];
  const contracts = portfolio.data?.rows || [];
  const selectedCompany = companies.find((item) => String(item.id) === company || (!company && companies.length === 1));
  const selectedContract = contracts.find((item) => String(item.id) === contract);
  const canDownload = scope === "carteira" || (scope === "empresa" ? Boolean(selectedCompany) : Boolean(selectedContract));
  const tables = { ...baseTables, ...(user.role !== "cliente" ? officeTables : {}), ...(user.role === "admin" ? adminTables : {}) };
  const download = useMutation({
    mutationFn: async (table?: string) => {
      const filters = new URLSearchParams({ escopo: scope, incluir_pdfs: String(!table && includePdfs) });
      if (scope === "empresa" && selectedCompany) filters.set("empresa_id", String(selectedCompany.id));
      if (scope === "contrato" && selectedContract) filters.set("contrato_id", String(selectedContract.id));
      try {
        await downloadApi(`/exportacao${table ? `/${table}.csv` : ""}?${filters}`, table ? `klauz-${table}.csv` : "klauz-exportacao.zip");
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) throw new Error("Exportação indisponível para esta seleção. Confira o escopo ou tente novamente mais tarde.");
        throw error;
      }
    },
  });
  return <div className="grid extension-page">
    <SectionIntro label="Configurações" title="Exportar dados" detail="Baixe somente os dados que sua conta pode consultar." />
    <section className="card panel workspace-settings">
      <h2>Escopo da exportação</h2>
      <fieldset className="export-filters" disabled={download.isPending}>
        <legend className="sr-only">Escolher escopo e documentos</legend>
        <label>Escopo<select className="input" value={scope} onChange={(event) => { setScope(event.target.value as Scope); download.reset(); }}><option value="carteira">Minha carteira</option><option value="empresa">Empresa</option><option value="contrato">Contrato</option></select></label>
        {scope === "empresa" && <label>Empresa<select className="input" value={selectedCompany?.id || ""} onChange={(event) => setCompany(event.target.value)}><option value="">Selecione</option>{companies.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
        {scope === "contrato" && <label>Contrato<select className="input" value={selectedContract?.id || ""} onChange={(event) => setContract(event.target.value)}><option value="">Selecione</option>{contracts.map((item) => <option key={item.id} value={item.id}>{item.code} · {item.title || item.supplier}</option>)}</select></label>}
        <label className="batch-check"><input type="checkbox" checked={includePdfs} onChange={(event) => setIncludePdfs(event.target.checked)} /> Incluir PDFs no ZIP</label>
      </fieldset>
      {scope !== "carteira" && <LoadNotice loading={portfolio.isLoading} error={portfolio.error} />}
      <button className="btn btn-primary" disabled={!canDownload || download.isPending} onClick={() => download.mutate(undefined)}><FileArchive size={16} /> Baixar pacote ZIP</button>
      <p className="subtitle">Inclui dados estruturados, tabelas CSV e um manifesto de integridade dos arquivos.</p>
    </section>
    <section className="card panel workspace-settings"><h2>Tabelas disponíveis</h2><p className="subtitle">Baixe uma tabela por vez em CSV.</p>
      <ul className="export-tables">{Object.entries(tables).map(([key, name]) => <li key={key}><button className="btn btn-outline" disabled={!canDownload || download.isPending} onClick={() => download.mutate(key)}><FileSpreadsheet size={15} /> {name} · CSV</button></li>)}</ul>
    </section>
    {download.isPending && <p className="card panel" role="status">Preparando download…</p>}
    {download.isSuccess && <p className="card panel" role="status">Download iniciado.</p>}
    <LoadNotice error={download.error} />
  </div>;
}
