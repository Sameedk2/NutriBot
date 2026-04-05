/**
 * Shared TypeScript interfaces for NutriBot Pro
 * These types mirror the backend Pydantic schemas
 */

// User Types
export interface User {
  id: number;
  email: string;
  first_name?: string;
  last_name?: string;
  goals: UserGoals;
  created_at: string;
  updated_at: string;
}

export interface UserGoals {
  calories: number;
  protein: number;
  carbs: number;
  fat: number;
  water_ml: number;
}

export interface UserCreateInput {
  email: string;
  password: string;
  first_name?: string;
  last_name?: string;
}

export interface UserLoginInput {
  email: string;
  password: string;
}

// Nutrition Log Types
export type LogType = 'food' | 'water' | 'exercise';

export interface BaseNutritionLog {
  id: number;
  type: LogType;
  user_id: number;
  log_date: string;
  name: string;
  calories?: number;
  created_at: string;
  updated_at: string;
}

export interface FoodLog extends BaseNutritionLog {
  type: 'food';
  protein_g?: number;
  carbs_g?: number;
  fat_g?: number;
  serving_size?: number;
  serving_unit?: string;
  meal_type: 'breakfast' | 'lunch' | 'dinner' | 'snack';
}

export interface WaterLog extends BaseNutritionLog {
  type: 'water';
  amount_ml: number;
}

export interface ExerciseLog extends BaseNutritionLog {
  type: 'exercise';
  duration_minutes?: number;
  exercise_type: 'cardio' | 'strength' | 'flexibility' | 'sport';
  intensity: 'low' | 'moderate' | 'high';
}

export type NutritionLog = FoodLog | WaterLog | ExerciseLog;

// Input Types
export interface FoodLogInput {
  name: string;
  calories: number;
  protein_g?: number;
  carbs_g?: number;
  fat_g?: number;
  serving_size?: number;
  serving_unit?: string;
  meal_type?: 'breakfast' | 'lunch' | 'dinner' | 'snack';
  log_date?: string;
}

export interface WaterLogInput {
  amount_ml: number;
  log_date?: string;
}

export interface ExerciseLogInput {
  name: string;
  calories: number;
  duration_minutes?: number;
  exercise_type?: 'cardio' | 'strength' | 'flexibility' | 'sport';
  intensity?: 'low' | 'moderate' | 'high';
  log_date?: string;
}

// Statistics Types
export interface MacroStats {
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  protein_goal: number;
  carbs_goal: number;
  fat_goal: number;
  protein_percentage: number;
  carbs_percentage: number;
  fat_percentage: number;
}

export interface DailyStats {
  date: string;
  calories_consumed: number;
  calories_burned: number;
  calories_goal: number;
  calories_remaining: number;
  water_ml: number;
  water_goal_ml: number;
  water_percentage: number;
  macros: MacroStats;
  food_entries: number;
  exercise_entries: number;
}

export interface WeeklyDay {
  date: string;
  calories_consumed: number;
  calories_burned: number;
  water_ml: number;
  is_goal_met: boolean;
}

export interface WeeklyStats {
  start_date: string;
  end_date: string;
  days: WeeklyDay[];
  avg_calories_consumed: number;
  avg_calories_burned: number;
  total_water_ml: number;
  goal_met_days: number;
  goal_percentage: number;
}

// Chat Types
export type IntentType = 'log_food' | 'log_water' | 'log_exercise' | 'query_stats' | 'general' | 'unknown';

export interface IntentData {
  food_name?: string;
  calories?: number;
  protein_g?: number;
  carbs_g?: number;
  fat_g?: number;
  amount_ml?: number;
  duration_minutes?: number;
  exercise_type?: string;
  meal_type?: string;
}

export interface IntentResult {
  intent: IntentType;
  confidence: number;
  data: IntentData;
  reply: string;
  requires_confirmation: boolean;
}

export interface ChatMessage {
  id: number;
  user_id: number;
  role: 'user' | 'assistant' | 'system';
  content: string;
  intent?: IntentType;
  structured_data?: string;
  session_id?: string;
  created_at: string;
}

export interface ChatMessageInput {
  message: string;
  session_id?: string;
  context?: Array<{ role: string; content: string }>;
}

export interface ChatMessageResponse {
  message: ChatMessage;
  ai_reply: string;
  action_taken?: string;
  action_success?: boolean;
  intent: IntentType;
  confidence: number;
  requires_confirmation: boolean;
}

export interface ChatSession {
  session_id: string;
  last_message_at: string;
  message_count: number;
}

// API Response Types
export interface ApiError {
  error: string;
  code: string;
  details?: unknown;
}

export interface PaginatedResponse<T> {
  data: T[];
  pagination: {
    total: number;
    limit: number;
    offset: number;
    has_more: boolean;
  };
}

export interface LogsResponse {
  logs: NutritionLog[];
  pagination: {
    total: number;
    limit: number;
    offset: number;
    has_more: boolean;
  };
}

// Health Check Types
export interface HealthStatus {
  status: 'ok' | 'degraded';
  timestamp: string;
  version: string;
  database?: {
    status: string;
    connected: boolean;
    error?: string;
  };
  ollama?: {
    status: string;
    model: string;
    available: boolean;
    latency_ms?: number;
    error?: string;
    circuit_state?: string;
  };
}

// UI State Types
export interface Toast {
  id: string;
  type: 'success' | 'error' | 'warning' | 'info';
  title: string;
  message?: string;
  duration?: number;
}

export interface LoadingState {
  isLoading: boolean;
  error: string | null;
}
