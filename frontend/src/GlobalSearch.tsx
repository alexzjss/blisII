import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, FileSearch, FileText, MessageSquareText, Search } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "./api";
import { LoadNotice, Overlay } from "./ExtensionUi";

type Results = {
  contratos: { id: number; codigo: string; titulo: string; fornecedor: string; empresa: string }[];
  trechos: { evidence_id: string | null; contrato_id: number; codigo: string; documento: string | null; pagina: number | null; clausula: string | null; trecho: string | null; situacao: string | null }[];
  duvidas: { id: number; contrato_id: number | null; codigo: string | null; pergunta: string; status: string }[];
};

function excerptLink(row: Results["trechos"][number]) {
  const params = new URLSearchParams({ tab: "documentos" });
  const documentId = /^(\d+):/.exec(row.evidence_id || "")?.[1];
  if (documentId) params.set("documento", documentId);
  if (row.pagina != null) params.set("pagina", String(row.pagina));
  return `/contratos/${row.contrato_id}?${params}`;
}

export default function GlobalSearch({ userId }: { userId: number }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [term, setTerm] = useState("");
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const location = useLocation();
  const trimmed = query.trim();
  const results = useQuery({
    queryKey: ["global-search", userId, term],
    queryFn: ({ signal }) => api<Results>(`/busca?${new URLSearchParams({ q: term, limite: "8" })}`, { signal }),
    enabled: open && term.length >= 2, retry: false,
  });
  useEffect(() => {
    const timer = window.setTimeout(() => setTerm(trimmed), 220);
    return () => window.clearTimeout(timer);
  }, [trimmed]);
  useEffect(() => setOpen(false), [location.key]);
  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.key.toLowerCase() !== "k") return;
      if (document.querySelector("dialog[open]:not(.global-search-dialog)")) return;
      event.preventDefault(); setOpen((value) => !value);
    };
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  const data = term === trimmed ? results.data : undefined;
  const groups = data ? [
    { title: "Contratos", icon: FileText, items: data.contratos.map((row) => ({ title: [row.codigo, row.titulo || row.fornecedor].filter(Boolean).join(" · "), detail: [row.empresa, row.fornecedor].filter(Boolean).join(" · "), to: `/contratos/${row.id}` })) },
    { title: "Trechos e evidências", icon: FileSearch, items: data.trechos.map((row) => ({ title: [row.codigo, row.documento, row.pagina && `p. ${row.pagina}`, row.clausula].filter(Boolean).join(" · "), detail: row.trecho || "", to: excerptLink(row) })) },
    { title: "Dúvidas", icon: MessageSquareText, items: data.duvidas.map((row) => ({ title: row.pergunta, detail: [row.codigo, row.status === "respondida" ? "Respondida" : "Aberta"].filter(Boolean).join(" · "), to: `/duvidas?id=${row.id}` })) },
  ] : [];
  const items = groups.flatMap((group) => group.items);
  function choose(index: number) {
    if (!items[index]) return;
    setOpen(false); navigate(items[index].to);
  }
  let offset = 0;
  return <>
    <button className="icon-btn global-search-trigger" type="button" onClick={() => setOpen(true)} title="Buscar no Klauz (Ctrl/⌘+K)" aria-label="Buscar no Klauz" aria-keyshortcuts="Control+K Meta+K" aria-haspopup="dialog"><Search size={17} /><span>Buscar</span><kbd>Ctrl K</kbd></button>
    {open && <Overlay title="Buscar no Klauz" close={() => setOpen(false)} className="global-search-dialog">
      <label className="sr-only" htmlFor="workspace-search">Buscar contratos, trechos e dúvidas</label>
      <input data-dialog-focus id="workspace-search" className="input" type="search" role="combobox" aria-autocomplete="list" aria-expanded={items.length > 0} aria-controls="workspace-search-results"
        aria-activedescendant={items.length ? `workspace-result-${active}` : undefined} value={query}
        placeholder="Código, fornecedor, cláusula ou pergunta"
        onChange={(event) => { setQuery(event.target.value); setActive(0); }}
        onKeyDown={(event) => {
          if (!items.length) return;
          if (event.key === "Enter") { event.preventDefault(); choose(active); }
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            const next = (active + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
            setActive(next); document.getElementById(`workspace-result-${next}`)?.scrollIntoView({ block: "nearest" });
          }
        }} />
      <p className="doc-subtitle">Use ↑ e ↓ para navegar, Enter para abrir e Esc para fechar.</p>
      <LoadNotice loading={trimmed.length >= 2 && (term !== trimmed || results.isFetching)} error={term === trimmed ? results.error : null} />
      {trimmed.length < 2 && <p className="muted" role="status">Digite pelo menos dois caracteres.</p>}
      {data && <p className="sr-only" role="status">{items.length} resultados</p>}
      {data && !items.length && <p className="muted">Nenhum resultado encontrado.</p>}
      <div id="workspace-search-results" className="global-search-results" role="listbox" aria-label="Resultados">
        {groups.filter((group) => group.items.length).map(({ title, icon: Icon, items: rows }) => <div key={title} role="group" aria-label={title}>
          <h3 aria-hidden="true">{title}</h3>{rows.map(({ title: label, detail }, index) => {
            const current = offset++;
            return <div className="global-result" key={index} id={`workspace-result-${current}`} role="option" aria-selected={active === current}
              onPointerDown={(event) => { if (event.pointerType === "mouse") event.preventDefault(); }} onClick={() => choose(current)}>
              <Icon size={17} aria-hidden="true" /><span><strong>{label}</strong>{detail && <small>{detail}</small>}</span><ArrowRight size={15} aria-hidden="true" />
            </div>;
          })}
        </div>)}
      </div>
    </Overlay>}
  </>;
}
