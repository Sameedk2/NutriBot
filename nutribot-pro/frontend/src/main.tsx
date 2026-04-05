/**
 * Main Entry Point
 */
import React from 'react'
import ReactDOM from 'react-dom/client'

import App from './App'
import './index.css'

// Initialize auth state from storage
import { useAuthStore } from './stores/authStore'

// Restore auth state before rendering
const initializeAuth = () => {
  const stored = localStorage.getItem('nutribot-auth-storage')
  if (stored) {
    try {
      const parsed = JSON.parse(stored)
      if (parsed.state?.isAuthenticated && parsed.state?.user) {
        // State will be restored by Zustand persist middleware
      }
    } catch {
      // Invalid storage, clear it
      localStorage.removeItem('nutribot-auth-storage')
    }
  }
}

initializeAuth()

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
