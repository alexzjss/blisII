import { ShieldAlert } from "lucide-react";
import { isMocked } from "./extensionsApi";

export type Termination = { prazo_cura_dias?: number | null; aviso_rescisao_dias?: number | null; unidade?: "corridos" | "uteis" | null; multa?: string | null; resumo?: string };
export type Liability = { tipo?: "teto" | "sem_limite" | "nao_localizado"; base?: string | null; valor?: number | null; resumo?: string };

const unitName = { corridos: ["corrido", "corridos"], uteis: ["útil", "úteis"] };
const duration = (days?: number | null, unit?: Termination["unidade"]) => days == null ? null
  : `${days} ${days === 1 ? "dia" : "dias"}${unit && unitName[unit] ? ` ${unitName[unit][days === 1 ? 0 : 1]}` : ""}`;
const liabilityType = { teto: "Teto de responsabilidade", sem_limite: "Sem limite", nao_localizado: "Não localizado" };
const numberLabel = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });

export function legalRuleValue(category: string, value: unknown, code: string) {
  if (isMocked("regras") && code === "CT-AUR-001" && value) {
    if (category === "rescisao") return { prazo_cura_dias: 15, aviso_rescisao_dias: null, unidade: "corridos", multa: null, ...(value as Termination) };
    if (category === "limitacao_responsabilidade") return { tipo: "teto", base: "valor pago nos últimos 12 meses", valor: null, ...(value as Liability) };
  }
  return value;
}

export function LegalRuleFields({ category, value }: { category: string; value: unknown }) {
  if (!value) return null;
  const entries: [string, string | null | undefined][] = [];
  if (category === "rescisao") {
    const term = value as Termination;
    entries.push(["Prazo de cura", duration(term.prazo_cura_dias, term.unidade)], ["Aviso de rescisão", duration(term.aviso_rescisao_dias, term.unidade)], ["Multa", term.multa]);
  } else if (category === "limitacao_responsabilidade") {
    const liability = value as Liability;
    entries.push(["Tipo", liability.tipo && liabilityType[liability.tipo]], ["Base", liability.base], ["Valor", liability.valor != null ? numberLabel.format(liability.valor) : null]);
  }
  if (!entries.some(([, field]) => field != null && field !== "")) return null;
  return <dl className="legal-fields">{entries.map(([name, field]) => <div key={name}><dt>{name}</dt><dd>{field || "Não informado"}</dd></div>)}</dl>;
}

export function SecurityBadge({ warning }: { warning?: string | null }) {
  return warning ? <span className="badge badge-red" title={warning}><ShieldAlert size={13} /> Possível instrução maliciosa</span> : null;
}

export function findingWarning(finding: { alerta_seguranca?: string | null; gap_reason?: string | null; evidence?: { document_id: number }[] }, documents: { id: number; alerta_seguranca?: string | null }[]) {
  return finding.alerta_seguranca || (/possível instrução maliciosa/i.test(finding.gap_reason || "") ? finding.gap_reason : undefined)
    || documents.find((doc) => doc.alerta_seguranca && finding.evidence?.some((item) => String(item.document_id) === String(doc.id)))?.alerta_seguranca;
}

export function SecurityPreview({ finding = false }: { finding?: boolean }) {
  return <article className="extension-box extension-section-head"><div><strong>{finding ? "Aviso para não renovar · revisão necessária" : "alfa-aditivo-injecao.pdf"}</strong><p className="muted">{finding ? "Achado de demonstração apoiado no documento sinalizado." : "Aditivo de demonstração · documento não publicado"}</p></div><SecurityBadge warning="Possível instrução maliciosa no documento" /></article>;
}
