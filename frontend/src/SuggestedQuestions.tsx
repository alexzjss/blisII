import { MessageSquareText } from "lucide-react";
import type { User } from "./extensionsApi";

type Context = { code: string; rules?: { atualizacao_em_revisao?: boolean; alterado?: boolean } };

export function suggestions(role: User["role"], contract?: Context, company?: string) {
  if (role === "cliente") {
    if (!contract) return ["Quais prazos publicados exigem minha atenção?", "Quais contratos têm atualizações em revisão?", "Quais regras de renovação estão publicadas na minha carteira?"];
    const { code, rules } = contract;
    return [
      `Qual o prazo de aviso para não renovar o ${code} e a data-limite?`,
      ...(rules?.atualizacao_em_revisao ? [`O que está em revisão no ${code}?`] : []),
      `O que mudou no ${code} desde a versão anterior?`,
      `Quais as condições de rescisão do ${code}?`,
      `Qual o limite de responsabilidade do ${code}?`,
    ].slice(0, 4);
  }
  return [
    ...(contract ? [`Que documentos do ${contract.code} ainda não foram revisados?`, `Qual o prazo vigente para não renovar o ${contract.code}? Cite a fonte.`] : []),
    "Quais contratos têm prazo nos próximos 30 dias?",
    company ? `Quais revisões estão pendentes na carteira de ${company}?` : "Quais revisões estão pendentes na minha carteira?",
    "Quais contratos não têm prazo calculado?",
  ].slice(0, 4);
}

export default function SuggestedQuestions({ questions, onSend, disabled }: { questions: string[]; onSend: (text: string) => void; disabled?: boolean }) {
  return <div className="chat-suggestions"><strong>Perguntas sugeridas</strong><div className="suggested-options">
    {questions.map((text) => <button key={text} type="button" className="btn btn-outline" disabled={disabled} onClick={() => onSend(text)}>
      <MessageSquareText size={13} aria-hidden="true" /> {text}
    </button>)}
  </div></div>;
}
