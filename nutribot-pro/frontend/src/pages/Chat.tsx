/**
 * Chat Page
 * AI chat interface
 */
import { motion } from 'framer-motion'

import { ChatInterface } from '@/components/ChatInterface'

export function Chat() {
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      className="h-[calc(100vh-4rem)]"
    >
      <ChatInterface className="h-full" />
    </motion.div>
  )
}
