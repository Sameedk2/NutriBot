import { useCountUp } from "@/lib/useCountUp";

/** A big reading that counts up. Screen readers get the final value, never the tween. */
export function Num({
  value,
  format,
  className = "num",
}: {
  value: number;
  format: (n: number) => string;
  className?: string;
}) {
  const shown = useCountUp(value);
  return (
    <span className={className}>
      <span aria-hidden="true">{format(shown)}</span>
      <span className="sr-only">{format(value)}</span>
    </span>
  );
}
