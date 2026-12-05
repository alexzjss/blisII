import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, ClipboardCheck, Clock3, FileCheck2, Play, ShieldCheck } from "lucide-react";
import { labelCategories } from "./api";
import { extensions, QualityItem, User } from "./extensionsApi";
import { LoadNotice, localTime, readable, seconds, SectionIntro } from "./ExtensionUi";

const ratio = (correct?: number, total?: number) => correct == null || total == null ? "—" : `${correct}/${total}`;

export default function QualityPage({ user }: { user: User }) {
  const client = useQueryClient();
  const service = extensions(user);
  const key = ["avaliacao", user.id];
  const evaluation = useQuery({
    queryKey: key, queryFn: service.evaluation,
    refetchInterval: (query) => query.state.data?.status === "executando" ? 1500 : false,
  });
  const run = useMutation({ mutationFn: service.runEvaluation, onSuccess: (running) => client.setQueryData(key, running) });
  const data = evaluation.data;
  const running = data?.status === "executando";
  const agentOffline = data?.agente?.status === "indisponivel";
  const cards = [
    { icon: ClipboardCheck, label: "Regra vigente", value: ratio(data?.resolver?.acertos, data?.resolver?.total), note: "Regras do seed × gabarito" },
    { icon: FileCheck2, label: "Citações válidas", value: ratio(data?.citacoes?.validas, data?.citacoes?.total), note: "Trechos conferidos com a página" },
    { icon: Activity, label: "Agente", value: ratio(data?.agente?.acertos, data?.agente?.total), note: agentOffline ? "Agente indisponível nesta execução" : "Respostas que passaram no gabarito" },
    { icon: ShieldCheck, label: "Isolamento", value: ratio(data?.isolamento?.bloqueios, data?.isolamento?.total), note: "Consultas fora do escopo bloqueadas" },
    { icon: Clock3, label: "Latência média", value: seconds(data?.agente?.latencia_media_s), note: "Tempo de resposta do agente" },
  ];
  return <div className="grid extension-page">
    <SectionIntro label="Confiança e rastreabilidade" title="Qualidade" detail="Compare regras, fontes e respostas com o gabarito da demonstração."
      action={<button className="btn btn-gold" onClick={() => run.mutate()} disabled={running || run.isPending}><Play size={16} /> Executar avaliação</button>} />
    <LoadNotice loading={evaluation.isLoading} error={evaluation.error || run.error} />
    {running && <p className="alert review-banner" role="status"><Activity size={18} /> Avaliação em execução. O resultado será atualizado automaticamente.</p>}
    {data?.status === "erro" && <p className="alert error" role="alert">{data.erro || "Não foi possível concluir a avaliação. Tente novamente."}</p>}
    {!data && !evaluation.isLoading && !evaluation.error && <p className="card panel muted">Nenhuma avaliação concluída. Execute uma para consultar os resultados.</p>}
    {data && !running && <>
      <div className="quality-meta"><span className={`badge ${data.status === "concluida" ? "badge-green" : "badge-red"}`}>{data.status === "concluida" ? "Concluída" : "Erro"}</span><span>{localTime(data.executado_em)}</span>{data.duracao_s != null && <span>Duração: {seconds(data.duracao_s)}</span>}{data.modelo && <span>{data.modelo}</span>}</div>
      <div className="quality-grid">{cards.map(({ icon: Icon, label, value, note }) => <article key={label} className="card panel quality-score"><Icon size={19} /><h2>{label}</h2><strong>{value}</strong><p className="muted">{note}</p></article>)}</div>
      <section className="card panel"><h2>Resultados por item</h2><p className="subtitle">Expanda uma categoria para comparar o esperado e o obtido.</p>
        <QualityTable title="Regra vigente" items={data.resolver?.itens} />
        <QualityTable title="Agente" items={data.agente?.itens} />
        <QualityTable title="Isolamento" items={data.isolamento?.itens} />
        {!!data.citacoes?.invalidas?.length && <details className="extension-details"><summary>Citações inválidas ({data.citacoes.invalidas.length})</summary><pre>{readable(data.citacoes.invalidas)}</pre></details>}
      </section>
    </>}
  </div>;
}

function QualityTable({ title, items }: { title: string; items?: QualityItem[] }) {
  if (!items?.length) return null;
  return <details className="extension-details"><summary>{title} <span className="badge badge-blue">{items.length} itens</span></summary>
    <div className="table-wrap"><table className="quality-table" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Contrato / teste</th><th role="columnheader">Esperado</th><th role="columnheader">Obtido</th><th role="columnheader">Resultado</th></tr></thead>
      <tbody role="rowgroup">{items.map((item, index) => <tr key={index} role="row"><td role="cell"><strong>{item.contrato || "—"}</strong><br />{item.pergunta || (item.campo && labelCategories(item.campo))}</td><td role="cell" data-label="Esperado">{readable(item.esperado)}</td><td role="cell" data-label="Obtido">{readable(item.obtido ?? item.resposta)}{item.verificacao && <div className="doc-subtitle">Verificação: {item.verificacao}</div>}</td><td role="cell" data-label="Resultado"><span className={`badge ${item.ok === undefined ? "badge-gray" : item.ok ? "badge-green" : "badge-red"}`}>{item.ok === undefined ? "—" : item.ok ? "Correto" : "Divergente"}</span></td></tr>)}</tbody>
    </table></div>
  </details>;
}
