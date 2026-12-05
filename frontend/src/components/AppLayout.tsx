import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { authApi, describeError } from "@/api";
import { useAuth } from "@/auth/AuthProvider";
import { initials } from "@/lib/format";
import { Button } from "./Button";
import { useToast } from "./Toast";
import { Wordmark } from "./Wordmark";

const NAV = [
  { to: "/today", label: "Today" },
  { to: "/diary", label: "Diary" },
  { to: "/foods", label: "Foods" },
  { to: "/movement", label: "Movement" },
  { to: "/weight", label: "Weight" },
] as const;

export function AppLayout() {
  const { user, signOut } = useAuth();
  const location = useLocation();
  const mainRef = useRef<HTMLElement>(null);
  const first = useRef(true);

  // On every route change move focus to the page, so keyboard and screen-reader users start at
  // the top of the new content instead of on a link that no longer exists.
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    mainRef.current?.focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
  }, [location.pathname]);

  if (!user) return null;
  return (
    <div className="shell">
      <a className="skip-link" href="#main" onClick={() => mainRef.current?.focus()}>
        Skip to content
      </a>
      <header className="bar">
        <Wordmark to="/today" />
        <nav className="bar__nav" aria-label="Main">
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} className="bar__link">
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="bar__end">
          <NavLink to="/you" className="avatar">
            <span aria-hidden="true">{initials(user.full_name, user.email)}</span>
            <span className="sr-only">Your account, {user.full_name ?? user.email}</span>
          </NavLink>
          <Button size="sm" className="bar__signout" onClick={() => void signOut()}>
            Sign out
          </Button>
        </div>
      </header>
      {!user.is_verified && <VerifyBanner email={user.email} />}
      <main id="main" ref={mainRef} tabIndex={-1} className="shell__main">
        <Outlet />
      </main>
      <nav className="tabs" aria-label="Main">
        {NAV.map((item) => (
          <NavLink key={item.to} to={item.to} className="tabs__link">
            {item.label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

function VerifyBanner({ email }: { email: string }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  return (
    <div className="banner" role="region" aria-label="Confirm your email">
      <p>
        {sent ? "A new confirmation link is on its way to " : "Please confirm your email. We sent a link to "}
        <strong>{email}</strong>.
      </p>
      {!sent && (
        <Button
          size="sm"
          loading={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await authApi.resendVerification();
              setSent(true);
              toast.show("Confirmation link sent");
            } catch (error) {
              toast.error(describeError(error));
            } finally {
              setBusy(false);
            }
          }}
        >
          Resend the link
        </Button>
      )}
    </div>
  );
}
