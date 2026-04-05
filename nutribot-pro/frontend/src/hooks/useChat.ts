/**
 * React Query hooks for chat functionality
 */
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { chatApi } from '@/lib/api'
import { useChatStore } from '@/stores/chatStore'

// Query keys
export const chatKeys = {
  all: ['chat'] as const,
  history: (sessionId?: string) => [...chatKeys.all, 'history', sessionId] as const,
  sessions: () => [...chatKeys.all, 'sessions'] as const,
}

/**
 * Hook to get chat history
 */
export function useChatHistory(sessionId?: string) {
  return useQuery({
    queryKey: chatKeys.history(sessionId),
    queryFn: async () => {
      const response = await chatApi.getHistory({ session_id: sessionId, limit: 50 })
      return response
    },
    enabled: !!sessionId,
    staleTime: 0, // Always fetch fresh
    retry: 2,
  })
}

/**
 * Hook to get chat sessions
 */
export function useChatSessions() {
  return useQuery({
    queryKey: chatKeys.sessions(),
    queryFn: async () => {
      const response = await chatApi.getSessions()
      return response.sessions
    },
    staleTime: 60 * 1000, // 1 minute
    retry: 2,
  })
}

/**
 * Hook for sending a message
 */
export function useSendMessage() {
  const queryClient = useQueryClient()
  const { sendMessage } = useChatStore()
  
  return useMutation({
    mutationFn: async (message: string) => {
      await sendMessage(message)
    },
    onSuccess: (_, __, context) => {
      // Don't show toast for regular messages, only for actions
      const { lastIntent } = useChatStore.getState()
      if (lastIntent && lastIntent !== 'general' && lastIntent !== 'unknown') {
        // Action was taken, toast shown by nutrition hooks
      }
    },
    onError: (error: Error) => {
      toast.error('Message failed', {
        description: error.message || 'Failed to send message. Please try again.',
      })
    },
  })
}

/**
 * Hook for creating a new session
 */
export function useCreateSession() {
  const queryClient = useQueryClient()
  const { createNewSession } = useChatStore()
  
  return useMutation({
    mutationFn: async () => {
      createNewSession()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: chatKeys.sessions() })
    },
  })
}

/**
 * Hook for deleting a session
 */
export function useDeleteSession() {
  const queryClient = useQueryClient()
  const { deleteSession } = useChatStore()
  
  return useMutation({
    mutationFn: async (sessionId: string) => {
      await deleteSession(sessionId)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: chatKeys.sessions() })
      toast.success('Session deleted')
    },
    onError: (error: Error) => {
      toast.error('Failed to delete session', {
        description: error.message,
      })
    },
  })
}

/**
 * Hook for chat suggestions based on context
 */
export function useChatSuggestions() {
  const suggestions = [
    { label: '+250ml Water', action: () => ({ type: 'water', amount_ml: 250 }) },
    { label: 'Log Breakfast', action: () => ({ type: 'food', meal_type: 'breakfast' }) },
    { label: 'Log Lunch', action: () => ({ type: 'food', meal_type: 'lunch' }) },
    { label: 'Log Dinner', action: () => ({ type: 'food', meal_type: 'dinner' }) },
    { label: 'Log Exercise', action: () => ({ type: 'exercise' }) },
    { label: 'Today\'s Stats', action: () => ({ type: 'query', query: 'stats' }) },
  ]
  
  return suggestions
}
