/**
 * Water Tracker Component
 * Interactive slider with quick-add buttons
 */
import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Droplets, Plus, Minus } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Slider } from '@/components/ui/slider'
import { cn, formatWater } from '@/lib/utils'

interface WaterTrackerProps {
  current: number
  goal: number
  onAdd: (amount: number) => void
  isLoading?: boolean
  className?: string
}

const QUICK_AMOUNTS = [250, 500, 750, 1000]

export function WaterTracker({
  current,
  goal,
  onAdd,
  isLoading = false,
  className,
}: WaterTrackerProps) {
  const [sliderValue, setSliderValue] = useState(250)
  const percentage = Math.min(100, (current / goal) * 100)
  
  const handleQuickAdd = (amount: number) => {
    onAdd(amount)
  }
  
  const handleSliderAdd = () => {
    onAdd(sliderValue)
  }
  
  return (
    <div className={cn('space-y-4', className)}>
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-cyan-500/20">
            <Droplets className="h-4 w-4 text-cyan-400" />
          </div>
          <span className="font-medium text-slate-200">Water Intake</span>
        </div>
        <div className="text-right">
          <span className="text-2xl font-bold text-cyan-400">
            {formatWater(current)}
          </span>
          <span className="text-sm text-slate-500"> / {formatWater(goal)}</span>
        </div>
      </div>
      
      {/* Wave progress bar */}
      <div className="relative h-12 overflow-hidden rounded-xl bg-slate-800">
        {/* Background pattern */}
        <div className="absolute inset-0 opacity-20">
          <div className="h-full w-full bg-[radial-gradient(circle_at_50%_50%,rgba(6,182,212,0.1),transparent_70%)]" />
        </div>
        
        {/* Water fill */}
        <motion.div
          className="absolute inset-y-0 left-0 bg-gradient-to-r from-cyan-600 to-cyan-400"
          initial={{ width: 0 }}
          animate={{ width: `${percentage}%` }}
          transition={{ duration: 0.5, ease: 'easeOut' }}
        >
          {/* Wave animation overlay */}
          <div className="absolute inset-0 overflow-hidden">
            <motion.div
              className="absolute -right-4 top-0 h-full w-8"
              animate={{ x: [-8, 8, -8] }}
              transition={{ duration: 2, repeat: Infinity, ease: 'easeInOut' }}
            >
              <svg viewBox="0 0 20 40" className="h-full w-full fill-cyan-300/30">
                <path d="M0,0 Q10,10 0,20 Q10,30 0,40 L20,40 L20,0 Z" />
              </svg>
            </motion.div>
          </div>
        </motion.div>
        
        {/* Percentage text */}
        <div className="absolute inset-0 flex items-center justify-center">
          <span className="text-sm font-medium text-slate-200 drop-shadow-md">
            {Math.round(percentage)}%
          </span>
        </div>
      </div>
      
      {/* Quick add buttons */}
      <div className="grid grid-cols-4 gap-2">
        {QUICK_AMOUNTS.map((amount) => (
          <Button
            key={amount}
            variant="outline"
            size="sm"
            onClick={() => handleQuickAdd(amount)}
            disabled={isLoading}
            className="border-slate-700 bg-slate-800/50 text-slate-300 hover:bg-cyan-500/20 hover:text-cyan-400 hover:border-cyan-500/50"
          >
            <Plus className="mr-1 h-3 w-3" />
            {amount}ml
          </Button>
        ))}
      </div>
      
      {/* Custom amount slider */}
      <div className="space-y-2 rounded-lg bg-slate-800/50 p-3">
        <div className="flex items-center justify-between text-sm">
          <span className="text-slate-400">Custom amount</span>
          <span className="font-medium text-cyan-400">{sliderValue}ml</span>
        </div>
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 shrink-0 text-slate-400 hover:text-slate-200"
            onClick={() => setSliderValue(Math.max(50, sliderValue - 50))}
          >
            <Minus className="h-4 w-4" />
          </Button>
          <Slider
            value={[sliderValue]}
            onValueChange={([value]) => setSliderValue(value)}
            min={50}
            max={1000}
            step={50}
            className="flex-1"
          />
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 shrink-0 text-slate-400 hover:text-slate-200"
            onClick={() => setSliderValue(Math.min(1000, sliderValue + 50))}
          >
            <Plus className="h-4 w-4" />
          </Button>
        </div>
        <Button
          onClick={handleSliderAdd}
          disabled={isLoading}
          className="w-full bg-cyan-500/20 text-cyan-400 hover:bg-cyan-500/30 border border-cyan-500/50"
        >
          <Droplets className="mr-2 h-4 w-4" />
          Add {sliderValue}ml
        </Button>
      </div>
    </div>
  )
}
