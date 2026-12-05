import { http } from "../http";
import type { Activity, Exercise, ExerciseInput, ExerciseList, ExercisePatch } from "../types";

export const exerciseApi = {
  activities: (signal?: AbortSignal) => http.get<Activity[]>("/exercise/activities", { signal }),
  list: (params: { start_date?: string; end_date?: string; limit?: number; offset?: number } = {}, signal?: AbortSignal) =>
    http.get<ExerciseList>("/exercise", { query: params, signal }),
  create: (body: ExerciseInput) => http.post<Exercise>("/exercise", body),
  update: (id: string, body: ExercisePatch) => http.patch<Exercise>(`/exercise/${id}`, body),
  remove: (id: string) => http.delete(`/exercise/${id}`),
};
