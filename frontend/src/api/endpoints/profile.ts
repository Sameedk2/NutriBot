import { http } from "../http";
import type { Profile, ProfileFields, ProfileInput, ProfilePatch, Recommendation } from "../types";

export const profileApi = {
  get: (signal?: AbortSignal) => http.get<Profile>("/profile", { signal }),
  save: (body: ProfileInput) => http.put<Profile>("/profile", body),
  patch: (body: ProfilePatch) => http.patch<Profile>("/profile", body),
  /** Pure calculation on the server: nothing is stored. Used for live previews. */
  recommend: (body: ProfileFields, signal?: AbortSignal) =>
    http.post<Recommendation>("/profile/recommend-targets", body, { signal }),
  applyRecommended: () => http.post<Profile>("/profile/apply-recommended-targets"),
};
