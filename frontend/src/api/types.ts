/** Friendly names for the generated OpenAPI types (src/api/schema.d.ts, `npm run api:types`). */
import type { components } from "./schema";

type S = components["schemas"];

export type User = S["UserRead"];
export type AuthResponse = S["AuthResponse"];
export type TokenPair = S["TokenPair"];

export type Profile = S["ProfileRead"];
export type ProfileInput = S["ProfileUpsertRequest"];
export type ProfilePatch = S["ProfilePatchRequest"];
export type ProfileFields = S["ProfileFields"];
export type Recommendation = S["RecommendationRead"];
export type ManualTargets = S["ManualTargetsInput"];
export type Advisory = S["AdvisoryRead"];
export type Sex = S["Sex"];
export type Goal = S["Goal"];
export type ActivityLevel = S["ActivityLevel"];
export type MacroTargets = S["MacroTargets"];

export type Food = S["FoodRead"];
export type FoodList = S["FoodList"];
export type FoodInput = S["FoodCreateRequest"];
export type FoodPatch = S["FoodUpdateRequest"];

export type Meal = S["MealRead"];
export type MealList = S["MealList"];
export type MealItem = S["MealItemRead"];
export type MealItemInput = S["MealItemInput"];
export type MealInput = S["MealCreateRequest"];
export type MealPatch = S["MealUpdateRequest"];
export type MealType = S["MealType"];
export type Nutrients = S["Nutrients"];

export type WaterDay = S["WaterDayRead"];
export type WaterEntry = S["WaterEntryRead"];
export type DailySummary = S["DailySummary"];

export type WeightEntry = S["WeightEntryRead"];
export type WeightList = S["WeightList"];
export type WeightTrend = S["WeightTrend"];
export type WeightPoint = S["WeightPoint"];

export type Activity = S["ActivityRead"];
export type Exercise = S["ExerciseRead"];
export type ExerciseList = S["ExerciseList"];
export type ExerciseInput = S["ExerciseCreateRequest"];
export type ExercisePatch = S["ExerciseUpdateRequest"];
export type ExerciseTotals = S["ExerciseTotals"];

export type Dashboard = S["Dashboard"];
export type WeekDay = S["WeekDay"];

export const MEAL_TYPES: readonly MealType[] = ["breakfast", "lunch", "dinner", "snack"];
