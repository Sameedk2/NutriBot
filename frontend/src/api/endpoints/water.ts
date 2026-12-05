import { http } from "../http";
import type { WaterDay, WaterEntry } from "../types";

export const waterApi = {
  day: (date?: string, signal?: AbortSignal) => http.get<WaterDay>("/water", { query: { date }, signal }),
  add: (body: { amount_ml: number; consumed_at?: string | null }) => http.post<WaterEntry>("/water", body),
  remove: (id: string) => http.delete(`/water/${id}`),
};
