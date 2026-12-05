import { Plate } from "./Plate";

/** Shown while the session is being restored. A plate filling, not a spinner. */
export function Splash() {
  return (
    <div className="splash" role="status" aria-label="Loading NutriBot">
      <Plate
        className="splash__plate"
        label="Loading"
        data={{
          calories: { value: 1, target: 1 },
          protein: { value: 1, target: 1 },
          carbs: { value: 1, target: 1 },
          fat: { value: 1, target: 1 },
        }}
      />
    </div>
  );
}
