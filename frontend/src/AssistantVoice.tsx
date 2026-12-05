import { useEffect, useRef, useState } from "react";
import { Mic, Square, Volume2 } from "lucide-react";

type SpeechResult = { isFinal: boolean; 0: { transcript: string } };
type Recognition = {
  lang: string; interimResults: boolean; continuous: boolean;
  onresult: ((event: { resultIndex: number; results: ArrayLike<SpeechResult> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void; stop(): void; abort(): void;
};
const browser = window as Window & { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };
const SpeechRecognition = browser.SpeechRecognition || browser.webkitSpeechRecognition;
const synthesis = window.speechSynthesis;
const readingKey = "klauz-assistant-read";

export default function AssistantVoice({ active, busy, textToRead, onTranscript }: {
  active: boolean; busy: boolean; textToRead?: string; onTranscript: (value: string) => void;
}) {
  const [reading, setReading] = useState(() => {
    try { return localStorage.getItem(readingKey) === "true"; } catch { return false; }
  });
  const [speaking, setSpeaking] = useState(false);
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState("");
  const recognizer = useRef<Recognition | null>(null);
  const current = useRef({ onTranscript, active });
  const lastSpoken = useRef<string>();
  current.current = { onTranscript, active };
  useEffect(() => {
    if (!active) { recognizer.current?.abort(); synthesis?.cancel(); setSpeaking(false); }
    return () => { recognizer.current?.abort(); synthesis?.cancel(); };
  }, [active]);
  useEffect(() => {
    if (!active || !listening) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      recognizer.current?.abort();
    };
    document.addEventListener("keydown", escape, true);
    return () => document.removeEventListener("keydown", escape, true);
  }, [active, listening]);
  useEffect(() => {
    if (!active || !reading || !synthesis || !textToRead || lastSpoken.current === textToRead) return;
    const text = textToRead.replace(/\[\[fonte:[^\]]+\]\]/gi, "").replace(/[*_`#]/g, "").trim();
    if (!text) return;
    lastSpoken.current = textToRead;
    synthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "pt-BR";
    const voice = synthesis.getVoices().find((item) => item.lang.toLowerCase() === "pt-br");
    if (voice) utterance.voice = voice;
    utterance.onend = utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    synthesis.speak(utterance);
  }, [active, reading, textToRead]);

  function toggleReading() {
    if (reading) { synthesis?.cancel(); setSpeaking(false); }
    setReading(!reading);
    try { localStorage.setItem(readingKey, String(!reading)); } catch { /* optional storage */ }
  }

  function toggleMicrophone() {
    if (recognizer.current) { recognizer.current.abort(); return; }
    if (!SpeechRecognition || busy) return;
    synthesis?.cancel();
    setSpeaking(false);
    const session = new SpeechRecognition();
    recognizer.current = session;
    session.lang = "pt-BR";
    session.interimResults = true;
    session.continuous = false;
    session.onresult = (event) => {
      const results = Array.from(event.results).slice(event.resultIndex);
      const final = results.filter((result) => result.isFinal).map((result) => result[0].transcript).join(" ").trim();
      setInterim(results.filter((result) => !result.isFinal).map((result) => result[0].transcript).join(" "));
      if (final && current.current.active) {
        session.onresult = null;
        session.stop();
        current.current.onTranscript(final);
      }
    };
    const reset = () => { if (recognizer.current === session) recognizer.current = null; setListening(false); setInterim(""); };
    session.onend = reset;
    session.onerror = (event) => {
      if (event.error !== "aborted") setError("Não foi possível usar o microfone. Você pode digitar a pergunta.");
      reset();
    };
    setError("");
    try { session.start(); setListening(true); } catch { setError("Microfone indisponível neste navegador."); reset(); }
  }

  return <div className="voice-tools">
    {SpeechRecognition ? <button type="button" className="btn btn-outline" disabled={busy && !listening} onClick={toggleMicrophone} aria-pressed={listening}>
      <Mic size={15} aria-hidden="true" /> {listening ? "Ouvindo…" : "Usar microfone"}
    </button> : <span className="muted" title="Este navegador não oferece reconhecimento de voz.">Só texto neste navegador</span>}
    {synthesis && <button type="button" className="btn btn-quiet" onClick={toggleReading} aria-pressed={reading}><Volume2 size={15} aria-hidden="true" /> Ler respostas</button>}
    {speaking && <button type="button" className="btn btn-quiet" onClick={() => { synthesis.cancel(); setSpeaking(false); }}><Square size={13} /> Parar leitura</button>}
    {(listening || error) && <div className="voice-status" role="status">{error || (interim || "Ouvindo… fale sua pergunta.")}</div>}
  </div>;
}
