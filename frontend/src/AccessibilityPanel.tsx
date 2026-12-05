import { useEffect, useRef, useState } from "react";
import { Accessibility, Volume2 } from "lucide-react";
import { useLocation } from "react-router-dom";
import { Overlay } from "./ExtensionUi";
import { useA11yPrefs, type A11yPrefs } from "./useA11yPrefs";
import { useVoicePlayer } from "./voice/elevenlabs";

const switches: Array<[keyof A11yPrefs, string]> = [
  ["contrast", "Alto contraste"], ["spacing", "Espaçamento entre linhas e letras"],
  ["dyslexia", "Fonte Atkinson Hyperlegible"], ["links", "Sublinhar links"],
  ["focus", "Cursor e indicador de foco maiores"], ["status", "Estados em escala de cinza"],
];

export default function AccessibilityPanel({ login = false }: { login?: boolean }) {
  const [view, setView] = useState<"preferences" | "shortcuts" | null>(null);
  const [error, setError] = useState("");
  const { prefs, change, reset } = useA11yPrefs();
  const { play, stop, prepare, speaking, available } = useVoicePlayer(!login);
  const trigger = useRef<HTMLButtonElement>(null);
  const { pathname } = useLocation();
  useEffect(() => { stop(); setView(null); }, [pathname, stop]);
  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.repeat || event.ctrlKey || event.metaKey || event.isComposing) return;
      if (event.altKey && (event.code === "KeyA" || event.key.toLowerCase() === "a")) {
        event.preventDefault();
        setView("preferences");
      } else if (!event.altKey && event.key === "?" && !(event.target as HTMLElement | null)?.closest("input,textarea,select,[contenteditable]")) {
        event.preventDefault();
        setView("shortcuts");
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  function close() {
    setView(null);
    requestAnimationFrame(() => trigger.current?.focus());
  }
  function readPage() {
    if (speaking) { stop(); return; }
    setError("");
    const main = document.getElementById("conteudo");
    const text = main && Array.from(main.querySelectorAll<HTMLElement>("h1,h2,h3,h4,p,blockquote,li,dt,dd,caption,td"))
      .filter((element) => element.getClientRects().length && !element.closest("dialog,button,nav") &&
        !element.querySelector("h1,h2,h3,h4,p,blockquote,li,dt,dd,caption,td"))
      .map((element) => element.innerText.trim()).filter(Boolean).join("\n");
    if (!text) { setError("Não há conteúdo para ler nesta página."); return; }
    prepare();
    void play(text).then((result) => { if (result === "unavailable") setError("A leitura não está disponível neste navegador."); });
  }
  return <>
    <button ref={trigger} type="button" className={login ? "btn btn-outline a11y-trigger" : "icon-btn a11y-trigger"} aria-label="Acessibilidade"
      title="Acessibilidade (Alt+A)" aria-keyshortcuts="Alt+A" aria-haspopup="dialog" onClick={() => setView("preferences")}>
      <Accessibility size={19} aria-hidden="true" />{login && "Acessibilidade"}
    </button>
    {view === "preferences" && <Overlay title="Acessibilidade" close={close}>
      <div className="a11y-grid">
        <label>Tamanho do texto<select className="input" value={prefs.font} onChange={(event) => change("font", event.target.value)}>
          {["100", "115", "130", "150"].map((size) => <option key={size} value={size}>{size}%</option>)}
        </select></label>
        <label>Movimento<select className="input" value={prefs.motion} onChange={(event) => change("motion", event.target.value)}>
          <option value="system">Preferência do sistema</option><option value="reduce">Reduzir movimento</option><option value="full">Permitir movimento</option>
        </select></label>
        {switches.map(([key, label]) => <label key={key} className="batch-check">
          <input type="checkbox" checked={prefs[key] === "on"} onChange={(event) => change(key, event.target.checked ? "on" : "off")} /> {label}
        </label>)}
      </div>
      <div className="a11y-actions">
        <button type="button" className="btn btn-outline" disabled={!available} onClick={readPage}><Volume2 size={16} aria-hidden="true" /> {speaking ? "Parar leitura" : "Ler página"}</button>
        <button type="button" className="btn btn-outline" onClick={() => setView("shortcuts")}>Atalhos do teclado</button>
        <button type="button" className="btn btn-quiet" onClick={reset}>Restaurar preferências</button>
      </div>
      <div className="voice-status" role="status">{error || (speaking ? "Lendo a página…" : "")}</div>
    </Overlay>}
    {view === "shortcuts" && <Overlay title="Atalhos do teclado" close={close}>
      <dl className="a11y-help">
        <div><dt><kbd>Alt+A</kbd></dt><dd>Abrir acessibilidade</dd></div>
        <div><dt><kbd>?</kbd></dt><dd>Mostrar atalhos</dd></div>
        {!login && <><div><dt><kbd>Alt+K</kbd></dt><dd>Abrir assistente Klauz</dd></div>
          <div><dt><kbd>Ctrl+K</kbd></dt><dd>Buscar no Klauz (⌘+K no Mac)</dd></div></>}
        <div><dt><kbd>Tab</kbd></dt><dd>Avançar entre controles</dd></div>
        <div><dt><kbd>Esc</kbd></dt><dd>Fechar a janela ativa</dd></div>
      </dl>
    </Overlay>}
  </>;
}

export function RouteHeadingFocus() {
  const { pathname } = useLocation();
  useEffect(() => {
    const main = document.getElementById("conteudo");
    if (!main) return;
    const focus = () => {
      const heading = main.querySelector("h1");
      if (!heading) return false;
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
      window.scrollTo(0, 0);
      return true;
    };
    const observer = new MutationObserver(() => {
      if (focus()) observer.disconnect();
    });
    if (!focus()) observer.observe(main, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, [pathname]);
  return null;
}
