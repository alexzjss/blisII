import {
  ArrowLeft, CalendarClock, CheckCircle2, CircleHelp, FileText, ListTree,
  MessageSquareText, ScanLine, ShieldCheck, Sparkles, UploadCloud,
} from "lucide-react";
import { Link, useLocation } from "react-router-dom";

const stages = [
  { title: "Do PDF à evidência", steps: [
    { title: "PDF recebido", text: "O escritório envia o contrato ou o aditivo à carteira da empresa.", icon: UploadCloud },
    { title: "Texto por página e cláusula", text: "O Klauz organiza o texto com a localização de cada trecho no PDF.", icon: ListTree },
    { title: "Extração com IA", text: "O Amazon Bedrock identifica fatos como prazos, datas e avisos.", icon: Sparkles },
    { title: "Verificação literal", text: "O Klauz confere o trecho citado no texto da página. Se não encontrar, sinaliza a lacuna.", icon: ScanLine },
  ] },
  { title: "Da evidência à resposta", steps: [
    { title: "Resolvedor determinístico", text: "Só aplica documentos formalizados do mesmo contrato e da mesma empresa, por data de vigência.", icon: CalendarClock },
    { title: "Revisão humana", text: "O escritório confirma, corrige ou mantém o achado em revisão.", icon: CircleHelp },
    { title: "Publicação", text: "O escritório libera a regra revisada e as fontes compartilhadas para o cliente.", icon: ShieldCheck },
    { title: "Agente com ferramentas", text: "A IA consulta dados no escopo do usuário e responde com fontes. O cliente só vê o que foi publicado.", icon: MessageSquareText },
  ] },
];

export default function DecisionPipeline() {
  const { state } = useLocation();
  const fromContract = typeof state?.contractId === "number" ? state.contractId : null;
  return <div className="decision-page">
    <Link className="breadcrumb" to={fromContract ? `/contratos/${fromContract}` : "/clientes"}><ArrowLeft size={14} /> {fromContract ? "Voltar ao contrato" : "Voltar à carteira"}</Link>
    <header className="portfolio-hero decision-hero">
      <div>
        <span className="eyebrow">Engenharia de contexto</span>
        <h1>Como o Klauz decide</h1>
        <p>A IA extrai fatos e responde. O código resolve qual cláusula vale, e o escritório aprova o que chega ao cliente.</p>
      </div>
      <span className="decision-emblem" aria-hidden="true"><FileText size={23} /><CheckCircle2 size={23} /></span>
    </header>
    {stages.map((stage, index) => <section className="decision-stage" key={stage.title} aria-labelledby={`decision-stage-${index}`}>
      <h2 id={`decision-stage-${index}`}>{stage.title}</h2>
      <ol className="decision-steps" start={index * 4 + 1}>
        {stage.steps.map(({ title, text, icon: Icon }, step) => <li className="card decision-step" key={title}>
          <div className="decision-step-head"><span className="kpi-icon"><Icon size={18} aria-hidden="true" /></span><span aria-hidden="true">{String(index * 4 + step + 1).padStart(2, "0")}</span></div>
          <h3>{title}</h3><p>{text}</p>
        </li>)}
      </ol>
    </section>)}
  </div>;
}
