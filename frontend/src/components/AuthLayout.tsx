import type { ReactNode } from "react";
import { Plate } from "./Plate";
import { Wordmark } from "./Wordmark";
import { useDocumentTitle } from "@/lib/hooks";
import { useReveal } from "@/lib/useReveal";

/**
 * Left: a field of dark green with the plate cropped by the edge and the page's one big sentence.
 * Right: the form on the ground colour. On a phone the field shrinks to a short band on top.
 */
export function AuthLayout({
  title,
  headline,
  children,
  fillTo = 0.62,
}: {
  title: string;
  headline: string;
  children: ReactNode;
  fillTo?: number;
}) {
  useDocumentTitle(title);
  const ref = useReveal<HTMLDivElement>();
  const bowl = { value: fillTo, target: 1 };
  return (
    <div className="auth" ref={ref}>
      <a className="skip-link" href="#main">
        Skip to the form
      </a>
      <aside className="auth__field on-field">
        <Wordmark className="auth__brand" />
        <Plate
          className="auth__plate"
          label="A thali: three small bowls and a centre well, partly filled"
          data={{ calories: bowl, protein: { value: fillTo + 0.1, target: 1 }, carbs: { value: fillTo - 0.2, target: 1 }, fat: { value: fillTo - 0.35, target: 1 } }}
        />
        <p className="auth__headline" data-reveal style={{ "--i": 1 } as React.CSSProperties} aria-hidden="true">
          {headline}
        </p>
      </aside>
      <main className="auth__main" id="main" tabIndex={-1}>
        <div className="auth__panel">{children}</div>
      </main>
    </div>
  );
}

export function AuthHeading({ children, lead }: { children: ReactNode; lead?: ReactNode }) {
  return (
    <header className="auth__heading" data-reveal>
      <h1>{children}</h1>
      {lead && <p className="lead">{lead}</p>}
    </header>
  );
}
