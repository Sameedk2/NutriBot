/**
 * Macro Bars Component
 * Horizontal progress bars for protein, carbs, and fat
 */
import { motion } from 'framer-motion'
import { Beef, Wheat as WheatIcon, Droplet } from 'lucide-react'

import { Progress } from '@/components/ui/progress'
import { cn, formatWeight } from '@/lib/utils'

interface MacroData {
  protein_g: number
  carbs_g: number
  fat_g: number
  protein_goal: number
  carbs_goal: number
  fat_goal: number
  protein_percentage: number
  carbs_percentage: number
  fat_percentage: number
}

interface MacroBarsProps {
  macros: MacroData
  className?: string
}

const MACRO_CONFIG = {
  protein: {
    label: 'Protein',
    icon: Beef,
    color: 'bg-rose-500',
    textColor: 'text-rose-400',
    bgColor: 'bg-rose-500/20',
  },
  carbs: {
    label: 'Carbs',
    icon: WheatIcon,
    color: 'bg-amber-500',
    textColor: 'text-amber-400',
    bgColor: 'bg-amber-500/20',
  },
  fat: {
    label: 'Fat',
    icon: Droplet,
    color: 'bg-blue-500',
    textColor: 'text-blue-400',
    bgColor: 'bg-blue-500/20',
  },
}

export function MacroBars({ macros, className }: MacroBarsProps) {
  const macroItems = [
    {
      key: 'protein',
      current: macros.protein_g,
      goal: macros.protein_goal,
      percentage: macros.protein_percentage,
    },
    {
      key: 'carbs',
      current: macros.carbs_g,
      goal: macros.carbs_goal,
      percentage: macros.carbs_percentage,
    },
    {
      key: 'fat',
      current: macros.fat_g,
      goal: macros.fat_goal,
      percentage: macros.fat_percentage,
    },
  ]
  
  return (
    <div className={cn('space-y-4', className)}>
      <h3 className="text-sm font-medium text-slate-400">Macronutrients</h3>
      
      <div className="space-y-3">
        {macroItems.map((item, index) => {
          const config = MACRO_CONFIG[item.key as keyof typeof MACRO_CONFIG]
          const Icon = config.icon
          
          return (
            <motion.div
              key={item.key}
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: index * 0.1 }}
              className="space-y-1"
            >
              {/* Label row */}
              <div className="flex items-center justify-between text-sm">
                <div className="flex items-center gap-2">
                  <div className={cn('flex h-6 w-6 items-center justify-center rounded-full', config.bgColor)}>
                    <Icon className={cn('h-3 w-3', config.textColor)} />
                  </div>
                  <span className="text-slate-300">{config.label}</span>
                </div>
                <div className="text-right">
                  <span className={cn('font-medium', config.textColor)}>
                    {formatWeight(item.current)}
                  </span>
                  <span className="text-slate-500"> / {formatWeight(item.goal)}</span>
                </div>
              </div>
              
              {/* Progress bar */}
              <div className="relative h-2 overflow-hidden rounded-full bg-slate-800">
                <motion.div
                  className={cn('absolute inset-y-0 left-0 rounded-full', config.color)}
                  initial={{ width: 0 }}
                  animate={{ width: `${Math.min(100, item.percentage)}%` }}
                  transition={{ duration: 0.5, ease: 'easeOut', delay: index * 0.1 }}
                />
                
                {/* Glow effect when near goal */}
                {item.percentage >= 80 && item.percentage < 100 && (
                  <motion.div
                    className={cn('absolute inset-y-0 left-0 rounded-full opacity-50', config.color)}
                    animate={{ opacity: [0.3, 0.6, 0.3] }}
                    transition={{ duration: 1.5, repeat: Infinity }}
                    style={{ width: `${Math.min(100, item.percentage)}%` }}
                  />
                )}
              </div>
              
              {/* Percentage */}
              <div className="text-right text-xs text-slate-500">
                {Math.round(item.percentage)}%
              </div>
            </motion.div>
          )
        })}
      </div>
    </div>
  )
}
