import { ApiError } from "./api";

export type DemoRole = "admin" | "helena" | "aurora" | "horizonte";
export const demoEmails: Record<DemoRole, string> = {
  admin: "admin@klauz.demo",
  helena: "helena@klauz.demo",
  aurora: "compras@aurora.demo",
  horizonte: "juridico@horizonte.demo",
};

export const jsonPost = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export function makeDemoApi(signal: AbortSignal) {
  const tokens = new Map<DemoRole, string>();
  async function request(path: string, init: RequestInit = {}, token?: string) {
    const headers = new Headers(init.headers);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const response = await fetch(path, { ...init, headers, signal, credentials: "omit" });
    if (!response.ok) {
      const error = await response.json().catch(() => null);
      throw new ApiError(response.status, typeof error?.detail === "string" ? error.detail : `A API retornou HTTP ${response.status}.`);
    }
    return response;
  }
  async function tokenFor(role: DemoRole) {
    const previous = tokens.get(role);
    if (previous) return previous;
    const login = await request("/api/auth/login", jsonPost({ email: demoEmails[role], password: "klauz2026" }));
    const body = await login.json();
    const token = body.access_token || body.token;
    if (typeof token !== "string" || !token.trim()) throw new Error("Login da demo não retornou token");
    tokens.set(role, token);
    return token;
  }
  async function response(role: DemoRole, path: string, init?: RequestInit) {
    try {
      return await request(`/api${path}`, init, await tokenFor(role));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) tokens.delete(role);
      throw error;
    }
  }
  return {
    signal,
    response,
    async json<T>(role: DemoRole, path: string, init?: RequestInit): Promise<T> {
      return (await response(role, path, init)).json();
    },
    rpc: (token: string, body: unknown) => request("/mcp", {
      ...jsonPost(body),
      headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream" },
    }, token),
  };
}

export function delay(ms: number, signal?: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal?.aborted) { reject(signal.reason); return; }
    const timer = window.setTimeout(() => { signal?.removeEventListener("abort", abort); resolve(); }, ms);
    function abort() { window.clearTimeout(timer); reject(signal?.reason); }
    signal?.addEventListener("abort", abort, { once: true });
  });
}

export async function readZipManifest(blob: Blob): Promise<{ escopo: string; arquivos: { caminho: string; sha256: string }[] }> {
  const view = new DataView(await blob.arrayBuffer());
  const u16 = (at: number) => view.getUint16(at, true);
  const u32 = (at: number) => view.getUint32(at, true);
  const bytes = (at: number, size: number) => new Uint8Array(view.buffer, at, size);
  const decoder = new TextDecoder();
  let end = view.byteLength - 22;
  const minimum = Math.max(0, end - 65535);
  while (end >= minimum && (u32(end) !== 0x06054b50 || end + 22 + u16(end + 20) !== view.byteLength)) end--;
  if (end < minimum) throw new Error("Arquivo recebido não é um ZIP válido.");
  let entry = u32(end + 16);
  for (let i = 0; i < u16(end + 10); i++) {
    if (u32(entry) !== 0x02014b50) break;
    const nameSize = u16(entry + 28);
    if (decoder.decode(bytes(entry + 46, nameSize)) === "manifest.json") {
      const local = u32(entry + 42);
      if (u32(local) !== 0x04034b50) break;
      const contents = bytes(local + 30 + u16(local + 26) + u16(local + 28), u32(entry + 20));
      if (u16(entry + 10) === 0) return JSON.parse(decoder.decode(contents));
      if (u16(entry + 10) !== 8) throw new Error("Compressão do manifesto não suportada.");
      return new Response(new Blob([contents]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).json();
    }
    entry += 46 + nameSize + u16(entry + 30) + u16(entry + 32);
  }
  throw new Error("O ZIP não contém manifest.json.");
}
