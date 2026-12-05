import { useEffect, useRef, useState } from "react";
import { Mic, Square, Volume2 } from "lucide-react";
import { canRecord, permissionDenied, startRecording, transcribe, useVoicePlayer, useVoiceStatus } from "./voice/elevenlabs";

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
const readingKey = "klauz-assistant-read";
const denied = "Permissão do microfone negada. Autorize o acesso nas configurações do navegador ou digite a pergunta.";
type RecordingSession = { controller: AbortController; stop?: () => void; stopRequested?: boolean };

export default function AssistantVoice({ active, busy, textToRead, onTranscript }: {
  active: boolean; busy: boolean; textToRead?: string; onTranscript: (value: string) => void;
}) {
  const [reading, setReading] = useState(() => {
    try { return localStorage.getItem(readingKey) === "true"; } catch { return false; }
  });
  const [listening, setListening] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [level, setLevel] = useState(0);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState("");
  const recognizer = useRef<Recognition | null>(null);
  const recording = useRef<RecordingSession>();
  const hold = useRef(0);
  const held = useRef(false);
  const current = useRef({ onTranscript, active });
  const lastSpoken = useRef<string>();
  const { elevenlabs } = useVoiceStatus(active);
  const remote = elevenlabs && canRecord();
  const { play, stop, prepare, speaking, available } = useVoicePlayer(active);
  current.current = { onTranscript, active };
  useEffect(() => {
    if (!active) { stop(); setListening(false); setProcessing(false); }
    return () => {
      clearTimeout(hold.current);
      recording.current?.controller.abort();
      recording.current = undefined;
      const session = recognizer.current;
      recognizer.current = null;
      session?.abort();
    };
  }, [active, stop]);
  useEffect(() => {
    if (!active || !listening) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      recording.current?.controller.abort();
      recording.current = undefined;
      recognizer.current?.abort();
      setListening(false);
      setProcessing(false);
    };
    document.addEventListener("keydown", escape, true);
    return () => document.removeEventListener("keydown", escape, true);
  }, [active, listening]);
  useEffect(() => {
    if (!active || !reading || !available || !textToRead || lastSpoken.current === textToRead) return;
    lastSpoken.current = textToRead;
    void play(textToRead);
  }, [active, reading, available, play, textToRead]);
  useEffect(() => {
    if (!active || !reading) return;
    document.addEventListener("pointerdown", prepare, true);
    document.addEventListener("keydown", prepare, true);
    return () => {
      document.removeEventListener("pointerdown", prepare, true);
      document.removeEventListener("keydown", prepare, true);
    };
  }, [active, reading, prepare]);

  function toggleReading() {
    if (reading) stop();
    else prepare();
    setReading(!reading);
    try { localStorage.setItem(readingKey, String(!reading)); } catch { /* optional storage */ }
  }

  function startBrowserRecognition() {
    if (!SpeechRecognition || busy || !current.current.active) return;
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
    const reset = () => { if (recognizer.current === session) { recognizer.current = null; setListening(false); setInterim(""); } };
    session.onend = reset;
    session.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") setError(denied);
      else if (event.error !== "aborted") setError("Não foi possível usar o microfone. Você pode digitar a pergunta.");
      reset();
    };
    setError("");
    try { session.start(); setListening(true); } catch { setError("Microfone indisponível neste navegador."); reset(); }
  }

  function stopMicrophone() {
    if (recording.current) {
      recording.current.stopRequested = true;
      recording.current.stop?.();
    } else recognizer.current?.stop();
  }

  function startMicrophone() {
    if (busy || recording.current || recognizer.current || !active) return;
    stop();
    setError("");
    setInterim("");
    setLevel(0);
    if (!remote) { startBrowserRecognition(); return; }
    const session: RecordingSession = { controller: new AbortController() };
    recording.current = session;
    const { signal } = session.controller;
    const failed = (reason: unknown) => {
      if (signal.aborted || recording.current !== session) return;
      recording.current = undefined;
      setListening(false);
      setProcessing(false);
      if (permissionDenied(reason)) setError(denied);
      else if (SpeechRecognition) startBrowserRecognition();
      else setError("Não foi possível transcrever. Você pode digitar a pergunta.");
    };
    setListening(true);
    void startRecording({ signal, onLevel: setLevel, onError: failed, onFinish: async (audio) => {
      if (signal.aborted || recording.current !== session) return;
      setListening(false);
      setProcessing(true);
      try {
        const text = await transcribe(audio, signal);
        if (signal.aborted || recording.current !== session) return;
        recording.current = undefined;
        setProcessing(false);
        if (text && current.current.active) current.current.onTranscript(text);
        else if (!text) setError("Não detectamos fala. Tente novamente ou digite a pergunta.");
      } catch (reason) { failed(reason); }
    } }).then((finish) => { session.stop = finish; if (session.stopRequested) finish(); }, failed);
  }

  function toggleMicrophone() {
    if (held.current) { held.current = false; return; }
    if (recording.current || recognizer.current) stopMicrophone();
    else startMicrophone();
  }

  return <div className="voice-tools">
    {(remote || SpeechRecognition) ? <button type="button" className="btn btn-outline voice-mic"
      disabled={processing || (busy && !listening)} onClick={toggleMicrophone} aria-pressed={listening}
      title="Toque para começar ou mantenha pressionado para falar"
      onPointerDown={(event) => {
        held.current = false;
        if (!event.isPrimary || event.button !== 0 || listening) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        hold.current = window.setTimeout(() => { held.current = true; startMicrophone(); }, 250);
      }}
      onPointerUp={() => { clearTimeout(hold.current); if (held.current) stopMicrophone(); }}
      onPointerCancel={() => { clearTimeout(hold.current); if (held.current) stopMicrophone(); held.current = false; }}
      onClickCapture={(event) => { if (event.detail === 0) held.current = false; }}>
      <Mic size={15} aria-hidden="true" /> {listening ? "Ouvindo…" : "Usar microfone"}
    </button> : <span className="muted" title="Este navegador não oferece reconhecimento de voz.">Só texto neste navegador</span>}
    {available && <button type="button" className="btn btn-quiet" onClick={toggleReading} aria-pressed={reading}><Volume2 size={15} aria-hidden="true" /> Ler respostas</button>}
    {speaking && <button type="button" className="btn btn-quiet" onClick={stop}><Square size={13} aria-hidden="true" /> Parar leitura</button>}
    {listening && remote && <meter min={0} max={1} value={level} aria-label="Nível do microfone" />}
    <div className="voice-status" role="status">{error || interim || (processing ? "Transcrevendo…" : listening ? "Ouvindo… fale sua pergunta." : "")}</div>
  </div>;
}
