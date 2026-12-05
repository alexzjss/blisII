import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import { LoadNotice, Overlay } from "./ExtensionUi";

type Company = { id: number; nome: string; cnpj: string; ativa: boolean; contratos: number; usuarios: number; advogados: number };
type Profile = "admin" | "advogado" | "cliente";
type Account = { id: number; nome: string; email: string; perfil: Profile; empresa_id: number | null; empresa: string | null; ativo: boolean };
type Assignment = { advogado_id: number; advogado: string; empresa_ids: number[] };
type Edit = { kind: "empresa"; row?: Company } | { kind: "usuário"; row?: Account } | { kind: "atribuição"; row: Assignment } | { kind: "senha"; row: Account };
const profiles: Record<Profile, string> = { admin: "Administrador", advogado: "Advogado", cliente: "Cliente" };

export default function AdminDirectory() {
  const cache = useQueryClient();
  const companies = useQuery({ queryKey: ["admin", "empresas"], queryFn: () => api<Company[]>("/admin/empresas"), retry: false });
  const accounts = useQuery({ queryKey: ["admin", "usuarios"], queryFn: () => api<Account[]>("/admin/usuarios"), retry: false });
  const assignments = useQuery({ queryKey: ["admin", "atribuicoes"], queryFn: () => api<Assignment[]>("/admin/atribuicoes"), retry: false });
  const [edit, setEdit] = useState<Edit>();
  const [notice, setNotice] = useState("");
  const [temporary, setTemporary] = useState<string>();
  const [copyStatus, setCopyStatus] = useState("");
  const rows = companies.data || [];
  function saved(password?: string) {
    setEdit(undefined);
    setNotice("Alteração salva.");
    setTemporary(password);
    setCopyStatus("");
    void cache.invalidateQueries({ predicate: (query) => ["admin", "companies", "contracts", "painel", "valor", "prazos", "alertas", "auditoria"].includes(String(query.queryKey[0])) });
  }
  return <>
    <p role="status" className="muted">{notice}</p>
    <section className="card panel">
      <div className="extension-section-head"><h2>Empresas</h2><button className="btn btn-primary" onClick={() => setEdit({ kind: "empresa" })}>Nova empresa</button></div>
      <LoadNotice loading={companies.isLoading} error={companies.error} />
      {companies.data?.length === 0 && <p>Nenhuma empresa cadastrada.</p>}
      <ul className="extension-list">{rows.map((row) => <li key={row.id}><div><strong>{row.nome}</strong><br />{row.cnpj} · {row.ativa ? "Ativa" : "Inativa"} · {row.contratos} contrato(s) · {row.usuarios} usuário(s)</div>
        <button className="btn btn-outline" aria-label={`Editar empresa ${row.nome}`} onClick={() => setEdit({ kind: "empresa", row })}>Editar</button></li>)}</ul>
    </section>
    <section className="card panel">
      <div className="extension-section-head"><h2>Usuários</h2><button className="btn btn-primary" onClick={() => setEdit({ kind: "usuário" })}>Novo usuário</button></div>
      <LoadNotice loading={accounts.isLoading} error={accounts.error} />
      {accounts.data?.length === 0 && <p>Nenhum usuário cadastrado.</p>}
      <ul className="extension-list">{accounts.data?.map((row) => <li key={row.id}><div><strong>{row.nome}</strong><br />{row.email} · {profiles[row.perfil]} · {row.ativo ? "Ativo" : "Inativo"}{row.empresa && ` · ${row.empresa}`}</div>
        <div className="status-group"><button className="btn btn-outline" aria-label={`Editar usuário ${row.nome}`} onClick={() => setEdit({ kind: "usuário", row })}>Editar</button>
          <button className="btn btn-outline" aria-label={`Redefinir senha de ${row.nome}`} onClick={() => setEdit({ kind: "senha", row })}>Redefinir senha</button></div></li>)}</ul>
    </section>
    <section className="card panel">
      <h2>Atribuições</h2><p className="subtitle">Defina as empresas que cada advogado pode acessar.</p>
      <LoadNotice loading={assignments.isLoading || companies.isLoading} error={assignments.error || companies.error} />
      {assignments.data?.length === 0 && <p>Nenhum advogado cadastrado.</p>}
      <ul className="extension-list">{assignments.data?.map((row) => <li key={row.advogado_id}><div><strong>{row.advogado}</strong><br />{row.empresa_ids.map((id) => rows.find((company) => company.id === id)?.nome).filter(Boolean).join(", ") || "Nenhuma empresa atribuída"}</div>
        <button className="btn btn-outline" disabled={!companies.data} onClick={() => setEdit({ kind: "atribuição", row })} aria-label={`Editar atribuições de ${row.advogado}`}>Editar atribuições</button></li>)}</ul>
    </section>
    {edit && <DirectoryEditor edit={edit} companies={rows} close={() => setEdit(undefined)} saved={saved} />}
    {temporary && <Overlay title="Senha temporária" close={() => setTemporary(undefined)}>
      <p>Copie a senha agora. Ela não será mostrada novamente depois de fechar.</p>
      <label className="field">Senha temporária<input className="input" data-dialog-focus readOnly autoComplete="off" value={temporary} onFocus={(event) => event.currentTarget.select()} /></label>
      <button className="btn btn-primary" onClick={async () => {
        try { await navigator.clipboard.writeText(temporary); setCopyStatus("Senha copiada."); }
        catch { setCopyStatus("Não foi possível copiar automaticamente. Selecione e copie a senha."); }
      }}>Copiar senha</button><p role="status">{copyStatus}</p>
    </Overlay>}
  </>;
}

function DirectoryEditor({ edit, companies, close, saved }: { edit: Edit; companies: Company[]; close: () => void; saved: (password?: string) => void }) {
  const [profile, setProfile] = useState<Profile>(edit.kind === "usuário" ? edit.row?.perfil || "cliente" : "cliente");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<Error>();
  const row = edit.row;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const send = <T,>(path: string, method: string, body?: object) => api<T>(`/admin/${path}`, { method, body: body && JSON.stringify(body) });
    setPending(true);
    setError(undefined);
    try {
      if (edit.kind === "empresa") {
        await send(edit.row ? `empresas/${edit.row.id}` : "empresas", edit.row ? "PATCH" : "POST", {
          nome: String(form.get("nome")).trim(), cnpj: String(form.get("cnpj")).trim(),
          ...(edit.row ? { ativa: form.has("ativo") } : {}),
        });
      } else if (edit.kind === "atribuição") {
        await send(`atribuicoes/${edit.row.advogado_id}`, "PUT", { empresa_ids: form.getAll("empresas").map(Number) });
      } else if (edit.kind === "senha") {
        const response = await send<{ senha_temporaria: string }>(`usuarios/${edit.row.id}/redefinir-senha`, "POST");
        saved(response.senha_temporaria);
        return;
      } else {
        const response = await send<{ senha_temporaria?: string }>(edit.row ? `usuarios/${edit.row.id}` : "usuarios", edit.row ? "PATCH" : "POST", {
          nome: String(form.get("nome")).trim(), perfil: profile,
          ...(profile === "cliente" ? { empresa_id: Number(form.get("empresa")) } : {}),
          ...(edit.row ? { ativo: form.has("ativo") } : { email: String(form.get("email")).trim() }),
        });
        saved(response.senha_temporaria);
        return;
      }
      saved();
    } catch (reason) {
      setError(reason as Error);
    } finally {
      setPending(false);
    }
  }
  const title = edit.kind === "senha" ? "Redefinir senha" : edit.kind === "atribuição" ? `Atribuições de ${edit.row.advogado}` : `${row ? "Editar" : "Cadastrar"} ${edit.kind}`;
  return <Overlay title={title} close={() => { if (!pending) close(); }}>
    <form className="grid" onSubmit={submit}>
      <LoadNotice error={error} />
      {(edit.kind === "empresa" || edit.kind === "usuário") && <label className="field">Nome<input className="input" name="nome" defaultValue={edit.row?.nome} data-dialog-focus required /></label>}
      {edit.kind === "empresa" && <label className="field">CNPJ<input className="input" name="cnpj" defaultValue={edit.row?.cnpj} inputMode="numeric" required /></label>}
      {edit.kind === "usuário" && <>
        {!edit.row && <label className="field">E-mail<input className="input" type="email" name="email" required /></label>}
        <label className="field">Perfil<select className="input" value={profile} onChange={(event) => setProfile(event.target.value as Profile)}>{Object.entries(profiles).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        {profile === "cliente" && <label className="field">Empresa<select className="input" name="empresa" required defaultValue={edit.row?.empresa_id ?? ""}><option value="">Selecione uma empresa</option>{companies.map((company) => <option key={company.id} value={company.id}>{company.nome}{!company.ativa ? " (inativa)" : ""}</option>)}</select></label>}
      </>}
      {((edit.kind === "empresa" && edit.row) || (edit.kind === "usuário" && edit.row)) && <label><input type="checkbox" name="ativo" defaultChecked={edit.kind === "empresa" ? edit.row?.ativa : edit.row?.ativo} /> {edit.kind === "empresa" ? "Empresa ativa" : "Usuário ativo"}</label>}
      {edit.kind === "atribuição" && <fieldset className="grid"><legend>Empresas atribuídas</legend>{companies.map((company) => <label key={company.id}><input type="checkbox" name="empresas" value={company.id} defaultChecked={edit.row.empresa_ids.includes(company.id)} /> {company.nome}{!company.ativa ? " (inativa)" : ""}</label>)}</fieldset>}
      {edit.kind === "senha" && <p>Gerar uma nova senha temporária para <strong>{edit.row.nome}</strong>? As sessões atuais desse usuário serão encerradas.</p>}
      <div className="status-group"><button type="button" className="btn btn-outline" disabled={pending} onClick={close}>Cancelar</button>
        <button className="btn btn-primary" disabled={pending}>{pending ? "Salvando…" : edit.kind === "senha" ? "Gerar senha temporária" : "Salvar"}</button></div>
    </form>
  </Overlay>;
}
