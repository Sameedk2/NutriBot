import { http } from "../http";
import type { DailySummary, Dashboard } from "../types";

export const summaryApi = {
  daily: (date?: string, signal?: AbortSignal) => http.get<DailySummary>("/summary/daily", { query: { date }, signal }),
  dashboard: (params: { date?: string; week_days?: number; weight_days?: number } = {}, signal?: AbortSignal) =>
    http.get<Dashboard>("/dashboard", { query: params, signal }),
};
