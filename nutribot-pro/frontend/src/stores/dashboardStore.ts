/**
 * Dashboard Store - Zustand
 * Manages dashboard statistics and nutrition data
 */
import { create } from 'zustand'
import { devtools } from 'zustand/middleware'

import { nutritionApi } from '@/lib/api'
import type { DailyStats, WeeklyStats, NutritionLog, FoodLogInput, WaterLogInput, ExerciseLogInput } from '@/types'

interface DashboardState {
  // State
  dailyStats: DailyStats | null
  weeklyStats: WeeklyStats | null
  recentLogs: NutritionLog[]
  isLoading: boolean
  isSubmitting: boolean
  error: string | null
  
  // Actions
  fetchDailyStats: () => Promise<void>
  fetchWeeklyStats: () => Promise<void>
  fetchRecentLogs: (limit?: number) => Promise<void>
  logFood: (data: FoodLogInput) => Promise<void>
  logWater: (data: WaterLogInput) => Promise<void>
  logExercise: (data: ExerciseLogInput) => Promise<void>
  deleteLog: (logId: number) => Promise<void>
  refreshAll: () => Promise<void>
  clearError: () => void
}

export const useDashboardStore = create<DashboardState>()(
  devtools(
    (set, get) => ({
      // Initial state
      dailyStats: null,
      weeklyStats: null,
      recentLogs: [],
      isLoading: false,
      isSubmitting: false,
      error: null,
      
      // Fetch daily stats
      fetchDailyStats: async () => {
        set({ isLoading: true, error: null })
        try {
          const stats = await nutritionApi.getTodayStats()
          set({ dailyStats: stats, isLoading: false })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to fetch daily stats'
          set({ error: message, isLoading: false })
        }
      },
      
      // Fetch weekly stats
      fetchWeeklyStats: async () => {
        set({ isLoading: true, error: null })
        try {
          const stats = await nutritionApi.getWeeklyStats()
          set({ weeklyStats: stats, isLoading: false })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to fetch weekly stats'
          set({ error: message, isLoading: false })
        }
      },
      
      // Fetch recent logs
      fetchRecentLogs: async (limit = 10) => {
        set({ isLoading: true, error: null })
        try {
          const response = await nutritionApi.getLogs({ limit })
          set({ recentLogs: response.logs, isLoading: false })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to fetch logs'
          set({ error: message, isLoading: false })
        }
      },
      
      // Log food entry
      logFood: async (data) => {
        set({ isSubmitting: true, error: null })
        try {
          await nutritionApi.logFood(data)
          // Refresh stats and logs
          await get().refreshAll()
          set({ isSubmitting: false })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to log food'
          set({ error: message, isSubmitting: false })
          throw error
        }
      },
      
      // Log water entry
      logWater: async (data) => {
        set({ isSubmitting: true, error: null })
        try {
          await nutritionApi.logWater(data)
          // Refresh stats and logs
          await get().refreshAll()
          set({ isSubmitting: false })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to log water'
          set({ error: message, isSubmitting: false })
          throw error
        }
      },
      
      // Log exercise entry
      logExercise: async (data) => {
        set({ isSubmitting: true, error: null })
        try {
          await nutritionApi.logExercise(data)
          // Refresh stats and logs
          await get().refreshAll()
          set({ isSubmitting: false })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to log exercise'
          set({ error: message, isSubmitting: false })
          throw error
        }
      },
      
      // Delete a log entry
      deleteLog: async (logId) => {
        set({ isSubmitting: true, error: null })
        try {
          await nutritionApi.deleteLog(logId)
          // Refresh stats and logs
          await get().refreshAll()
          set({ isSubmitting: false })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to delete log'
          set({ error: message, isSubmitting: false })
          throw error
        }
      },
      
      // Refresh all dashboard data
      refreshAll: async () => {
        await Promise.all([
          get().fetchDailyStats(),
          get().fetchWeeklyStats(),
          get().fetchRecentLogs(),
        ])
      },
      
      // Clear error
      clearError: () => set({ error: null }),
    }),
    { name: 'DashboardStore' }
  )
)
