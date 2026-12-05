import { http } from "../http";
import type { WeightEntry, WeightList, WeightTrend } from "../types";

export const weightApi = {
  list: (params: { start_date?: string; end_date?: string; limit?: number; offset?: number } = {}, signal?: AbortSignal) =>
    http.get<WeightList>("/weight", { query: params, signal }),
  trend: (days: number, signal?: AbortSignal) => http.get<WeightTrend>("/weight/trend", { query: { days }, signal }),
  log: (body: { weight_kg: number; recorded_at?: string | null }) => http.post<WeightEntry>("/weight", body),
  update: (id: string, body: { weight_kg?: number; recorded_at?: string | null }) =>
    http.patch<WeightEntry>(`/weight/${id}`, body),
  remove: (id: string) => http.delete(`/weight/${id}`),
};
