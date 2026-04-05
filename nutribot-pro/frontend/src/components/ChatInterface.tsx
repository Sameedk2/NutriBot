/**
 * Chat Interface Component
 * Real-time chat with AI integration
 */
import { useState, useRef, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Send, Bot, User, Sparkles, Plus, Trash2, MessageSquare } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { cn } from '@/lib/utils'
import { useChatStore } from '@/stores/chatStore'
import { useSendMessage, useChatSuggestions } from '@/hooks/useChat'

interface ChatInterfaceProps {
  className?: string
}

export function ChatInterface({ className }: ChatInterfaceProps) {
  const [input, setInput] = useState('')
  const scrollRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  
  const { messages, isTyping, currentSessionId, createNewSession } = useChatStore()
  const sendMessage = useSendMessage()
  const suggestions = useChatSuggestions()
  
  // Auto-scroll to bottom
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages, isTyping])
  
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim() || sendMessage.isPending) return
    
    const message = input.trim()
    setInput('')
    await sendMessage.mutateAsync(message)
  }
  
  const handleSuggestionClick = (suggestion: string) => {
    if (sendMessage.isPending) return
    sendMessage.mutateAsync(suggestion)
  }
  
  return (
    <div className={cn('flex h-full flex-col bg-slate-900/50', className)}>
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-800 p-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-emerald-500 to-cyan-500">
            <Bot className="h-5 w-5 text-white" />
          </div>
          <div>
            <h3 className="font-medium text-slate-200">NutriBot AI</h3>
            <p className="text-xs text-slate-500">Your personal nutrition assistant</p>
          </div>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={createNewSession}
          className="text-slate-400 hover:text-slate-200"
        >
          <Plus className="mr-1 h-4 w-4" />
          New Chat
        </Button>
      </div>
      
      {/* Messages */}
      <ScrollArea ref={scrollRef} className="flex-1 p-4">
        <div className="space-y-4">
          {messages.length === 0 && (
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              className="flex flex-col items-center justify-center py-12 text-center"
            >
              <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-slate-800">
                <Sparkles className="h-8 w-8 text-emerald-400" />
              </div>
              <h4 className="mb-2 text-lg font-medium text-slate-200">
                How can I help you today?
              </h4>
              <p className="max-w-sm text-sm text-slate-500">
                Ask me about your nutrition, log meals, or get personalized insights.
              </p>
            </motion.div>
          )}
          
          <AnimatePresence mode="popLayout">
            {messages.map((message, index) => (
              <motion.div
                key={message.id}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.95 }}
                transition={{ duration: 0.2 }}
                className={cn(
                  'flex gap-3',
                  message.role === 'user' ? 'flex-row-reverse' : 'flex-row'
                )}
              >
                <Avatar className={cn(
                  'h-8 w-8',
                  message.role === 'user' ? 'bg-slate-700' : 'bg-gradient-to-br from-emerald-500 to-cyan-500'
                )}>
                  <AvatarFallback className="text-xs">
                    {message.role === 'user' ? (
                      <User className="h-4 w-4" />
                    ) : (
                      <Bot className="h-4 w-4" />
                    )}
                  </AvatarFallback>
                </Avatar>
                
                <div className={cn(
                  'max-w-[80%] rounded-2xl px-4 py-2',
                  message.role === 'user'
                    ? 'bg-emerald-500/20 text-emerald-100'
                    : 'bg-slate-800 text-slate-200'
                )}>
                  <p className="text-sm">{message.content}</p>
                  {message.status === 'error' && (
                    <p className="mt-1 text-xs text-red-400">Failed to send</p>
                  )}
                </div>
              </motion.div>
            ))}
          </AnimatePresence>
          
          {/* Typing indicator */}
          {isTyping && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="flex gap-3"
            >
              <Avatar className="h-8 w-8 bg-gradient-to-br from-emerald-500 to-cyan-500">
                <AvatarFallback className="text-xs">
                  <Bot className="h-4 w-4" />
                </AvatarFallback>
              </Avatar>
              <div className="flex items-center gap-1 rounded-2xl bg-slate-800 px-4 py-3">
                <span className="typing-dot h-2 w-2 rounded-full bg-slate-500" />
                <span className="typing-dot h-2 w-2 rounded-full bg-slate-500" />
                <span className="typing-dot h-2 w-2 rounded-full bg-slate-500" />
              </div>
            </motion.div>
          )}
        </div>
      </ScrollArea>
      
      {/* Suggestions */}
      {messages.length < 3 && (
        <div className="border-t border-slate-800 p-3">
          <p className="mb-2 text-xs text-slate-500">Quick actions:</p>
          <div className="flex flex-wrap gap-2">
            {suggestions.slice(0, 4).map((suggestion) => (
              <Button
                key={suggestion.label}
                variant="outline"
                size="sm"
                onClick={() => handleSuggestionClick(suggestion.label)}
                disabled={sendMessage.isPending}
                className="border-slate-700 bg-slate-800/50 text-xs text-slate-400 hover:bg-slate-700 hover:text-slate-200"
              >
                {suggestion.label}
              </Button>
            ))}
          </div>
        </div>
      )}
      
      {/* Input */}
      <form onSubmit={handleSubmit} className="border-t border-slate-800 p-4">
        <div className="flex gap-2">
          <Input
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Type a message..."
            disabled={sendMessage.isPending}
            className="flex-1 border-slate-700 bg-slate-800 text-slate-200 placeholder:text-slate-500 focus-visible:ring-emerald-500"
          />
          <Button
            type="submit"
            disabled={!input.trim() || sendMessage.isPending}
            className="bg-emerald-500 hover:bg-emerald-600"
          >
            <Send className="h-4 w-4" />
          </Button>
        </div>
      </form>
    </div>
  )
}
