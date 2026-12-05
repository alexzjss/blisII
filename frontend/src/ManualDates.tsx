import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, moneyDate } from "./api";
import { LoadNotice, Overlay } from "./ExtensionUi";

const fields = { inicio_vigencia: "Início da vigência", termino_vigencia: "Fim da vigência", data_limite_aviso: "Data-limite do aviso" };
type Field = keyof typeof fields;
type ManualDate = { id: number; campo: Field; valor: string; justificativa: string; autor: string; revogado_em: string | null };
export type DateOrigin = { origem?: "manual" | "calculada"; justificativa?: string };
export type NoticeAdjustment = { valor: string; justificativa: string };

export function ManualBadge({ justification }: { justification?: string }) {
  return <span className="badge badge-amber" title={justification || undefined} aria-label={justification ? `Data manual. Justificativa: ${justification}` : undefined}>Data manual</span>;
}

export function useManualDates(id: number, enabled = true) {
  return useQuery({
    queryKey: ["datas-manuais", id],
    queryFn: () => api<ManualDate[]>(`/contracts/${id}/datas-manuais`),
    enabled, retry: false,
  });
}

export function ManualDates({ id, changed }: { id: number; changed: () => void }) {
  const [open, setOpen] = useState(false);
  const [remove, setRemove] = useState<ManualDate>();
  const [validation, setValidation] = useState("");
  const data = useManualDates(id, open);
  const active = data.data?.filter((row) => !row.revogado_em) || [];
  const save = useMutation({
    mutationFn: (body: { campo: string; valor: string; justificativa: string }) =>
      api(`/contracts/${id}/datas-manuais`, { method: "POST", body: JSON.stringify(body) }),
    onSuccess: changed,
  });
  const revoke = useMutation({
    mutationFn: (row: ManualDate) => api(`/datas-manuais/${row.id}`, { method: "DELETE" }),
    onSuccess: () => { setRemove(undefined); changed(); },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const justificativa = String(values.get("justificativa")).trim();
    if (justificativa.length < 10) { setValidation("Informe uma justificativa com pelo menos 10 caracteres."); return; }
    setValidation("");
    save.mutate({ campo: String(values.get("campo")), valor: String(values.get("valor")), justificativa }, { onSuccess: () => form.reset() });
  }
  const pending = save.isPending || revoke.isPending;
  return <>
    <button type="button" className="btn btn-outline" onClick={() => { setOpen(true); setValidation(""); save.reset(); revoke.reset(); }}>Datas manuais</button>
    {open && <Overlay title="Datas manuais" close={() => { if (!pending) { setOpen(false); setRemove(undefined); } }}>
      {remove ? <>
        <p>Remover a data manual de <strong>{fields[remove.campo]}</strong> e voltar à data anterior ou calculada?</p>
        <LoadNotice error={revoke.error} />
        <div className="status-group"><button className="btn btn-outline" disabled={pending} onClick={() => setRemove(undefined)}>Cancelar remoção</button><button className="btn btn-danger" disabled={pending} onClick={() => revoke.mutate(remove)}>Confirmar remoção</button></div>
      </> : <>
        <LoadNotice loading={data.isLoading} error={data.error || save.error} />
        {active.length ? <ul className="extension-list">{active.map((row) => <li key={row.id}><div><strong>{fields[row.campo]}: {moneyDate(row.valor)}</strong> <ManualBadge justification={row.justificativa} /><p>{row.justificativa} · {row.autor}</p></div>
          <button className="btn btn-outline" disabled={pending} aria-label={`Remover data manual: ${fields[row.campo]}`} onClick={() => { revoke.reset(); setRemove(row); }}>Remover</button></li>)}</ul> : data.data && <p>Nenhuma data manual ativa.</p>}
        <form className="grid" onSubmit={submit}>
          <label className="field">Campo<select className="input" name="campo" data-dialog-focus>{Object.entries(fields).map(([key, label]) => <option value={key} key={key}>{label}</option>)}</select></label>
          <label className="field">Data<input className="input" type="date" name="valor" required /></label>
          <label className="field">Justificativa (mínimo de 10 caracteres)<textarea className="input" name="justificativa" minLength={10} required /></label>
          {validation && <p className="alert error" role="alert">{validation}</p>}
          <button className="btn btn-primary" disabled={pending}>{pending ? "Salvando…" : "Salvar data manual"}</button>
          {save.isSuccess && <p role="status">Data manual salva.</p>}
          {revoke.isSuccess && <p role="status">Data manual removida.</p>}
        </form>
      </>}
    </Overlay>}
  </>;
}
