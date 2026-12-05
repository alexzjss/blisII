import { useId, useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { api } from "./api";
import { ManualBadge, useManualDates } from "./ManualDates";

type Contract = {
  id: number;
  company_id: number;
  code: string;
  title: string | null;
  supplier: string | null;
  start_date: string | null;
  end_date: string | null;
};

const fields = [
  { key: "title", label: "Título", limit: 240 },
  { key: "supplier", label: "Fornecedor", limit: 180 },
  { key: "code", label: "Código", limit: 80 },
  { key: "start_date", label: "Início da vigência", type: "date" },
  { key: "end_date", label: "Fim da vigência", type: "date" },
] as const;

export function ContractForm({ companyId, contract, onChanged }: {
  companyId?: number | string;
  contract?: Contract;
  onChanged?: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const titleId = useId();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [initial, setInitial] = useState<Record<string, string>>({});
  const manual = useManualDates(contract?.id ?? 0, Boolean(contract));
  const locked = {
    start_date: manual.data?.find((row) => row.campo === "inicio_vigencia" && !row.revogado_em),
    end_date: manual.data?.find((row) => row.campo === "termino_vigencia" && !row.revogado_em),
  };
  const { data: companies, isError } = useQuery<{ id: number; name: string }[]>({
    queryKey: ["companies"], queryFn: () => api("/companies"), enabled: !contract,
  });
  const save = useMutation({
    mutationFn: (data: FormData) => {
      if (contract) {
        const changes = Object.fromEntries(fields.flatMap(({ key }) => {
          if (!data.has(key)) return [];
          const value = String(data.get(key) || "").trim();
          return value !== initial[key] ? [[key, value || null]] : [];
        }));
        return api<Contract>(`/contracts/${contract.id}`, { method: "PATCH", body: JSON.stringify(changes) });
      }
      for (const [key, value] of Array.from(data.entries())) {
        if (!value || (value instanceof File && !value.name)) data.delete(key);
      }
      return api<Contract>("/contracts", { method: "POST", body: data });
    },
    onSuccess: (saved) => {
      dialog.current?.close();
      queryClient.setQueryData(["contract", String(saved.id)], saved);
      queryClient.invalidateQueries({ queryKey: ["contracts"] });
      queryClient.invalidateQueries({ queryKey: ["prazos"] });
      if (contract) onChanged?.();
      else navigate(`/contratos/${saved.id}`);
    },
  });
  const title = contract ? "Editar contrato" : "Novo contrato";
  const open = () => {
    save.reset();
    form.current?.reset();
    setInitial(Object.fromEntries(fields.map(({ key }) => [key, contract?.[key] || ""])));
    dialog.current?.showModal();
  };
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    save.mutate(new FormData(event.currentTarget));
  };
  return <>
    <button className={`btn ${contract ? "btn-outline" : "btn-gold"}`} onClick={open}>
      {contract ? <Pencil size={16} /> : <Plus size={17} />}{contract ? "Editar" : title}
    </button>
    <dialog className="review-dialog card" ref={dialog} aria-labelledby={titleId} onCancel={(event) => { if (save.isPending) event.preventDefault(); }}>
      <h2 id={titleId}>{title}</h2>
      {!contract && <p className="subtitle">Os dados são extraídos do PDF e vão para revisão</p>}
      <form ref={form} onSubmit={submit}>
        {!contract && <>
          <label className="field"><span>Empresa</span>
            <select className="input" name="company_id" defaultValue={String(companyId ?? "")} required>
              <option value="" disabled>Selecione a empresa</option>
              {companies?.map((company) => <option key={company.id} value={company.id}>{company.name}</option>)}
            </select>
          </label>
          {isError && <p className="alert error" role="alert">Não foi possível carregar as empresas.</p>}
          <label className="field"><span>Arquivo PDF (opcional)</span>
            <input className="input" name="file" type="file" accept="application/pdf,.pdf" />
          </label>
        </>}
        {fields.map((field) => {
          const adjustment = field.key === "start_date" || field.key === "end_date" ? locked[field.key] : undefined;
          return <label className="field" key={`${field.key}:${initial[field.key] || ""}`}>
          <span>{field.label}{!contract ? " (opcional)" : ""}{adjustment && <> <ManualBadge justification={adjustment.justificativa} /></>}</span>
          <input className="input" name={field.key} type={"type" in field ? field.type : "text"}
            maxLength={"limit" in field ? field.limit : undefined} defaultValue={initial[field.key] || ""}
            disabled={Boolean(adjustment)} required={Boolean(contract && field.key === "code")} />
          {adjustment && <small>Altere esta data em Datas manuais.</small>}
        </label>;
        })}
        {save.error && <p className="alert error" role="alert">{save.error.message}</p>}
        <div className="finding-actions">
          <button className="btn btn-outline" type="button" onClick={() => dialog.current?.close()} disabled={save.isPending}>Cancelar</button>
          <button className="btn btn-primary" type="submit" disabled={save.isPending || (!contract && !companies?.length)}>
            {save.isPending ? "Salvando…" : contract ? "Salvar alterações" : "Criar contrato"}
          </button>
        </div>
      </form>
    </dialog>
  </>;
}

function RemoveItem({ kind, id, name, onRemoved }: {
  kind: "contrato" | "documento"; id: number; name: string; onRemoved: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const isContract = kind === "contrato";
  const title = `Remover ${kind}`;
  const remove = useMutation({
    mutationFn: () => api(`/${isContract ? "contracts" : "documents"}/${id}`, { method: "DELETE" }),
    onSuccess: () => { dialog.current?.close(); onRemoved(); },
  });
  return <>
    <button className={isContract ? "btn btn-danger" : "icon-btn"} title={title}
      aria-label={isContract ? title : `${title}: ${name}`}
      onClick={() => { remove.reset(); dialog.current?.showModal(); }}>
      <Trash2 size={16} />{isContract && title}
    </button>
    <dialog className="review-dialog card" ref={dialog} aria-labelledby={titleId}
      onCancel={(event) => { if (remove.isPending) event.preventDefault(); }}>
      <h2 id={titleId}>{title}?</h2>
      <p className="subtitle">{isContract
        ? `“${name}” não vai mais aparecer na carteira da empresa.`
        : `“${name}” será removido e os achados do contrato serão recalculados.`}</p>
      {remove.error && <p className="alert error" role="alert">{remove.error.message}</p>}
      <div className="finding-actions">
        <button className="btn btn-outline" autoFocus onClick={() => dialog.current?.close()} disabled={remove.isPending}>Cancelar</button>
        <button className="btn btn-danger" onClick={() => remove.mutate()} disabled={remove.isPending}>{remove.isPending ? "Removendo…" : title}</button>
      </div>
    </dialog>
  </>;
}

export function ContractActions({ contract, onChanged, isAdmin }: {
  contract: Contract; onChanged: () => void; isAdmin: boolean;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  return <>
    <ContractForm contract={contract} onChanged={onChanged} />
    <RemoveItem kind="contrato" id={contract.id} name={contract.title || contract.code} onRemoved={() => {
      navigate(isAdmin ? "/admin" : `/clientes/${contract.company_id}`, { replace: true });
      queryClient.invalidateQueries({ queryKey: ["contracts"] });
      queryClient.invalidateQueries({ queryKey: ["prazos"] });
    }} />
  </>;
}

export function RemoveDocument({ id, title, onChanged }: { id: number; title: string; onChanged: () => void }) {
  return <RemoveItem kind="documento" id={id} name={title} onRemoved={onChanged} />;
}
