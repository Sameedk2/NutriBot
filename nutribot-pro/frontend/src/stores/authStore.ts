/**
 * Authentication Store - Zustand
 * Manages user authentication state and session
 */
import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'
import { devtools } from 'zustand/middleware'

import { authApi } from '@/lib/api'
import type { User, UserCreateInput, UserLoginInput, UserGoals } from '@/types'

interface AuthState {
  // State
  user: User | null
  token: string | null
  isAuthenticated: boolean
  isLoading: boolean
  error: string | null
  
  // Actions
  login: (data: UserLoginInput) => Promise<void>
  register: (data: UserCreateInput) => Promise<void>
  logout: () => Promise<void>
  fetchUser: () => Promise<void>
  updateProfile: (data: Partial<User>) => Promise<void>
  updateGoals: (goals: UserGoals) => Promise<void>
  clearError: () => void
}

export const useAuthStore = create<AuthState>()(
  devtools(
    persist(
      (set, get) => ({
        // Initial state
        user: null,
        token: null,
        isAuthenticated: false,
        isLoading: false,
        error: null,
        
        // Login action
        login: async (data) => {
          set({ isLoading: true, error: null })
          try {
            const response = await authApi.login(data)
            set({
              user: response.user,
              isAuthenticated: true,
              isLoading: false,
            })
          } catch (error) {
            const message = error instanceof Error ? error.message : 'Login failed'
            set({ error: message, isLoading: false })
            throw error
          }
        },
        
        // Register action
        register: async (data) => {
          set({ isLoading: true, error: null })
          try {
            const response = await authApi.register(data)
            set({
              user: response.user,
              isAuthenticated: true,
              isLoading: false,
            })
          } catch (error) {
            const message = error instanceof Error ? error.message : 'Registration failed'
            set({ error: message, isLoading: false })
            throw error
          }
        },
        
        // Logout action
        logout: async () => {
          set({ isLoading: true })
          try {
            await authApi.logout()
          } catch (error) {
            console.error('Logout error:', error)
          } finally {
            set({
              user: null,
              token: null,
              isAuthenticated: false,
              isLoading: false,
              error: null,
            })
          }
        },
        
        // Fetch current user
        fetchUser: async () => {
          if (!get().isAuthenticated) return
          
          set({ isLoading: true })
          try {
            const response = await authApi.getCurrentUser()
            set({
              user: response.user,
              isLoading: false,
            })
          } catch (error) {
            set({
              isLoading: false,
              isAuthenticated: false,
              user: null,
              token: null,
            })
          }
        },
        
        // Update profile
        updateProfile: async (data) => {
          set({ isLoading: true, error: null })
          try {
            const response = await authApi.updateProfile(data)
            set({
              user: response.user,
              isLoading: false,
            })
          } catch (error) {
            const message = error instanceof Error ? error.message : 'Update failed'
            set({ error: message, isLoading: false })
            throw error
          }
        },
        
        // Update goals
        updateGoals: async (goals) => {
          set({ isLoading: true, error: null })
          try {
            const response = await authApi.updateGoals(goals)
            set({
              user: response.user,
              isLoading: false,
            })
          } catch (error) {
            const message = error instanceof Error ? error.message : 'Goals update failed'
            set({ error: message, isLoading: false })
            throw error
          }
        },
        
        // Clear error
        clearError: () => set({ error: null }),
      }),
      {
        name: 'nutribot-auth-storage',
        storage: createJSONStorage(() => localStorage),
        partialize: (state) => ({
          user: state.user,
          token: state.token,
          isAuthenticated: state.isAuthenticated,
        }),
      }
    ),
    { name: 'AuthStore' }
  )
)
