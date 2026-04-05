/**
 * Calorie Ring Component
 * SVG circular progress with animated fill
 */
import { motion } from 'framer-motion'

import { cn, formatCalories } from '@/lib/utils'

interface CalorieRingProps {
  consumed: number
  goal: number
  burned: number
  size?: number
  strokeWidth?: number
  className?: string
}

export function CalorieRing({
  consumed,
  goal,
  burned,
  size = 200,
  strokeWidth = 16,
  className,
}: CalorieRingProps) {
  const radius = (size - strokeWidth) / 2
  const circumference = radius * 2 * Math.PI
  
  const remaining = Math.max(0, goal - consumed + burned)
  const percentage = Math.min(100, (consumed / goal) * 100)
  const strokeDashoffset = circumference - (percentage / 100) * circumference
  
  // Color based on progress
  const getColor = () => {
    if (percentage > 100) return '#ef4444' // Red - over limit
    if (percentage > 80) return '#eab308' // Yellow - approaching limit
    return '#10b981' // Emerald - on track
  }
  
  const color = getColor()
  
  return (
    <div className={cn('relative flex items-center justify-center', className)}>
      <svg
        width={size}
        height={size}
        className="transform -rotate-90"
      >
        {/* Background ring */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth={strokeWidth}
          className="text-slate-800"
        />
        
        {/* Progress ring */}
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset }}
          transition={{ duration: 0.8, ease: 'easeOut' }}
          style={{ filter: `drop-shadow(0 0 8px ${color}40)` }}
        />
        
        {/* Burned calories indicator (inner arc) */}
        {burned > 0 && (
          <motion.circle
            cx={size / 2}
            cy={size / 2}
            r={radius - strokeWidth - 4}
            fill="none"
            stroke="#06b6d4"
            strokeWidth={4}
            strokeLinecap="round"
            strokeDasharray={circumference * 0.6}
            initial={{ strokeDashoffset: circumference * 0.6, opacity: 0 }}
            animate={{ strokeDashoffset: 0, opacity: 1 }}
            transition={{ duration: 0.5, delay: 0.3 }}
          />
        )}
      </svg>
      
      {/* Center content */}
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <motion.span
          className="text-3xl font-bold text-slate-100"
          initial={{ opacity: 0, scale: 0.5 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 0.2 }}
        >
          {Math.round(remaining)}
        </motion.span>
        <span className="text-xs text-slate-400">remaining</span>
        
        {burned > 0 && (
          <motion.div
            className="mt-1 flex items-center gap-1 text-xs text-cyan-400"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.5 }}
          >
            <span>-{formatCalories(burned)}</span>
          </motion.div>
        )}
      </div>
      
      {/* Goal indicator */}
      <div className="absolute -bottom-2 text-center">
        <span className="text-xs text-slate-500">
          Goal: {formatCalories(goal)}
        </span>
      </div>
    </div>
  )
}
