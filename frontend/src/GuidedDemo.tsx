import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Download, FileText, Pause, Play, RotateCcw } from "lucide-react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Overlay, SectionIntro } from "./ExtensionUi";
import { demoSteps, newDemoContext, resetDemo, type Context, type Result } from "./demoSteps";
import "./guided-demo.css";

type Outcome = Result | "skipped";
const status = (outcome?: Outcome) => outcome === "skipped" ? "Pulada" : outcome?.ok ? "Passou" : outcome ? "Falhou" : "Pendente";
const errorText = (error: unknown) => error instanceof Error ? error.message : "Não foi possível concluir a ação.";

function save(file: Blob, name: string) {
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function GuidedDemo({ standalone = false }: { standalone?: boolean }) {
  const cache = useQueryClient();
  const controller = useRef<AbortController>();
  const context = useRef<Context>();
  const [confirmation, setConfirmation] = useState<"start" | "reset" | null>(null);
  const [mode, setMode] = useState<"manual" | "auto">("manual");
  const [paused, setPaused] = useState(false);
  const [index, setIndex] = useState(0);
  const [outcomes, setOutcomes] = useState<Record<number, Outcome>>({});
  const [working, setWorking] = useState(false);
  const [started, setStarted] = useState(false);
  const [finished, setFinished] = useState(false);
  const [resetMessage, setResetMessage] = useState<Result>();
  const [source, setSource] = useState<NonNullable<Result["sources"]>[number]>();
  const [sourceState, setSourceState] = useState<{ text?: string; error?: string; pdfPending?: boolean }>({});
  const sourceTarget = useRef<HTMLButtonElement>();
  const sourceLoad = useRef(0);
  const intro = useRef<HTMLHeadingElement>(null);

  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => { if (started) intro.current?.focus(); }, [index, finished, started]);

  const execute = useCallback(async (step: number, active: Context) => {
    setIndex(step);
    setWorking(true);
    setOutcomes((previous) => { const next = { ...previous }; delete next[step]; return next; });
    try {
      const output = await demoSteps[step].run(active);
      if (!active.api.signal.aborted) setOutcomes((previous) => ({ ...previous, [step]: output }));
    } catch (error) {
      if (!active.api.signal.aborted) setOutcomes((previous) => ({ ...previous, [step]: { ok: false, observed: errorText(error) } }));
    } finally {
      if (!active.api.signal.aborted) setWorking(false);
    }
  }, []);

  function start() {
    controller.current?.abort();
    controller.current = new AbortController();
    const active = newDemoContext(controller.current.signal);
    context.current = active;
    setConfirmation(null);
    setOutcomes({});
    setResetMessage(undefined);
    setStarted(true);
    setFinished(false);
    setPaused(false);
    void execute(0, active);
  }

  const next = useCallback((skip = false) => {
    if (working || !context.current) return;
    if (skip) setOutcomes((previous) => ({ ...previous, [index]: "skipped" }));
    if (index + 1 === demoSteps.length) { setFinished(true); return; }
    if (outcomes[index + 1]) setIndex(index + 1);
    else void execute(index + 1, context.current);
  }, [execute, index, outcomes, working]);

  const step = demoSteps[index];
  const outcome = outcomes[index];
  const observed = outcome && outcome !== "skipped" ? outcome : undefined;
  useEffect(() => {
    if (mode !== "auto" || paused || working || finished || source || !observed?.ok) return;
    const timer = window.setTimeout(next, 3000);
    return () => window.clearTimeout(timer);
  }, [finished, mode, next, observed?.ok, paused, source, working]);

  async function restore() {
    const active = context.current;
    if (!active) return;
    setConfirmation(null);
    setWorking(true);
    try {
      const output = await resetDemo(active);
      if (active.api.signal.aborted) return;
      setResetMessage(output);
      if (output.ok) void cache.invalidateQueries({ predicate: (query) => query.queryKey[0] !== "me" });
    } catch (error) {
      if (!active.api.signal.aborted) setResetMessage({ ok: false, observed: errorText(error) });
    } finally {
      if (!active.api.signal.aborted) setWorking(false);
    }
  }

  function openSource(selected: NonNullable<Result["sources"]>[number], target: HTMLButtonElement) {
    sourceTarget.current = target;
    setSource(selected);
    setSourceState({});
    const load = ++sourceLoad.current;
    const { evidence, role } = selected;
    void context.current?.api.json<{ text: string }>(role, `/documents/${evidence.document_id}/source?page=${evidence.page}`)
      .then(({ text }) => {
        if (load === sourceLoad.current) setSourceState((previous) => ({ ...previous, text }));
      }, (error: unknown) => {
        if (load === sourceLoad.current) setSourceState((previous) => ({ ...previous, error: errorText(error) }));
      });
  }

  async function getPdf() {
    if (!source || !context.current) return;
    const load = sourceLoad.current;
    setSourceState((previous) => ({ ...previous, pdfPending: true, error: undefined }));
    try {
      const response = await context.current.api.response(source.role, `/documents/${source.evidence.document_id}/file`);
      save(await response.blob(), `fonte-${source.evidence.document_id}.pdf`);
    } catch (error) {
      if (load === sourceLoad.current) setSourceState((previous) => ({ ...previous, error: errorText(error) }));
    } finally {
      if (load === sourceLoad.current) setSourceState((previous) => ({ ...previous, pdfPending: false }));
    }
  }

  const passed = Object.values(outcomes).filter((value) => value !== "skipped" && value.ok).length;
  const failed = Object.values(outcomes).filter((value) => value !== "skipped" && !value.ok).length;
  const skipped = Object.values(outcomes).filter((value) => value === "skipped").length;
  const Wrapper = standalone ? "main" : "section";
  return <Wrapper className={`guided-demo grid extension-page${standalone ? " guided-demo-standalone" : ""}`} aria-label="Demo guiada">
    {standalone && <Link to="/login" className="breadcrumb"><ArrowLeft size={15} /> Voltar ao login</Link>}
    <SectionIntro label="Apresentação · dados sintéticos" title="Demo guiada" detail="Acompanhe o fluxo do Klauz em tempo real, com dados e verificações da API." />
    <div className="guided-demo-grid">
      <aside className="card panel">
        <h2>Etapas</h2>
        <progress max={demoSteps.length} value={passed + failed + skipped} aria-label="Etapas verificadas" />
        <p className="muted">{passed + failed + skipped} de {demoSteps.length} etapas verificadas</p>
        <ol className="guided-demo-steps">{demoSteps.map(({ title }, number) => <li key={title} aria-current={!finished && index === number ? "step" : undefined}>
          <span>{title}</span><small>{working && index === number && !finished ? "Executando" : status(outcomes[number])}</small>
        </li>)}</ol>
      </aside>
      <section className="card panel guided-demo-live">
        <fieldset className="guided-demo-modes"><legend>Modo de apresentação</legend>
          <label><input type="radio" name="demo-mode" checked={mode === "manual"} onChange={() => setMode("manual")} /> Passo a passo</label>
          <label><input type="radio" name="demo-mode" checked={mode === "auto"} onChange={() => { setMode("auto"); setPaused(false); }} /> Automático</label>
        </fieldset>
        <div aria-live="polite" aria-atomic="true">
          <h2 ref={intro} tabIndex={-1}>{finished ? "Demonstração concluída" : `${index + 1}. ${step.title}`}</h2>
          {finished ? <p>{passed} passaram · {failed} falharam · {skipped} puladas.</p> : <p>{step.narration}</p>}
        </div>
        {!finished && <dl className="guided-demo-results" aria-live="polite">
          <dt>Ação</dt><dd>{step.action}</dd>
          <dt>Esperado</dt><dd>{step.expected}</dd>
          <dt>Observado</dt><dd className="preserve-text">{working ? index === 3 ? "Aguardando a avaliação da base inicial, se ainda estiver em andamento, e processando documentos…" : "Executando na API…" : observed?.observed ?? (outcome === "skipped" ? "Etapa pulada." : "Aguardando execução.")}</dd>
        </dl>}
        {!finished && <p role="status"><span className={`badge ${observed ? observed.ok ? "badge-green" : "badge-red" : "badge-gray"}`}>{working ? "Executando" : status(outcome)}</span></p>}
        {observed?.sources && observed.sources.length > 0 && !finished && <div className="guided-demo-sources"><h3>Fontes</h3>
          {observed.sources.map((selected, i) => <button key={`${selected.evidence.id}:${i}`} type="button" className="btn btn-outline" onClick={(event) => openSource(selected, event.currentTarget)}>
            <FileText size={15} /> {selected.evidence.document_title} · p. {selected.evidence.page}
          </button>)}
        </div>}
        {observed?.download && !finished && <button type="button" className="btn btn-outline" onClick={() => save(observed.download!.file, observed.download!.name)}><Download size={15} /> Baixar {observed.download.name}</button>}
        {resetMessage && <p className={`alert ${resetMessage.ok ? "" : "error"}`} role="status">{resetMessage.ok ? "Base restaurada. " : ""}{resetMessage.observed}</p>}
        <div className="guided-demo-controls">
          {!started && <button type="button" className="btn btn-primary" onClick={() => setConfirmation("start")}><Play size={16} /> Começar</button>}
          {started && !finished && <>
            <button type="button" className="btn btn-outline" disabled={working || index === 0} onClick={() => { setPaused(true); setIndex(index - 1); }}><ArrowLeft size={16} /> Anterior</button>
            {mode === "auto" && <button type="button" className="btn btn-outline" onClick={() => setPaused(!paused)}>{paused ? <Play size={16} /> : <Pause size={16} />}{paused ? "Retomar" : "Pausar"}</button>}
            {observed && !observed.ok && !working && <>
              <button type="button" className="btn btn-primary" onClick={() => context.current && void execute(index, context.current)}><RotateCcw size={16} /> Tentar novamente</button>
              <button type="button" className="btn btn-outline" onClick={() => next(true)}>Pular etapa</button>
            </>}
            <button type="button" className="btn btn-primary" disabled={working || !outcome || (observed && !observed.ok)} onClick={() => next()}>{index + 1 === demoSteps.length ? "Ver resumo" : "Próximo"} <ArrowRight size={16} /></button>
          </>}
          {finished && <>
            <button type="button" className="btn btn-outline" disabled={working} onClick={() => { setPaused(true); setFinished(false); }}><ArrowLeft size={16} /> Anterior</button>
            <button type="button" className="btn btn-outline" disabled={working} onClick={() => setConfirmation("reset")}><RotateCcw size={16} /> {working ? "Restaurando…" : "Restaurar base inicial"}</button>
            <button type="button" className="btn btn-primary" disabled={working} onClick={() => setConfirmation("start")}><Play size={16} /> Recomeçar</button>
          </>}
        </div>
      </section>
    </div>
    {confirmation && <Overlay title="Restaurar a base da demonstração?" close={() => setConfirmation(null)}>
      <p>Esta ação restaura a carteira inicial da demonstração e exclui todos os contratos e documentos que não fazem parte dela, inclusive dados reais cadastrados fora da demo. Revisões e publicações são restauradas ao estado inicial.</p>
      <div className="guided-demo-controls">
        <button type="button" data-dialog-focus className="btn btn-outline" onClick={() => setConfirmation(null)}>Cancelar</button>
        <button type="button" className="btn btn-danger" onClick={() => confirmation === "start" ? start() : void restore()}>{confirmation === "start" ? "Restaurar e começar" : "Confirmar restauração"}</button>
      </div>
    </Overlay>}
    {source && <Overlay title={`Fonte · página ${source.evidence.page}`} close={() => { sourceLoad.current++; setSource(undefined); requestAnimationFrame(() => sourceTarget.current?.focus()); }}>
      <h3>{source.evidence.document_title}</h3>
      <blockquote className="evidence-quote">{source.evidence.quote}</blockquote>
      <p role="status" className="preserve-text">{sourceState.error || sourceState.text || "Carregando página da fonte…"}</p>
      <button type="button" className="btn btn-outline" disabled={sourceState.pdfPending} onClick={() => void getPdf()}><Download size={15} /> {sourceState.pdfPending ? "Baixando…" : "Baixar PDF"}</button>
    </Overlay>}
  </Wrapper>;
}
