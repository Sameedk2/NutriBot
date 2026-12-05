import { useEffect, useId, useState } from "react";

export interface BowlValue {
  /** How much has been eaten. */
  value: number;
  /** The daily target; null when there isn't one (the bowl stays empty). */
  target: number | null;
}

export interface PlateData {
  calories: BowlValue;
  protein: BowlValue;
  carbs: BowlValue;
  fat: BowlValue;
}

type BowlKey = "protein" | "carbs" | "fat";

const BOWLS: { key: BowlKey; cx: number; cy: number; colour: string; label: string }[] = [
  { key: "protein", cx: 200, cy: 92, colour: "var(--protein)", label: "Protein" },
  { key: "carbs", cx: 293.5, cy: 254, colour: "var(--carbs)", label: "Carbs" },
  { key: "fat", cx: 106.5, cy: 254, colour: "var(--fat)", label: "Fat" },
];

const fraction = (v: BowlValue) => (v.target && v.target > 0 ? Math.min(1, Math.max(0, v.value / v.target)) : 0);
const over = (v: BowlValue) => Boolean(v.target && v.target > 0 && v.value / v.target > 1.1);

/**
 * The day as a thali: three small bowls (protein, carbs, fat) and the centre well (calories) that
 * fill as the day is eaten. Fill is a transform on a clipped rectangle, so it animates cheaply and
 * the true numbers live in the accessible name and in the text next to the plate.
 */
export function Plate({
  data,
  label,
  className = "",
  activeBowl,
  onBowl,
}: {
  data: PlateData;
  label: string;
  className?: string;
  /** Landing page: bowls become buttons that report which one was chosen. */
  activeBowl?: BowlKey | null;
  onBowl?: (key: BowlKey) => void;
}) {
  const uid = useId().replace(/:/g, "");
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(id);
  }, []);

  const calFrac = fraction(data.calories);
  const calOver = over(data.calories);

  return (
    <svg viewBox="0 0 400 400" role={onBowl ? "group" : "img"} aria-label={label} className={`plate ${ready ? "plate--ready" : ""} ${className}`}>
      <defs>
        {BOWLS.map((b) => (
          <clipPath id={`${uid}-${b.key}`} key={b.key}>
            <circle cx={b.cx} cy={b.cy} r="45" />
          </clipPath>
        ))}
        <clipPath id={`${uid}-cal`}>
          <circle cx="200" cy="200" r="38" />
        </clipPath>
      </defs>

      <circle cx="200" cy="200" r="198" className="plate__rim" />
      <circle cx="200" cy="200" r="184" className="plate__roll" />
      <circle cx="200" cy="200" r="170" className="plate__face" />

      {BOWLS.map((b, i) => {
        const v = data[b.key];
        const f = fraction(v);
        const interactive = Boolean(onBowl);
        const active = activeBowl === b.key;
        const body = (
          <>
            <circle cx={b.cx} cy={b.cy} r="58" className={`plate__bowl ${over(v) ? "plate__bowl--over" : ""} ${active ? "plate__bowl--active" : ""}`} />
            <circle cx={b.cx} cy={b.cy} r="45" className="plate__well" />
            <g clipPath={`url(#${uid}-${b.key})`}>
              <rect
                x={b.cx - 46}
                y={b.cy - 46}
                width="92"
                height="92"
                fill={b.colour}
                className="plate__fill"
                style={{ transform: `scaleY(${ready ? Math.max(f, 0.001) : 0.001})`, transitionDelay: `${220 + i * 140}ms` }}
              />
            </g>
          </>
        );
        return interactive ? (
          <g
            key={b.key}
            role="button"
            tabIndex={0}
            aria-pressed={active}
            aria-label={`${b.label}: show details`}
            className="plate__hit"
            onClick={() => onBowl?.(b.key)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onBowl?.(b.key);
              }
            }}
          >
            {body}
          </g>
        ) : (
          <g key={b.key}>{body}</g>
        );
      })}

      <circle cx="200" cy="200" r="46" className={`plate__bowl ${calOver ? "plate__bowl--over" : ""}`} />
      <circle cx="200" cy="200" r="38" className="plate__well" />
      <g clipPath={`url(#${uid}-cal)`}>
        <rect
          x="160"
          y="160"
          width="80"
          height="80"
          className={`plate__fill ${calOver ? "plate__fill--over" : "plate__fill--cal"}`}
          style={{ transform: `scaleY(${ready ? Math.max(calFrac, 0.001) : 0.001})`, transitionDelay: "60ms" }}
        />
      </g>
    </svg>
  );
}

/** A tumbler for water. Same language as the plate: a flat fill that rises. */
export function Glass({ fraction: f, label, className = "" }: { fraction: number; label: string; className?: string }) {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(id);
  }, []);
  const uid = useId().replace(/:/g, "");
  const clamped = Math.min(1, Math.max(0, f));
  return (
    <svg viewBox="0 0 120 180" role="img" aria-label={label} className={`glass ${className}`}>
      <defs>
        <clipPath id={`${uid}-g`}>
          <path d="M16 8h88l-10 164H26z" />
        </clipPath>
      </defs>
      <path d="M10 2h100l-12 176H22z" className="glass__body" />
      <path d="M16 8h88l-10 164H26z" className="plate__well" />
      <g clipPath={`url(#${uid}-g)`}>
        <rect
          x="0"
          y="0"
          width="120"
          height="180"
          className="glass__fill"
          style={{ transform: `scaleY(${ready ? Math.max(clamped, 0.001) : 0.001})`, transitionDelay: "200ms" }}
        />
      </g>
    </svg>
  );
}
