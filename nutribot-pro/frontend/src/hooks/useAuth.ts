/**
 * React Query hooks for authentication
 */
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { authApi } from '@/lib/api'
import { useAuthStore } from '@/stores/authStore'
import type { UserLoginInput, UserCreateInput, UserGoals } from '@/types'

// Query keys
export const authKeys = {
  all: ['auth'] as const,
  user: () => [...authKeys.all, 'user'] as const,
}

/**
 * Hook to get the current authenticated user
 */
export function useCurrentUser() {
  const { isAuthenticated } = useAuthStore()
  
  return useQuery({
    queryKey: authKeys.user(),
    queryFn: async () => {
      const response = await authApi.getCurrentUser()
      return response.user
    },
    enabled: isAuthenticated,
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: 1,
  })
}

/**
 * Hook for login mutation
 */
export function useLogin() {
  const queryClient = useQueryClient()
  const { login } = useAuthStore()
  
  return useMutation({
    mutationFn: async (data: UserLoginInput) => {
      await login(data)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: authKeys.all })
      toast.success('Welcome back!', {
        description: 'You have successfully logged in.',
      })
    },
    onError: (error: Error) => {
      toast.error('Login failed', {
        description: error.message,
      })
    },
  })
}

/**
 * Hook for register mutation
 */
export function useRegister() {
  const queryClient = useQueryClient()
  const { register } = useAuthStore()
  
  return useMutation({
    mutationFn: async (data: UserCreateInput) => {
      await register(data)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: authKeys.all })
      toast.success('Account created!', {
        description: 'Welcome to NutriBot Pro.',
      })
    },
    onError: (error: Error) => {
      toast.error('Registration failed', {
        description: error.message,
      })
    },
  })
}

/**
 * Hook for logout mutation
 */
export function useLogout() {
  const queryClient = useQueryClient()
  const { logout } = useAuthStore()
  
  return useMutation({
    mutationFn: async () => {
      await logout()
    },
    onSuccess: () => {
      queryClient.clear()
      toast.success('Logged out', {
        description: 'You have been logged out successfully.',
      })
    },
    onError: () => {
      // Still clear local state even if server logout fails
      queryClient.clear()
    },
  })
}

/**
 * Hook for updating user goals
 */
export function useUpdateGoals() {
  const queryClient = useQueryClient()
  const { updateGoals } = useAuthStore()
  
  return useMutation({
    mutationFn: async (goals: UserGoals) => {
      await updateGoals(goals)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: authKeys.user() })
      toast.success('Goals updated', {
        description: 'Your nutrition goals have been saved.',
      })
    },
    onError: (error: Error) => {
      toast.error('Failed to update goals', {
        description: error.message,
      })
    },
  })
}

/**
 * Hook for changing password
 */
export function useChangePassword() {
  return useMutation({
    mutationFn: async (data: { current_password: string; new_password: string }) => {
      await authApi.changePassword(data)
    },
    onSuccess: () => {
      toast.success('Password changed', {
        description: 'Your password has been updated successfully.',
      })
    },
    onError: (error: Error) => {
      toast.error('Failed to change password', {
        description: error.message,
      })
    },
  })
}
