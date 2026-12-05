import { http } from "../http";
import type { Food, FoodInput, FoodList, FoodPatch } from "../types";

export type FoodScope = "all" | "global" | "mine";

export const foodsApi = {
  search: (params: { q?: string; scope?: FoodScope; limit?: number; offset?: number }, signal?: AbortSignal) =>
    http.get<FoodList>("/foods", { query: params, signal }),
  get: (id: string) => http.get<Food>(`/foods/${id}`),
  create: (body: FoodInput) => http.post<Food>("/foods", body),
  update: (id: string, body: FoodPatch) => http.patch<Food>(`/foods/${id}`, body),
  remove: (id: string) => http.delete(`/foods/${id}`),
};
