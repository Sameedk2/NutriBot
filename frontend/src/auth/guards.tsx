import { Navigate, Outlet, useLocation } from "react-router-dom";
import { Splash } from "@/components/Splash";
import { ErrorState } from "@/components/States";
import { useProfile } from "@/data/hooks";
import { useAuth } from "./AuthProvider";

/** Signed-in pages. Anonymous visitors are sent to /login and returned to where they were going. */
export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <Splash />;
  if (status === "anonymous") return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return <Outlet />;
}

/** Login / register pages. Signed-in people go straight to the app. */
export function AnonymousOnly() {
  const { status } = useAuth();
  if (status === "loading") return <Splash />;
  if (status === "authenticated") return <Navigate to="/today" replace />;
  return <Outlet />;
}

export function safeReturnPath(from: unknown): string {
  // Only same-site paths: never follow an attacker-supplied absolute URL after login.
  return typeof from === "string" && from.startsWith("/") && !from.startsWith("//") ? from : "/today";
}

/** The app proper needs a profile (targets, timezone). New accounts are sent to onboarding first. */
export function RequireProfile() {
  const profile = useProfile();
  if (profile.isPending) return <Splash />;
  if (profile.isError) {
    return (
      <div className="page">
        <ErrorState error={profile.error} onRetry={() => void profile.refetch()} />
      </div>
    );
  }
  if (profile.data === null) return <Navigate to="/welcome" replace />;
  return <Outlet />;
}
