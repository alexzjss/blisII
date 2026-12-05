import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "./api";
import { delay, demoEmails, jsonPost } from "./demoApi";
import { newDemoContext } from "./demoSteps";
import type { User } from "./extensionsApi";
import { closeTourDialogs, tourSteps, type TourContext } from "./visualTourSteps";
import "./visual-tour.css";

const storageKey = "klauz-visual-tour";
const profiles = { admin: "Administrador", aurora: "Cliente Aurora", helena: "Advogada Helena", horizonte: "Cliente Horizonte" };
type Progress = { index: number; paused: boolean; complete: boolean; data: Partial<TourContext> };
function stored(): Progress | null {
  try { return JSON.parse(sessionStorage.getItem(storageKey) || "null"); } catch { return null; }
}
function persist(state: Progress | null) {
  try {
    if (!state) sessionStorage.removeItem(storageKey);
    else sessionStorage.setItem(storageKey, JSON.stringify(state));
  } catch { /* storage may be disabled */ }
}
function snapshot(c: TourContext): Partial<TourContext> {
  const { contract, baseline, previews, documents, trace, questionId, publishedNotice } = c;
  return { contract, baseline, previews, documents, trace, questionId, publishedNotice };
}

export function TourButton({ onStart, compact = false }: { onStart: () => void; compact?: boolean }) {
  return <button type="button" className={compact ? "icon-btn tour-start-compact" : "btn btn-primary"} onClick={onStart}
    aria-label="Iniciar demonstração" title="Iniciar demonstração"><Play size={17} aria-hidden="true" />
    {!compact && "Iniciar demonstração"}</button>;
}

export function useVisualTour(onLogin: (user: User) => void) {
  const [state, setState] = useState(stored);
  const [confirm, setConfirm] = useState(false);
  const [attempt, retry] = useState(0);
  const [target, setTarget] = useState<HTMLElement | null>(null);
  const [phase, setPhase] = useState<"loading" | "ready" | "error">("loading");
  const [note, setNote] = useState("");
  const nav = useNavigate();
  const navRef = useRef(nav);
  navRef.current = nav;
  const location = useLocation();
  const cache = useQueryClient();
  const onLoginRef = useRef(onLogin);
  onLoginRef.current = onLogin;
  const locationRef = useRef(location);
  locationRef.current = location;
  const context = useRef<TourContext>();
  const lifetime = useRef<AbortController>();
  const activeStep = useRef<AbortController>();
  const pendingLogin = useRef<Promise<User>>();
  const logged = useRef<string>();
  const executed = useRef(new Set<number>());
  const index = state?.index ?? -1;
  const complete = Boolean(state?.complete);
  const step = tourSteps[index];
  const update = useCallback((change: (previous: Progress) => Progress) => {
    setState((previous) => {
      if (!previous) return null;
      const next = change(previous);
      persist(next);
      return next;
    });
  }, []);
  const stop = async () => {
    activeStep.current?.abort();
    lifetime.current?.abort();
    closeTourDialogs();
    setConfirm(false);
    setState(null);
    persist(null);
    // Let any in-flight cookie write finish before the caller updates the session.
    await pendingLogin.current?.catch(() => undefined);
  };
  const exit = async () => {
    await stop();
    const user = await api<User>("/me").catch(() => undefined);
    if (!user) return;
    await cache.cancelQueries();
    cache.removeQueries({ predicate: (entry) => entry.queryKey[0] !== "me" });
    onLoginRef.current(user);
  };
  function start() {
    lifetime.current?.abort();
    lifetime.current = new AbortController();
    context.current = newDemoContext(lifetime.current.signal);
    executed.current.clear();
    logged.current = undefined;
    closeTourDialogs();
    const first = { index: 0, paused: false, complete: false, data: {} };
    persist(first);
    setConfirm(false);
    setPhase("loading");
    setState(first);
    retry((value) => value + 1);
  }
  const move = useCallback((offset: number) => {
    closeTourDialogs();
    setTarget(null);
    setPhase("loading");
    update((previous) => {
      const nextIndex = Math.max(0, previous.index + offset);
      return { ...previous, index: Math.min(nextIndex, tourSteps.length - 1), complete: nextIndex === tourSteps.length };
    });
  }, [update]);

  useEffect(() => {
    if (!step || complete) return;
    const controller = new AbortController();
    activeStep.current = controller;
    setPhase("loading");
    setTarget(null);
    setNote("");
    async function run() {
      // Defer work until the effect survives the StrictMode setup/cleanup cycle.
      await Promise.resolve();
      const signal = controller.signal;
      if (signal.aborted) return;
      if (!context.current || lifetime.current?.signal.aborted) {
        lifetime.current = new AbortController();
        context.current = Object.assign(newDemoContext(lifetime.current.signal), state?.data);
        for (let i = 0; i < index; i++) executed.current.add(i);
      }
      const c = context.current;
      if (logged.current !== step.perfil) {
        const login = api<User>("/auth/login", jsonPost({ email: demoEmails[step.perfil], password: "klauz2026" }));
        pendingLogin.current = login;
        const user = await login.finally(() => { if (pendingLogin.current === login) pendingLogin.current = undefined; });
        if (signal.aborted) return;
        await cache.cancelQueries();
        if (signal.aborted) return;
        cache.removeQueries({ predicate: (entry) => entry.queryKey[0] !== "me" });
        onLoginRef.current(user);
        const deadline = Date.now() + 5000;
        while (!document.querySelector(`[data-session-user="${user.id}"]`)) {
          if (Date.now() >= deadline) throw new Error("Não foi possível abrir a sessão de demonstração.");
          await delay(50, signal);
        }
        logged.current = step.perfil;
      }
      if (!executed.current.has(index) && step.acao) {
        const message = await step.acao(c);
        if (signal.aborted) return;
        executed.current.add(index);
        update((previous) => ({ ...previous, data: snapshot(c) }));
        if (message) setNote(message);
        void cache.invalidateQueries({ predicate: (entry) => entry.queryKey[0] !== "me" });
      }
      const route = step.rota(c);
      const loc = locationRef.current;
      if (loc.pathname + loc.search !== route) navRef.current(route);
      const element = await step.show(c, signal);
      if (signal.aborted) return;
      const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.dataset.a11yMotion === "reduce";
      element.scrollIntoView({ block: "center", inline: "nearest", behavior: reduced ? "instant" : "smooth" });
      setTarget(element);
      update((previous) => ({ ...previous, data: snapshot(c) }));
      setPhase("ready");
    }
    void run().catch((error: unknown) => {
      if (controller.signal.aborted) return;
      setNote(error instanceof Error ? error.message : "Não foi possível mostrar esta etapa.");
      setPhase("error");
    });
    return () => controller.abort();
  }, [index, complete, attempt, cache, step, update]);

  useEffect(() => {
    if (!state || complete || state.paused || phase !== "ready") return;
    const timer = window.setTimeout(() => move(1), 5000);
    return () => window.clearTimeout(timer);
  }, [state?.paused, index, complete, phase, move]);

  const overlay = <>
    {confirm && <StartConfirmation close={() => setConfirm(false)} start={start} />}
    {state && step && <Spotlight target={target} complete={complete}>
      <div className="tour-meta"><span className="badge badge-amber">{profiles[step.perfil]}</span><span>{index + 1}/{tourSteps.length}</span></div>
      <div aria-live="polite" aria-atomic="true" data-tour-phase={phase}>
        <h2 id="visual-tour-title">{complete ? "Demonstração concluída" : step.titulo}</h2>
        <p>{complete ? state.data.publishedNotice
          ? "Você acompanhou o contrato da regra inicial à revisão do escritório e à publicação. A Aurora recebeu a conclusão de 60 dias com fonte; a Horizonte continuou vendo apenas sua própria carteira."
          : "O roteiro terminou sem confirmar a publicação do novo prazo. A Aurora pode acompanhar o retorno do escritório em Minhas dúvidas."
          : step.texto}</p>
        {!complete && phase === "loading" && <p className="muted">Carregando a etapa ao vivo…</p>}
        {!complete && note && <p className={phase === "error" ? "tour-error" : "muted"}>{note}</p>}
      </div>
      <div className="tour-controls">
        {complete ? <button className="btn btn-primary" onClick={() => setConfirm(true)}>Reiniciar demonstração</button> : <>
          <button className="btn btn-outline" onClick={() => update((previous) => ({ ...previous, paused: !previous.paused }))}>{state.paused ? "Retomar" : "Pausar"}</button>
          <button className="btn btn-outline" disabled={index === 0 || phase === "loading"} onClick={() => move(-1)}>Anterior</button>
          {phase === "error" && <button className="btn btn-outline" onClick={() => retry((value) => value + 1)}>Tentar novamente</button>}
          <button className="btn btn-primary" disabled={phase === "loading"} onClick={() => move(1)}>{phase === "error" ? "Pular" : "Próximo"}</button>
        </>}
        <button className="btn btn-quiet" onClick={exit}>Sair</button>
      </div>
    </Spotlight>}
  </>;
  return { overlay, onStart: () => setConfirm(true), previews: state?.data.previews, stop };
}

function StartConfirmation({ start, close }: { start: () => void; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => { const dialog = ref.current; dialog?.showModal(); return () => dialog?.close(); }, []);
  return createPortal(<dialog ref={ref} className="tour-confirm card" aria-labelledby="tour-confirm-title" onCancel={(event) => { event.preventDefault(); close(); }}>
    <h2 id="tour-confirm-title">Iniciar demonstração?</h2>
    <p>Use apenas no ambiente de demonstração. O roteiro troca o perfil conectado e restaura a carteira inicial, excluindo todos os outros contratos e documentos.</p>
    <div className="tour-controls"><button className="btn btn-outline" autoFocus onClick={close}>Cancelar</button><button className="btn btn-primary" onClick={start}>Restaurar e iniciar</button></div>
  </dialog>, document.body);
}

function Spotlight({ target, complete, children }: { target: HTMLElement | null; complete: boolean; children: React.ReactNode }) {
  const [rect, setRect] = useState<{ left: number; top: number; width: number; height: number }>();
  const [dialog, setDialog] = useState<HTMLDialogElement | null>(null);
  useLayoutEffect(() => {
    const sync = () => {
      const bounds = target?.isConnected ? target.getBoundingClientRect() : null;
      const dialogs = document.querySelectorAll<HTMLDialogElement>("dialog[open]:not(.tour-confirm)");
      setDialog(dialogs[dialogs.length - 1] ?? null);
      if (!bounds) { setRect(undefined); return; }
      const left = Math.max(4, bounds.left - 7);
      const top = Math.max(4, bounds.top - 7);
      const width = Math.min(window.innerWidth - 4, bounds.right + 7) - left;
      const height = Math.min(window.innerHeight - 4, bounds.bottom + 7) - top;
      setRect(width > 0 && height > 0 ? { left, top, width, height } : undefined);
    };
    sync();
    const observer = new MutationObserver(sync);
    observer.observe(document.body, { subtree: true, attributes: true, attributeFilter: ["open"] });
    window.addEventListener("scroll", sync, true);
    window.addEventListener("resize", sync);
    const resize = new ResizeObserver(sync);
    if (target) resize.observe(target);
    return () => {
      observer.disconnect(); resize.disconnect();
      window.removeEventListener("scroll", sync, true);
      window.removeEventListener("resize", sync);
    };
  }, [target]);
  const top = Boolean(rect && rect.top + rect.height > window.innerHeight * .69);
  const left = Boolean(rect && rect.left >= Math.min(490, window.innerWidth * .65));
  return createPortal(<div className="tour-layer">
    {!complete && rect && <div className="tour-hole" style={rect} aria-hidden="true" />}
    {(complete || !rect) && !dialog && <div className="tour-shade" aria-hidden="true" />}
    <aside aria-labelledby="visual-tour-title" className={`tour-card card${complete ? " tour-card-end" : `${top ? " tour-card-top" : ""}${left ? " tour-card-left" : ""}`}`}>{children}</aside>
  </div>, dialog?.isConnected ? dialog : document.body);
}
