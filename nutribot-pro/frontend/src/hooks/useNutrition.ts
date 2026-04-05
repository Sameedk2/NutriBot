/**
 * React Query hooks for nutrition data
 */
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { nutritionApi } from '@/lib/api'
import { useDashboardStore } from '@/stores/dashboardStore'
import type { FoodLogInput, WaterLogInput, ExerciseLogInput } from '@/types'

// Query keys
export const nutritionKeys = {
  all: ['nutrition'] as const,
  logs: (filters?: object) => [...nutritionKeys.all, 'logs', filters] as const,
  today: () => [...nutritionKeys.all, 'today'] as const,
  weekly: () => [...nutritionKeys.all, 'weekly'] as const,
}

/**
 * Hook to get today's nutrition statistics
 */
export function useTodayStats() {
  return useQuery({
    queryKey: nutritionKeys.today(),
    queryFn: async () => {
      return await nutritionApi.getTodayStats()
    },
    staleTime: 30 * 1000, // 30 seconds
    refetchInterval: 60 * 1000, // Refetch every minute
    retry: 3,
  })
}

/**
 * Hook to get weekly nutrition statistics
 */
export function useWeeklyStats() {
  return useQuery({
    queryKey: nutritionKeys.weekly(),
    queryFn: async () => {
      return await nutritionApi.getWeeklyStats()
    },
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: 3,
  })
}

/**
 * Hook to get nutrition logs with filters
 */
export function useNutritionLogs(filters?: {
  start_date?: string
  end_date?: string
  type?: 'food' | 'water' | 'exercise'
  limit?: number
  offset?: number
}) {
  return useQuery({
    queryKey: nutritionKeys.logs(filters),
    queryFn: async () => {
      return await nutritionApi.getLogs(filters)
    },
    staleTime: 30 * 1000,
    retry: 3,
  })
}

/**
 * Hook for logging food
 */
export function useLogFood() {
  const queryClient = useQueryClient()
  const { logFood } = useDashboardStore()
  
  return useMutation({
    mutationFn: async (data: FoodLogInput) => {
      await logFood(data)
    },
    onSuccess: () => {
      // Invalidate related queries
      queryClient.invalidateQueries({ queryKey: nutritionKeys.today() })
      queryClient.invalidateQueries({ queryKey: nutritionKeys.weekly() })
      queryClient.invalidateQueries({ queryKey: nutritionKeys.logs() })
      
      toast.success('Food logged', {
        description: 'Your meal has been recorded.',
      })
    },
    onError: (error: Error) => {
      toast.error('Failed to log food', {
        description: error.message,
      })
    },
  })
}

/**
 * Hook for logging water
 */
export function useLogWater() {
  const queryClient = useQueryClient()
  const { logWater } = useDashboardStore()
  
  return useMutation({
    mutationFn: async (data: WaterLogInput) => {
      await logWater(data)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: nutritionKeys.today() })
      queryClient.invalidateQueries({ queryKey: nutritionKeys.weekly() })
      queryClient.invalidateQueries({ queryKey: nutritionKeys.logs() })
      
      toast.success('Water logged', {
        description: 'Stay hydrated!',
      })
    },
    onError: (error: Error) => {
      toast.error('Failed to log water', {
        description: error.message,
      })
    },
  })
}

/**
 * Hook for logging exercise
 */
export function useLogExercise() {
  const queryClient = useQueryClient()
  const { logExercise } = useDashboardStore()
  
  return useMutation({
    mutationFn: async (data: ExerciseLogInput) => {
      await logExercise(data)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: nutritionKeys.today() })
      queryClient.invalidateQueries({ queryKey: nutritionKeys.weekly() })
      queryClient.invalidateQueries({ queryKey: nutritionKeys.logs() })
      
      toast.success('Exercise logged', {
        description: 'Great job staying active!',
      })
    },
    onError: (error: Error) => {
      toast.error('Failed to log exercise', {
        description: error.message,
      })
    },
  })
}

/**
 * Hook for deleting a log entry
 */
export function useDeleteLog() {
  const queryClient = useQueryClient()
  const { deleteLog } = useDashboardStore()
  
  return useMutation({
    mutationFn: async (logId: number) => {
      await deleteLog(logId)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: nutritionKeys.today() })
      queryClient.invalidateQueries({ queryKey: nutritionKeys.weekly() })
      queryClient.invalidateQueries({ queryKey: nutritionKeys.logs() })
      
      toast.success('Entry deleted', {
        description: 'The log entry has been removed.',
      })
    },
    onError: (error: Error) => {
      toast.error('Failed to delete entry', {
        description: error.message,
      })
    },
  })
}

/**
 * Hook for quick water add (common amounts)
 */
export function useQuickAddWater() {
  const logWater = useLogWater()
  
  return {
    add250ml: () => logWater.mutate({ amount_ml: 250 }),
    add500ml: () => logWater.mutate({ amount_ml: 500 }),
    add750ml: () => logWater.mutate({ amount_ml: 750 }),
    add1000ml: () => logWater.mutate({ amount_ml: 1000 }),
    isPending: logWater.isPending,
  }
}
