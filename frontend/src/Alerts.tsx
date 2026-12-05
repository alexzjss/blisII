import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { Link } from "react-router-dom";
import { api, moneyDate } from "./api";
import { LoadNotice, Overlay } from "./ExtensionUi";
import type { User } from "./extensionsApi";
import { ManualBadge, type DateOrigin } from "./ManualDates";

const categories = { aviso_nao_renovacao: "Aviso de não renovação", termino_vigencia: "Fim da vigência" };
const channels = { app: "No aplicativo", email_simulado: "E-mail simulado" };
type AlertItem = DateOrigin & { contract_id: number; code: string; company: string; categoria: keyof typeof categories; data_limite: string; dias_restantes: number };
type Config = { empresa_id: number | null; categorias: (keyof typeof categories)[]; canais: (keyof typeof channels)[]; antecedencias: number[]; ativo: boolean; origem: "sistema" | "usuario" | "empresa" };

export default function Alerts({ user }: { user: User }) {
  const [open, setOpen] = useState(false);
  const [settings, setSettings] = useState(false);
  const alerts = useQuery({ queryKey: ["alertas", user.id], queryFn: () => api<AlertItem[]>("/alertas"), retry: false });
  const count = alerts.data?.length || 0;
  return <>
    <button type="button" className="icon-btn alerts-bell" title="Alertas" aria-label={count ? `Abrir alertas (${count})` : "Abrir alertas"} aria-haspopup="dialog"
      onClick={() => { setOpen(true); setSettings(false); }}><Bell size={18} />{count > 0 && <span aria-hidden="true">{count > 99 ? "99+" : count}</span>}</button>
    {open && <Overlay title={settings ? "Configurar alertas" : "Alertas"} close={() => setOpen(false)} drawer>
      {settings ? <AlertSettings user={user} back={() => setSettings(false)} /> : <>
        <button type="button" className="btn btn-outline" onClick={() => setSettings(true)}>Configurar alertas</button>
        <LoadNotice loading={alerts.isLoading} error={alerts.error} />
        {alerts.data?.length === 0 && <p>Nenhum alerta no momento.</p>}
        <ul className="extension-list">{alerts.data?.map((item) => <li key={`${item.contract_id}:${item.categoria}`}><div>
          <Link to={`/contratos/${item.contract_id}`} onClick={() => setOpen(false)}>{item.code} · {categories[item.categoria]}</Link>
          <p>{item.company} · {moneyDate(item.data_limite)} · {item.dias_restantes < 0 ? `${-item.dias_restantes} dia(s) em atraso` : item.dias_restantes ? `${item.dias_restantes} dia(s) restante(s)` : "Vence hoje"}
            {item.origem === "manual" && <> <ManualBadge justification={item.justificativa} /></>}</p>
        </div></li>)}</ul>
      </>}
    </Overlay>}
  </>;
}

function AlertSettings({ user, back }: { user: User; back: () => void }) {
  const [company, setCompany] = useState("");
  const companies = useQuery({ queryKey: ["companies", "alertas", user.id], queryFn: () => api<{ id: number; name: string }[]>("/companies"), retry: false });
  const key = ["alertas", "config", user.id, company];
  const config = useQuery({ queryKey: key, queryFn: () => api<Config>(`/alertas/config${company ? `?empresa_id=${company}` : ""}`), retry: false });
  return <div className="grid">
    <button type="button" className="btn btn-outline" onClick={back}>Voltar aos alertas</button>
    <label className="field">Escopo<select className="input" value={company} onChange={(event) => setCompany(event.target.value)}><option value="">Padrão da minha conta</option>
      {companies.data?.map((row) => <option value={row.id} key={row.id}>{row.name}</option>)}</select></label>
    <LoadNotice loading={config.isLoading || companies.isLoading} error={config.error || companies.error} />
    {config.data && <SettingsForm key={company} config={config.data} queryKey={key} />}
  </div>;
}

function SettingsForm({ config, queryKey }: { config: Config; queryKey: readonly unknown[] }) {
  const cache = useQueryClient();
  const [validation, setValidation] = useState("");
  const save = useMutation({
    mutationFn: (body: Omit<Config, "origem">) => api<Config>("/alertas/config", { method: "PUT", body: JSON.stringify(body) }),
    onSuccess: (data) => {
      cache.setQueryData(queryKey, data);
      void cache.invalidateQueries({ queryKey: ["alertas"] });
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const parts = String(form.get("antecedencias")).split(",").map((value) => value.trim());
    const antecedencias = parts.map(Number);
    if (parts.length > 6 || parts.some((value) => !/^\d+$/.test(value)) || antecedencias.some((value) => value > 365) || new Set(antecedencias).size !== parts.length) {
      setValidation("Informe de 1 a 6 antecedências distintas, separadas por vírgulas, entre 0 e 365 dias.");
      return;
    }
    setValidation("");
    save.mutate({
      empresa_id: config.empresa_id, antecedencias, ativo: form.has("ativo"),
      categorias: form.getAll("categorias") as Config["categorias"], canais: form.getAll("canais") as Config["canais"],
    });
  }
  return <form className="grid" onSubmit={submit}>
    <p className="muted">Origem da configuração: {config.origem === "empresa" ? "Empresa" : config.origem === "usuario" ? "Sua conta" : "Padrão do sistema"}.</p>
    <label><input type="checkbox" name="ativo" defaultChecked={config.ativo} /> Ativar alertas</label>
    <label className="field">Antecedências em dias<input className="input" name="antecedencias" required defaultValue={config.antecedencias.join(", ")} /></label>
    <fieldset className="grid"><legend>Categorias</legend>{Object.entries(categories).map(([key, label]) => <label key={key}><input type="checkbox" name="categorias" value={key} defaultChecked={config.categorias.includes(key as keyof typeof categories)} /> {label}</label>)}</fieldset>
    <fieldset className="grid"><legend>Canais</legend>{Object.entries(channels).map(([key, label]) => <label key={key}><input type="checkbox" name="canais" value={key} defaultChecked={config.canais.includes(key as keyof typeof channels)} /> {label}</label>)}</fieldset>
    {validation && <p className="alert error" role="alert">{validation}</p>}
    <LoadNotice error={save.error} />
    <button className="btn btn-primary" disabled={save.isPending}>{save.isPending ? "Salvando…" : "Salvar configuração"}</button>
    {save.isSuccess && !validation && <p role="status">Configuração salva.</p>}
  </form>;
}
