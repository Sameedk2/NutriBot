import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Link, type LinkProps } from "react-router-dom";

type Variant = "default" | "primary" | "dark" | "onfield" | "danger" | "text";
type Size = "sm" | "md" | "lg";

interface Common {
  variant?: Variant;
  size?: Size;
  block?: boolean;
  /** Shows the pulsing dots and blocks clicks while a request is in flight. */
  loading?: boolean;
  arrow?: boolean;
  children?: ReactNode;
}

const cls = (v: Variant, s: Size, block?: boolean, extra?: string) =>
  ["btn", v !== "default" && `btn--${v}`, s !== "md" && `btn--${s}`, block && "btn--block", extra].filter(Boolean).join(" ");

export const Button = forwardRef<HTMLButtonElement, Common & ButtonHTMLAttributes<HTMLButtonElement>>(function Button(
  { variant = "default", size = "md", block, loading, arrow, children, className, disabled, type = "button", ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      className={cls(variant, size, block, className)}
      disabled={disabled}
      aria-busy={loading || undefined}
      {...rest}
      onClick={loading ? (e) => e.preventDefault() : rest.onClick}
    >
      {loading && (
        <span className="dots" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
      )}
      {children}
      {arrow && !loading && (
        <span className="btn__arrow" aria-hidden="true">
          →
        </span>
      )}
    </button>
  );
});

export function LinkButton({
  variant = "default",
  size = "md",
  block,
  arrow,
  children,
  className,
  ...rest
}: Common & LinkProps) {
  return (
    <Link className={cls(variant, size, block, className)} {...rest}>
      {children}
      {arrow && (
        <span className="btn__arrow" aria-hidden="true">
          →
        </span>
      )}
    </Link>
  );
}
