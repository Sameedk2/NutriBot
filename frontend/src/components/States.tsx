import type { ReactNode } from "react";
import { describeError, isApiError } from "@/api";
import { Button } from "./Button";

export function Skeleton({ w, h, className = "" }: { w?: string | number; h?: string | number; className?: string }) {
  return <span className={`skeleton ${className}`} style={{ width: w, height: h }} aria-hidden="true" />;
}

export function SkeletonLines({ rows = 3 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" style={{ display: "grid", gap: "0.6rem" }}>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} h="3.4rem" />
      ))}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="state">
      <h3 className="state__title">{title}</h3>
      {children && <p className="lead">{children}</p>}
      {action}
    </div>
  );
}

export function ErrorState({
  error,
  onRetry,
  title = "That didn't load",
}: {
  error: unknown;
  onRetry?: () => void;
  title?: string;
}) {
  return (
    <div className="state" role="alert">
      <h3 className="state__title">{title}</h3>
      <p className="lead">{describeError(error)}</p>
      {onRetry && (
        <Button variant="dark" onClick={onRetry}>
          Try again
        </Button>
      )}
      {isApiError(error) && error.requestId && <p className="state__ref">Reference {error.requestId}</p>}
    </div>
  );
}
