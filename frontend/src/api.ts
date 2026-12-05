export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
  }
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api${path}`, { ...init, headers, credentials: "same-origin" });
  if (!response.ok) {
    const message = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof message.detail === "string" ? message.detail : "Não foi possível concluir esta ação.");
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

export const moneyDate = (date?: string | null) =>
  date ? new Intl.DateTimeFormat("pt-BR", { timeZone: "UTC" }).format(new Date(`${date.slice(0, 10)}T12:00:00Z`)) : "—";

export const categoryNames: Record<string, string> = {
  renovacao: "Renovação automática",
  aviso_nao_renovacao: "Aviso para não renovar",
  vigencia: "Vigência",
  rescisao: "Rescisão",
  limitacao_responsabilidade: "Limitação de responsabilidade",
};
