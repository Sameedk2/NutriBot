import { http } from "../http";
import type { User } from "../types";

export const usersApi = {
  me: (signal?: AbortSignal) => http.get<User>("/users/me", { signal }),
  update: (body: { full_name: string | null }) => http.patch<User>("/users/me", body),
};
