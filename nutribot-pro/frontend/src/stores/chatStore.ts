/**
 * Chat Store - Zustand
 * Manages AI chat state and conversations
 */
import { create } from 'zustand'
import { devtools } from 'zustand/middleware'

import { chatApi } from '@/lib/api'
import type { ChatMessage, ChatMessageInput, ChatMessageResponse, ChatSession, IntentType } from '@/types'

interface ChatMessageUI extends ChatMessage {
  isTyping?: boolean
  status?: 'sending' | 'sent' | 'error'
}

interface ChatState {
  // State
  messages: ChatMessageUI[]
  sessions: ChatSession[]
  currentSessionId: string | null
  isTyping: boolean
  isLoading: boolean
  error: string | null
  lastIntent: IntentType | null
  pendingConfirmation: ChatMessageResponse | null
  
  // Actions
  sendMessage: (message: string) => Promise<void>
  loadHistory: (sessionId?: string) => Promise<void>
  loadSessions: () => Promise<void>
  createNewSession: () => void
  deleteSession: (sessionId: string) => Promise<void>
  confirmAction: () => Promise<void>
  cancelAction: () => void
  clearMessages: () => void
  clearError: () => void
}

// Generate a new session ID
const generateSessionId = () => `${Date.now()}-${Math.random().toString(36).substr(2, 9)}`

export const useChatStore = create<ChatState>()(
  devtools(
    (set, get) => ({
      // Initial state
      messages: [],
      sessions: [],
      currentSessionId: null,
      isTyping: false,
      isLoading: false,
      error: null,
      lastIntent: null,
      pendingConfirmation: null,
      
      // Send a message
      sendMessage: async (message) => {
        const state = get()
        const sessionId = state.currentSessionId || generateSessionId()
        
        // Add user message to UI immediately (optimistic update)
        const tempUserMessage: ChatMessageUI = {
          id: Date.now(),
          user_id: 0,
          role: 'user',
          content: message,
          session_id: sessionId,
          created_at: new Date().toISOString(),
          status: 'sending',
        }
        
        set({
          messages: [...state.messages, tempUserMessage],
          isTyping: true,
          error: null,
          currentSessionId: sessionId,
        })
        
        try {
          // Get recent context
          const context = state.messages
            .slice(-10)
            .map(m => ({ role: m.role, content: m.content }))
          
          const response = await chatApi.sendMessage({
            message,
            session_id: sessionId,
            context,
          })
          
          // Update user message status
          const updatedMessages = get().messages.map(m =>
            m.id === tempUserMessage.id ? { ...m, status: 'sent' as const } : m
          )
          
          // Add AI response
          const aiMessage: ChatMessageUI = {
            ...response.message,
            isTyping: false,
          }
          
          set({
            messages: [...updatedMessages, aiMessage],
            isTyping: false,
            lastIntent: response.intent,
          })
          
          // Check if confirmation is required
          if (response.requires_confirmation) {
            set({ pendingConfirmation: response })
          }
          
        } catch (error) {
          // Update message status to error
          const updatedMessages = get().messages.map(m =>
            m.id === tempUserMessage.id ? { ...m, status: 'error' as const } : m
          )
          
          const message = error instanceof Error ? error.message : 'Failed to send message'
          set({
            messages: updatedMessages,
            isTyping: false,
            error: message,
          })
        }
      },
      
      // Load chat history
      loadHistory: async (sessionId) => {
        set({ isLoading: true, error: null })
        try {
          const response = await chatApi.getHistory({
            session_id: sessionId,
            limit: 50,
          })
          
          set({
            messages: response.messages.map(m => ({ ...m, isTyping: false })),
            currentSessionId: sessionId || response.session_id || null,
            isLoading: false,
          })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to load history'
          set({ error: message, isLoading: false })
        }
      },
      
      // Load chat sessions
      loadSessions: async () => {
        set({ isLoading: true, error: null })
        try {
          const response = await chatApi.getSessions()
          set({ sessions: response.sessions, isLoading: false })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to load sessions'
          set({ error: message, isLoading: false })
        }
      },
      
      // Create a new chat session
      createNewSession: () => {
        set({
          messages: [],
          currentSessionId: generateSessionId(),
          error: null,
          pendingConfirmation: null,
        })
      },
      
      // Delete a session
      deleteSession: async (sessionId) => {
        set({ isLoading: true, error: null })
        try {
          await chatApi.deleteSession(sessionId)
          
          // Remove from sessions list
          const updatedSessions = get().sessions.filter(s => s.session_id !== sessionId)
          
          // If current session was deleted, clear messages
          if (get().currentSessionId === sessionId) {
            set({
              sessions: updatedSessions,
              messages: [],
              currentSessionId: null,
              isLoading: false,
            })
          } else {
            set({ sessions: updatedSessions, isLoading: false })
          }
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Failed to delete session'
          set({ error: message, isLoading: false })
        }
      },
      
      // Confirm a pending action
      confirmAction: async () => {
        const { pendingConfirmation } = get()
        if (!pendingConfirmation) return
        
        set({ isLoading: true, error: null })
        
        try {
          // Re-send the message without confirmation requirement
          // This would be implemented based on the specific action
          set({ pendingConfirmation: null, isLoading: false })
        } catch (error) {
          const message = error instanceof Error ? error.message : 'Action failed'
          set({ error: message, isLoading: false })
        }
      },
      
      // Cancel a pending action
      cancelAction: () => {
        set({ pendingConfirmation: null })
      },
      
      // Clear all messages
      clearMessages: () => {
        set({
          messages: [],
          currentSessionId: null,
          pendingConfirmation: null,
        })
      },
      
      // Clear error
      clearError: () => set({ error: null }),
    }),
    { name: 'ChatStore' }
  )
)
