export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
  }
}

export async function apiResponse(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api${path}`, { ...init, headers, credentials: "same-origin" });
  if (!response.ok) {
    const message = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof message.detail === "string" ? message.detail : "Não foi possível concluir esta ação.");
  }
  return response;
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await apiResponse(path, init);
  if (response.status === 204) return undefined as T;
  return response.json();
}

export async function downloadApi(path: string, filename: string) {
  const response = await apiResponse(path);
  if (response.headers.get("Content-Type")?.includes("text/html")) throw new ApiError(404, "Este download ainda não está disponível.");
  const href = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = href;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(href), 1000);
}

const calendarDate = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" });
export const moneyDate = (date?: string | null) =>
  date ? calendarDate.format(new Date(`${date.slice(0, 10)}T12:00:00Z`)) : "—";

export const formatDatesInText = (text: string) =>
  text.replace(/(^|[^\p{L}\p{N}_./-])(\d{4})-(\d{2})-(\d{2})(?![\p{L}\p{N}_/-]|\.[\p{L}\p{N}])/gu, "$1$4/$3/$2");

export const categoryNames: Record<string, string> = {
  renovacao: "Renovação",
  aviso_nao_renovacao: "Aviso de não renovação",
  vigencia: "Vigência",
  rescisao: "Rescisão",
  limitacao_responsabilidade: "Limitação de responsabilidade",
};

const categoryKeys = new RegExp(`(^|[^\\p{L}\\p{N}_./-])(${Object.keys(categoryNames).join("|")})(?![\\p{L}\\p{N}_/-]|\\.[\\p{L}\\p{N}])`, "gu");
export const labelCategories = (text: string) => text.replace(categoryKeys, (_, prefix, key) => prefix + categoryNames[key]);
