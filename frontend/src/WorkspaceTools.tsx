import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { CalendarDays, Copy, KeyRound } from "lucide-react";
import { api, downloadApi } from "./api";
import { LoadNotice, Overlay } from "./ExtensionUi";

export function CalendarExport({ contractId, code }: { contractId?: number; code?: string }) {
  const download = useMutation({ mutationFn: () => downloadApi(
    contractId ? `/contracts/${contractId}/prazos.ics` : "/prazos.ics?horizonte=365",
    code ? `klauz-prazos-${code}.ics` : "klauz-prazos.ics",
  ) });
  return <div><button className="btn btn-outline" disabled={download.isPending} onClick={() => download.mutate()}><CalendarDays size={15} /> {download.isPending ? "Exportando…" : "Exportar calendário"}</button><LoadNotice error={download.error} /></div>;
}

type Token = { token: string; expires_in: number; scope: string; url: "/mcp" };
export function McpPanel() {
  const [open, setOpen] = useState(false);
  const [result, setResult] = useState<Token | null>(null);
  const [copied, setCopied] = useState("");
  const issue = useMutation({
    mutationFn: () => api<Token>("/mcp/token", { method: "POST" }),
    onSuccess: (data) => { setResult(data); setOpen(true); },
  });
  const url = new URL(result?.url || "/mcp", window.location.origin).href;
  const config = JSON.stringify({ mcpServers: { klauz: { url, headers: { Authorization: `Bearer ${result?.token || "<token>"}` } } } }, null, 2);
  function close() { setOpen(false); setResult(null); setCopied(""); issue.reset(); }
  async function copy(text: string, label: string) {
    try { await navigator.clipboard.writeText(text); setCopied(`${label} copiado.`); }
    catch { setCopied("Não foi possível copiar automaticamente. Selecione e copie o texto."); }
  }
  return <section className="card panel workspace-settings">
    <div className="admin-reset-heading"><span className="kpi-icon"><KeyRound size={18} /></span><div><h2>Conectar IA externa (MCP)</h2><p className="subtitle">A conexão mantém as permissões da sua conta.</p></div></div>
    <p><strong>Endereço:</strong> <code>{url}</code></p>
    <button className="btn btn-primary" disabled={issue.isPending} onClick={() => issue.mutate()}>{issue.isPending ? "Gerando…" : "Gerar token de acesso"}</button>
    <LoadNotice error={issue.error} />
    {open && result && <Overlay title="Conectar IA externa (MCP)" close={close}>
      <p>Copie agora. O token não será exibido novamente ao fechar. Não o compartilhe.</p>
      <p className="muted">Escopo: {result.scope} · Expira em {new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 }).format(result.expires_in / 3600)} h.</p>
      <label className="field">Token de acesso<textarea className="input" readOnly rows={3} value={result.token} /></label>
      <button className="btn btn-outline" onClick={() => void copy(result.token, "Token")}><Copy size={14} /> Copiar token</button>
      <label className="field">Configuração do Claude Desktop<textarea className="input" readOnly rows={9} value={config} /></label>
      <button className="btn btn-outline" onClick={() => void copy(config, "JSON")}><Copy size={14} /> Copiar JSON</button>
      <p role="status">{copied}</p>
    </Overlay>}
  </section>;
}
