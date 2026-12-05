import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { UploadCloud } from "lucide-react";
import { Link } from "react-router-dom";
import { api, ApiError } from "./api";
import { SectionIntro } from "./ExtensionUi";
import type { User } from "./extensionsApi";
import { useWorkspacePortfolio } from "./PortfolioData";

type Kind = "contrato" | "aditivo" | "minuta";
export type Preview = {
  arquivo: string; sha256: string | null; paginas: number; ocr: boolean; alerta_seguranca: unknown;
  sugestao: { tipo: Kind | null; formalizado: boolean | null; vigencia_inicio: string | null; titulo: string | null; fornecedor: string | null };
  evidencias: Record<string, { pagina: number; trecho: string } | null>;
  contrato_sugerido: { id: number; codigo: string; empresa: string; confianca: string; motivo: string } | null;
  novo_contrato: boolean; campos_pendentes: { campo: string; motivo?: string }[]; erro: string | null;
};
type Draft = { item: Preview; destination: string; company: string; title: string; supplier: string; kind: Kind; formal: boolean; date: string; visibility: "interno" | "compartilhado"; include: boolean };
type Confirmed = { sha256: string; document_id: number; contrato_id: number; status: string };
const labels: Record<string, string> = { tipo: "Tipo", formalizado: "Formalização", vigencia_inicio: "Início da vigência", titulo: "Título", fornecedor: "Fornecedor", codigo_referenciado: "Código referenciado" };
type Entry = { isFile: boolean; isDirectory: boolean; file(ok: (file: File) => void, fail: () => void): void; createReader(): { readEntries(ok: (entries: Entry[]) => void, fail: () => void): void } };
async function readEntry(entry: Entry): Promise<File[]> {
  if (entry.isFile) return new Promise((resolve, reject) => entry.file((file) => resolve([file]), reject));
  if (!entry.isDirectory) return [];
  const reader = entry.createReader();
  const entries: Entry[] = [];
  for (;;) {
    const page = await new Promise<Entry[]>((resolve, reject) => reader.readEntries(resolve, reject));
    if (!page.length) break;
    entries.push(...page);
  }
  return (await Promise.all(entries.map(readEntry))).flat();
}

export default function BatchUpload({ user, tourPreviews }: { user: User; tourPreviews?: Preview[] }) {
  const portfolio = useWorkspacePortfolio(user);
  const client = useQueryClient();
  const folder = useRef<HTMLInputElement | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [selectionError, setSelectionError] = useState("");
  const [readingFolder, setReadingFolder] = useState(false);
  const classify = useMutation({
    mutationFn: () => {
      const form = new FormData();
      files.forEach((file) => form.append("files", file));
      return api<Preview[]>("/documents/classificar", { method: "POST", body: form });
    },
    onSuccess: (items) => setDrafts(makeDrafts(items)),
  });
  function makeDrafts(items: Preview[]): Draft[] {
    return items.map((item) => ({
      item, destination: String(item.contrato_sugerido?.id ?? (item.novo_contrato ? "new" : "")),
      company: portfolio.data?.companies.length === 1 ? String(portfolio.data.companies[0].id) : "",
      title: item.sugestao.titulo || "", supplier: item.sugestao.fornecedor || "", kind: item.sugestao.tipo || "contrato",
      formal: item.sugestao.formalizado === true, date: item.sugestao.vigencia_inicio || "", visibility: "interno", include: Boolean(item.sha256 && !item.erro),
    }));
  }
  const visibleDrafts = tourPreviews ? makeDrafts(tourPreviews) : drafts;
  const confirm = useMutation({
    mutationFn: () => api<Confirmed[]>("/documents/confirmar", { method: "POST", body: JSON.stringify({
      itens: drafts.filter(({ include }) => include).map(({ item, destination, company, title, supplier, kind, formal, date, visibility }) => ({
        sha256: item.sha256, arquivo: item.arquivo,
        ...(destination === "new" ? { novo_contrato: { company_id: Number(company), title: title.trim() || null, supplier: supplier.trim() || null } } : { contrato_id: Number(destination) }),
        tipo: kind, formalizado: formal, vigencia_inicio: date || null, visibilidade: visibility,
      })),
    }) }),
    onSuccess: () => {
      setDrafts([]); setFiles([]);
      for (const key of ["contracts", "contract", "painel", "valor", "prazos", "linha-do-tempo", "comparacao", "auditoria"]) void client.invalidateQueries({ queryKey: [key] });
    },
  });
  const busy = readingFolder || classify.isPending || confirm.isPending;
  function select(items: File[]) {
    classify.reset(); confirm.reset(); setDrafts([]); setFiles([]);
    const pdfs = items.filter((file) => /\.pdf$/i.test(file.name));
    if (!pdfs.length || pdfs.length > 20) { setSelectionError("Selecione de 1 a 20 PDFs por lote."); return; }
    setFiles(pdfs); setSelectionError(pdfs.length < items.length ? "Arquivos que não são PDF foram ignorados." : "");
  }
  const update = (index: number, next: Partial<Draft>) => setDrafts((rows) => rows.map((row, i) => i === index ? { ...row, ...next } : row));
  const error = confirm.error;
  const expired = error instanceof ApiError && error.status === 404;
  const ambiguous = error instanceof ApiError && error.status === 409;
  const selected = drafts.filter(({ include }) => include);
  return <div className="grid extension-page">
    <SectionIntro label="Fontes e evidências" title="Envio em lote" detail="Classifique até 20 PDFs, confira as sugestões e confirme quais documentos devem ser enviados." />
    <section className="card panel batch-drop" onDragOver={(event) => event.preventDefault()} onDrop={async (event) => {
      event.preventDefault(); if (busy) return;
      const dropped = Array.from(event.dataTransfer.files);
      const entries = Array.from(event.dataTransfer.items).flatMap((item) => {
        const entry = item.webkitGetAsEntry?.(); return entry ? [entry as unknown as Entry] : [];
      });
      setReadingFolder(true);
      try { select(entries.length ? (await Promise.all(entries.map(readEntry))).flat() : dropped); }
      catch { setSelectionError("Não foi possível ler a pasta. Selecione os PDFs manualmente."); }
      finally { setReadingFolder(false); }
    }}>
      <UploadCloud size={30} aria-hidden="true" /><h2>Arraste PDFs ou uma pasta</h2><p className="subtitle">Nenhum documento é salvo na carteira antes da confirmação.</p>
      <div className="batch-actions"><label className="btn btn-outline file-picker">Selecionar PDFs<input type="file" accept=".pdf,application/pdf" multiple disabled={busy} onChange={(e) => { select(Array.from(e.currentTarget.files || [])); e.currentTarget.value = ""; }} /></label>
        <button type="button" className="btn btn-outline" disabled={busy} onClick={() => folder.current?.click()}>Selecionar pasta</button>
        <input ref={(node) => { folder.current = node; node?.setAttribute("webkitdirectory", ""); }} type="file" hidden multiple onChange={(e) => { select(Array.from(e.currentTarget.files || [])); e.currentTarget.value = ""; }} />
        <button type="button" className="btn btn-primary" disabled={busy || !files.length} onClick={() => { confirm.reset(); classify.mutate(); }}>{classify.isPending ? "Classificando…" : expired ? "Classificar novamente" : "Classificar PDFs"}</button>
      </div>
      {files.length > 0 && <p role="status">{files.length} {files.length === 1 ? "PDF selecionado" : "PDFs selecionados"}</p>}
      {selectionError && <p role="status">{selectionError}</p>}
      {classify.error && <p className="alert error" role="alert">{classify.error.message}</p>}
    </section>
    {visibleDrafts.length > 0 && <form className="card panel" onSubmit={(event) => { event.preventDefault(); if (!tourPreviews) confirm.mutate(); }}>
      <h2>Conferir sugestões</h2>
      <div className="table-wrap" role="region" aria-label="Sugestões por documento" tabIndex={0}><table className="batch-table"><thead><tr><th>Documento</th><th>Destino</th><th>Classificação e vigência</th><th>Evidências da sugestão</th></tr></thead>
        <tbody>{visibleDrafts.map((row, i) => <tr key={i}>
          <td><strong>{row.item.arquivo}</strong>{row.item.erro ? <p className="alert error">{row.item.erro}</p> : <>
            <p>{row.item.paginas} páginas</p>{row.item.ocr && <span className="badge badge-amber">OCR — conferir com original</span>}
            {Boolean(row.item.alerta_seguranca) && <span className="badge badge-red">Possível instrução maliciosa</span>}
            <label className="batch-check"><input type="checkbox" checked={row.include} disabled={busy || Boolean(tourPreviews)} onChange={(e) => update(i, { include: e.target.checked })} /> Confirmar este PDF</label>
          </>}</td>
          <td data-label="Destino">{!row.item.erro && <fieldset disabled={!row.include || busy || Boolean(tourPreviews)}><label>Contrato<select className="input" required value={row.destination} onChange={(e) => update(i, { destination: e.target.value })}><option value="">Selecionar</option><option value="new">Novo contrato</option>{portfolio.data?.rows.map((contract) => <option key={contract.id} value={contract.id}>{contract.code} · {contract.supplier}</option>)}</select></label>
            {row.item.contrato_sugerido && <small>Sugestão: {row.item.contrato_sugerido.codigo} · confiança {row.item.contrato_sugerido.confianca}. {row.item.contrato_sugerido.motivo}</small>}
            {row.destination === "new" && <><label>Empresa<select className="input" required value={row.company} onChange={(e) => update(i, { company: e.target.value })}><option value="">Selecionar</option>{portfolio.data?.companies.map((company) => <option key={company.id} value={company.id}>{company.name}</option>)}</select></label>
              <label>Título<input className="input" value={row.title} onChange={(e) => update(i, { title: e.target.value })} /></label><label>Fornecedor<input className="input" value={row.supplier} onChange={(e) => update(i, { supplier: e.target.value })} /></label></>}
          </fieldset>}</td>
          <td data-label="Classificação e vigência">{!row.item.erro && <fieldset disabled={!row.include || busy || Boolean(tourPreviews)}><label>Tipo<select className="input" value={row.kind} onChange={(e) => update(i, { kind: e.target.value as Kind, ...(e.target.value === "minuta" ? { formal: false } : {}) })}><option value="contrato">Contrato</option><option value="aditivo">Aditivo</option><option value="minuta">Minuta</option></select></label>
            <label className="batch-check"><input type="checkbox" checked={row.formal} disabled={row.kind === "minuta"} onChange={(e) => update(i, { formal: e.target.checked })} /> Formalizado</label>
            <label>Início da vigência<input className="input" type="date" value={row.date} onChange={(e) => update(i, { date: e.target.value })} /></label>
            <label>Visibilidade<select className="input" value={row.visibility} onChange={(e) => update(i, { visibility: e.target.value as Draft["visibility"] })}><option value="interno">Interno</option><option value="compartilhado">Compartilhado</option></select></label>
          </fieldset>}</td>
          <td data-label="Evidências da sugestão">{Object.entries(row.item.evidencias).map(([key, evidence]) => evidence && <details key={key}><summary>{labels[key] || key} · p. {evidence.pagina}</summary><blockquote className="evidence-quote">{evidence.trecho}</blockquote></details>)}
            {row.item.campos_pendentes.length > 0 && <details><summary>Campos a conferir ({row.item.campos_pendentes.length})</summary><ul>{row.item.campos_pendentes.map(({ campo, motivo }) => <li key={campo}>{labels[campo] || campo}{motivo && `: ${motivo}`}</li>)}</ul></details>}</td>
        </tr>)}</tbody></table></div>
      {portfolio.error && <p role="alert">{portfolio.error.message}</p>}
      {error && <p className="alert error" role="alert">{expired ? "A classificação expirou ou o destino não está mais disponível. Classifique novamente antes de confirmar." : ambiguous ? "Há PDFs idênticos com nomes ambíguos. Renomeie os arquivos e classifique o lote novamente." : error.message}</p>}
      <button className="btn btn-primary batch-confirm" disabled={busy || !selected.length || expired || ambiguous} type="submit">{confirm.isPending ? "Confirmando…" : `Confirmar envio (${selected.length})`}</button>
    </form>}
    {confirm.data && <section className="card panel" role="status"><h2>Envio confirmado</h2><p>{confirm.data.length} documentos encaminhados para processamento.</p>
      {confirm.data.map((item) => <p key={item.document_id}><Link className="contract-link" to={`/contratos/${item.contrato_id}?tab=documentos`}>Acompanhar documento {item.document_id}</Link></p>)}</section>}
  </div>;
}
