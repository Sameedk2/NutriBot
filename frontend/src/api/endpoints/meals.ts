import { http } from "../http";
import type { Meal, MealInput, MealList, MealPatch } from "../types";

export const mealsApi = {
  list: (params: { start_date?: string; end_date?: string; limit?: number; offset?: number }, signal?: AbortSignal) =>
    http.get<MealList>("/meals", { query: params, signal }),
  create: (body: MealInput) => http.post<Meal>("/meals", body),
  update: (id: string, body: MealPatch) => http.patch<Meal>(`/meals/${id}`, body),
  remove: (id: string) => http.delete(`/meals/${id}`),
};
