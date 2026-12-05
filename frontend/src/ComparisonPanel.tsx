import { useQuery } from "@tanstack/react-query";
import { categoryNames, moneyDate } from "./api";
import { extensions, User } from "./extensionsApi";
import { LoadNotice, readable } from "./ExtensionUi";

export default function ComparisonPanel({ user, contractId, code, formatRule }: { user: User; contractId: number; code: string; formatRule: (category: string, value: unknown) => string }) {
  const comparison = useQuery({ queryKey: ["comparacao", contractId], queryFn: () => extensions(user).comparison(contractId, code) });
  const docs = comparison.data?.documentos || [];
  const categories = [...(comparison.data?.categorias || [])].sort((a, b) => Number(b.alterada) - Number(a.alterada));
  return <section className="card panel">
    <h2>Comparar versões</h2><p className="subtitle">Confira os valores por documento, o trecho literal e a versão aplicada pelo resolvedor.</p>
    <LoadNotice loading={comparison.isLoading} error={comparison.error} />
    {comparison.data && (!docs.length || !categories.length ? <p className="extension-empty">Nenhuma versão disponível para comparação.</p> : <div className="table-wrap comparison-wrap">
      <table className="comparison-table" style={{ minWidth: Math.max(700, 168 + docs.length * 215) }}>
        <thead><tr><th scope="col">Cláusula</th>{docs.map((doc) => <th scope="col" key={doc.document_id} className={doc.aplicado ? "applied-cell" : undefined}>
          <span className={`badge ${doc.aplicado ? "badge-green" : doc.motivo ? "badge-gray" : "badge-blue"}`}>{doc.aplicado ? "Documento aplicado" : doc.kind}</span>
          <strong>{doc.title}</strong><small>{doc.formal_status}{doc.effective_date ? ` · Vigência: ${moneyDate(doc.effective_date)}` : ""}</small>
          {doc.motivo && <small>{doc.motivo}</small>}
        </th>)}</tr></thead>
        <tbody>{categories.map((cat) => <tr key={cat.categoria}>
          <th scope="row">{categoryNames[cat.categoria] || cat.categoria}{cat.alterada && <span className="badge badge-amber">Alterada</span>}</th>
          {docs.map((doc) => {
            const version = cat.versoes.find((item) => item.document_id === doc.document_id);
            const evidence = version?.evidence;
            return <td key={doc.document_id} className={version?.aplicada ? "applied-cell" : undefined}>
              {version ? <>
                {version.aplicada && <span className="badge badge-green">Versão vigente</span>}
                <strong>{formatRule(cat.categoria, version.valor) || readable(version.valor)}</strong>
                {evidence?.quote && <blockquote>“{evidence.quote}” <cite>p. {evidence.page} · {evidence.clause_ref || evidence.clause || "Cláusula não identificada"}</cite></blockquote>}
                {(version.motivo || doc.motivo) && <small>{version.motivo || doc.motivo}</small>}
              </> : <span className="muted">{doc.motivo || "Sem alteração nesta cláusula"}</span>}
            </td>;
          })}
        </tr>)}</tbody>
      </table>
    </div>)}
  </section>;
}
