import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { ContractStage, Evidence, User } from "./extensionsApi";
import type { NoticeAdjustment } from "./ManualDates";

export type Rule = { value: any; status: string; evidence_count: number; evidence: Evidence[]; gap_reason?: string | null; calculation?: any; ajuste_manual?: NoticeAdjustment };
export type ContractRow = {
  id: number; company_id: number; code: string; supplier: string; title: string | null; end_date: string | null;
  deadline?: string | null; deadline_origem?: "manual" | "calculada"; stage?: ContractStage | null;
  rules: Record<string, Rule> & { atualizacao_em_revisao: boolean; alterado: boolean };
};
export type PortfolioCompany = { id: number; name: string };

export const reviewStatuses = ["aguardando_revisao", "revisao_necessaria"];
type Conclusion = { category: string; status: string; value: unknown; evidence?: Evidence[] };
export function hasCurrentPublication(finding: Conclusion, publications: Conclusion[] = []) {
  return publications.some((item) => item.status === "publicado" && item.category === finding.category &&
    JSON.stringify(item.value) === JSON.stringify(finding.value) &&
    JSON.stringify(item.evidence?.map((e) => e.id)) === JSON.stringify(finding.evidence?.map((e) => e.id)));
}
export function useWorkspacePortfolio(user: User) {
  return useQuery({
    queryKey: ["contracts", "workspace", user.id],
    queryFn: async () => {
      const companies = await api<PortfolioCompany[]>("/companies");
      const lists = await Promise.all(companies.map(({ id }) => api<ContractRow[]>(`/companies/${id}/contracts`)));
      return { companies, rows: lists.flat() };
    },
  });
}
