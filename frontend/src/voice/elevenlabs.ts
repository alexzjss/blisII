import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, apiResponse } from "../api";

type VoiceStatus = { elevenlabs: boolean; voz: string };
const mimes = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4", "audio/webm", "audio/ogg", "audio/wav"];
const maxBytes = 10_000_000;
const unavailable = { elevenlabs: false, voz: "" };
const silentAudio = "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQQAAACAgICA";

export function useVoiceStatus(enabled: boolean) {
  return useQuery({
    queryKey: ["voz", "status"], enabled, retry: false, staleTime: 60_000,
    queryFn: async ({ signal }) => {
      try { return await api<VoiceStatus>("/voz/status", { signal }); }
      catch { return unavailable; }
    },
  }).data ?? unavailable;
}

function recordingMime() {
  return typeof MediaRecorder !== "undefined" && mimes.find((mime) => MediaRecorder.isTypeSupported(mime));
}

export function canRecord() {
  return typeof navigator.mediaDevices?.getUserMedia === "function" && Boolean(recordingMime());
}

export function permissionDenied(error: unknown) {
  return error instanceof DOMException && ["NotAllowedError", "PermissionDeniedError", "SecurityError"].includes(error.name);
}

export async function transcribe(audio: Blob, signal: AbortSignal) {
  const form = new FormData();
  const extension = audio.type.split(/[\/;]/)[1] || "webm";
  form.append("audio", audio, `gravacao.${extension}`);
  return (await api<{ texto: string }>("/voz/stt", { method: "POST", body: form, signal })).texto.trim();
}

export async function startRecording({ signal, onLevel, onFinish, onError }: {
  signal: AbortSignal; onLevel: (level: number) => void; onFinish: (audio: Blob) => void; onError: (error: unknown) => void;
}) {
  const mimeType = recordingMime();
  if (!mimeType) throw new Error("Formato de gravação indisponível.");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const chunks: Blob[] = [];
  let bytes = 0;
  let context: AudioContext | undefined;
  let frame = 0;
  let timeout = 0;
  let cancelled = false;
  let recorder: MediaRecorder | undefined;
  const cleanup = () => {
    stream.getTracks().forEach((track) => track.stop());
    cancelAnimationFrame(frame);
    window.clearTimeout(timeout);
    if (context && context.state !== "closed") void context.close().catch(() => {});
    signal.removeEventListener("abort", abort);
  };
  const stop = () => { if (recorder?.state === "recording") recorder.stop(); };
  const abort = () => { cancelled = true; stop(); cleanup(); };
  try {
    if (signal.aborted) throw new DOMException("Gravação cancelada.", "AbortError");
    signal.addEventListener("abort", abort, { once: true });
    recorder = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 64_000 });
    recorder.ondataavailable = ({ data }) => {
      bytes += data.size;
      if (bytes > maxBytes) { abort(); onError(new Error("A gravação excedeu 10 MB.")); }
      else if (data.size) chunks.push(data);
    };
    recorder.onerror = (event) => { abort(); onError(event); };
    recorder.onstop = () => {
      cleanup();
      if (!cancelled) onFinish(new Blob(chunks, { type: recorder?.mimeType || mimeType }));
    };
    recorder.start(250);
    timeout = window.setTimeout(stop, 60_000);
    const Audio = window.AudioContext || (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (Audio) {
      try {
        context = new Audio();
        void context.resume().catch(() => {});
        const analyser = context.createAnalyser();
        analyser.fftSize = 512;
        context.createMediaStreamSource(stream).connect(analyser);
        const samples = new Float32Array(analyser.fftSize);
        let lastSound = performance.now();
        let lastMeter = 0;
        const sample = (now: number) => {
          if (recorder?.state !== "recording") return;
          analyser.getFloatTimeDomainData(samples);
          const rms = Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length);
          if (rms >= .018) lastSound = now;
          if (now - lastMeter > 80) { onLevel(Math.min(1, rms * 6)); lastMeter = now; }
          if (context?.state === "running" && now - lastSound >= 1_500) stop();
          else frame = requestAnimationFrame(sample);
        };
        frame = requestAnimationFrame(sample);
      } catch { /* Recording is still available without audio analysis. */ }
    }
    return stop;
  } catch (error) { abort(); throw error; }
}

function speakableTables(text: string) {
  const lines = text.split(/\r?\n/).map((original) => {
    const prefix = /^(?: {0,3}>[ \t]?)+/.exec(original)?.[0] ?? "";
    return { original, content: original.slice(prefix.length), depth: prefix.replace(/[^>]/g, "").length };
  });
  const separator = /^\s*\|?\s*:?-+:?(?:\s*\|\s*:?-+:?)*\s*\|?\s*$/;
  const blockStart = /^ {0,3}(?:#{1,6}(?:\s|$)|(?:[-+*]|\d{1,9}[.)])[ \t]|`{3,}|~{3,}|(?:[-*_][ \t]*){3,}$)/;
  const row = (line: string) => line.trim().replace(/^\||\|$/g, "")
    .split(/(?<!\\)\|/).map((cell) => cell.trim().replace(/\\\|/g, "|")).filter(Boolean).join("; ");
  const result: string[] = [];
  for (let index = 0; index < lines.length; index++) {
    const { original, content, depth } = lines[index];
    const divider = lines[index + 1];
    if (!content.includes("|") || divider?.depth !== depth || !divider.content.includes("|") || !separator.test(divider.content)) {
      result.push(original);
      continue;
    }
    const rows = [row(content)];
    index++;
    while (index + 1 < lines.length) {
      const next = lines[index + 1];
      if (next.depth !== depth || !next.content.trim() || blockStart.test(next.content)) break;
      rows.push(row(next.content));
      index++;
    }
    result.push(rows.filter(Boolean).join(". ") + ".");
  }
  return result.join("\n");
}

export function spokenText(text: string) {
  return speakableTables(text.replace(/\[\[(?:fonte|cita[cç][aã]o|extern[ao]):[^\]]*\]\]/gi, ""))
    .replace(/\[([^\]]+)\]\((?:[^()]+|\([^()]*\))*\)/g, "$1")
    .replace(/!\[([^\]]*)\]/g, "$1")
    .replace(/^\s{0,3}(?:>\s*|[-+]\s+|#{1,6}\s+)/gm, "")
    .replace(/[*_`#]/g, "").replace(/\s+/g, " ").trim();
}

export function speechChunks(text: string, limit = 2500) {
  const points = Array.from(spokenText(text));
  const chunks: string[] = [];
  for (let offset = 0; offset < points.length;) {
    let end = offset;
    let length = 0;
    let boundary = offset;
    while (end < points.length && length + points[end].length <= limit) {
      length += points[end].length;
      if (points[end] === " ") boundary = end + 1;
      end++;
    }
    if (end === offset) end++;
    if (end < points.length && boundary > offset + (end - offset) / 2) end = boundary;
    chunks.push(points.slice(offset, end).join("").trim());
    offset = end;
  }
  return chunks.filter(Boolean);
}

function streamingChunks(text: string) {
  const clean = spokenText(text);
  const firstSentence = /^.{1,2499}?[.!?…](?=\s|$)/u.exec(clean)?.[0];
  if (firstSentence && firstSentence.length <= 2500 && firstSentence.length < clean.length) {
    return [firstSentence, ...speechChunks(clean.slice(firstSentence.length))];
  }
  return speechChunks(clean);
}

async function fetchAudio(texto: string, signal: AbortSignal) {
  try {
    const response = await apiResponse("/voz/tts", { method: "POST", body: JSON.stringify({ texto }), signal });
    return await response.blob();
  } catch {
    return null;
  }
}

function playAudio(audio: HTMLAudioElement, blob: Blob, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) { reject(signal.reason); return; }
    const url = URL.createObjectURL(blob);
    audio.src = url;
    const settle = (error?: unknown) => {
      audio.onended = audio.onerror = null;
      signal.removeEventListener("abort", abort);
      if (error) audio.pause();
      audio.removeAttribute("src");
      URL.revokeObjectURL(url);
      error ? reject(error) : resolve();
    };
    const abort = () => settle(signal.reason);
    signal.addEventListener("abort", abort, { once: true });
    audio.onended = () => settle();
    audio.onerror = () => settle(new Error("Áudio indisponível."));
    void audio.play().catch(settle);
  });
}

function speakLocally(text: string, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) { reject(signal.reason); return; }
    const synthesis = window.speechSynthesis;
    if (!synthesis || typeof SpeechSynthesisUtterance === "undefined") { reject(new Error("Leitura indisponível.")); return; }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "pt-BR";
    utterance.voice = synthesis.getVoices().find((voice) => voice.lang.toLowerCase() === "pt-br") ?? null;
    const settle = (error?: unknown) => {
      signal.removeEventListener("abort", abort);
      utterance.onend = utterance.onerror = null;
      error ? reject(error) : resolve();
    };
    const abort = () => { settle(signal.reason); synthesis.cancel(); };
    signal.addEventListener("abort", abort, { once: true });
    utterance.onend = () => settle();
    utterance.onerror = (event) => settle(event);
    synthesis.speak(utterance);
  });
}

export function useVoicePlayer(authenticated: boolean) {
  const { elevenlabs } = useVoiceStatus(authenticated);
  const controller = useRef<AbortController>();
  const audio = useRef<HTMLAudioElement>();
  const prepared = useRef(false);
  const [speaking, setSpeaking] = useState(false);
  const prepare = useCallback(() => {
    if (!authenticated || !elevenlabs || prepared.current || controller.current) return;
    const player = audio.current ??= document.createElement("audio");
    player.src = silentAudio;
    prepared.current = true;
    void player.play().catch(() => { prepared.current = false; });
  }, [authenticated, elevenlabs]);
  const stop = useCallback(() => {
    controller.current?.abort();
    controller.current = undefined;
    setSpeaking(false);
  }, []);
  useEffect(() => () => {
    controller.current?.abort();
    audio.current?.pause();
  }, []);
  const play = useCallback(async (text: string) => {
    stop();
    const chunks = streamingChunks(text);
    if (!chunks.length) return;
    const session = new AbortController();
    controller.current = session;
    setSpeaking(true);
    let useRemote = authenticated && elevenlabs;
    let pending = useRemote ? fetchAudio(chunks[0], session.signal) : null;
    try {
      for (const [index, chunk] of chunks.entries()) {
        if (useRemote) {
          try {
            const blob = await pending;
            if (!blob || session.signal.aborted) throw new Error("Áudio indisponível.");
            const playback = playAudio(audio.current ??= document.createElement("audio"), blob, session.signal);
            pending = chunks[index + 1] ? fetchAudio(chunks[index + 1], session.signal) : null;
            await playback;
            continue;
          } catch (error) {
            if (session.signal.aborted) throw error;
            useRemote = false;
          }
        }
        for (const part of speechChunks(chunk, 230)) await speakLocally(part, session.signal);
      }
    } catch {
      if (!session.signal.aborted) return "unavailable";
    } finally {
      if (controller.current === session) { controller.current = undefined; setSpeaking(false); }
    }
  }, [authenticated, elevenlabs, stop]);
  return { play, stop, prepare, speaking, available: (authenticated && elevenlabs) || Boolean(window.speechSynthesis) };
}
