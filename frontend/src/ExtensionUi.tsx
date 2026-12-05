import { ReactNode, useEffect, useRef } from "react";
import { X } from "lucide-react";
import { Verification } from "./extensionsApi";

export function SectionIntro({ label, title, detail, action }: { label: string; title: string; detail: string; action?: ReactNode }) {
  return <div className="page-intro workspace-page-banner"><div><span className="eyebrow">{label}</span><h1>{title}</h1><p className="subtitle">{detail}</p></div>{action}</div>;
}

export function LoadNotice({ loading, error }: { loading?: boolean; error?: Error | null }) {
  return error ? <div className="alert error" role="alert">{error.message}</div>
    : loading ? <div className="extension-empty" role="status">Carregando informações…</div> : null;
}

export function Overlay({ title, close, children, drawer = false, className = "" }: { title: string; close: () => void; children: ReactNode; drawer?: boolean; className?: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current;
    node?.showModal();
    node?.querySelector<HTMLElement>("[data-dialog-focus]")?.focus();
    return () => node?.close();
  }, []);
  return <dialog ref={dialog} className={`extension-dialog ${drawer ? "extension-drawer" : ""} ${className}`} aria-label={title} onCancel={(e) => { e.preventDefault(); close(); }}>
    <div className="extension-dialog-header"><h2>{title}</h2><button className="icon-btn" aria-label="Fechar" onClick={close}><X size={18} /></button></div>
    <div className="extension-dialog-body">{children}</div>
  </dialog>;
}

export function VerificationBadge({ verification }: { verification?: Verification | null }) {
  if (!verification) return null;
  const verified = verification.status === "verificada";
  return <span className={`badge ${verified ? "badge-green" : "badge-amber"}`}>{verified ? "Resposta verificada" : "Verificação parcial"}</span>;
}

export function annotateAnswer(answer: string, verification?: Verification | null) {
  const ranges = (verification?.frases_sem_fonte || []).flatMap(({ texto, motivo }) => {
    if (!texto) return [];
    const matches: { start: number; end: number; motivo: string }[] = [];
    for (let start = answer.indexOf(texto); start !== -1; start = answer.indexOf(texto, start + texto.length)) {
      matches.push({ start, end: start + texto.length, motivo });
    }
    return matches;
  }).sort((a, b) => a.start - b.start || b.end - a.end);
  let cursor = 0;
  const parts: { text: string; motivo?: string }[] = [];
  for (const { start, end, motivo } of ranges) {
    if (start < cursor) continue;
    if (start > cursor) parts.push({ text: answer.slice(cursor, start) });
    parts.push({ text: answer.slice(start, end), motivo });
    cursor = end;
  }
  if (cursor < answer.length) parts.push({ text: answer.slice(cursor) });
  return parts;
}

export const localTime = (value?: string | null) => value
  ? new Date(value).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
export const seconds = (value?: number | null) => value == null ? "—" : `${value.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s`;
export const readable = (value: unknown): string => value == null ? "—"
  : typeof value === "string" ? value : typeof value === "boolean" ? (value ? "Sim" : "Não") : JSON.stringify(value, null, 2);
