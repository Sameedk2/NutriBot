/**
 * Weekly Chart Component
 * Recharts BarChart with reference line for goal
 */
import { useMemo } from 'react'
import { motion } from 'framer-motion'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
  Cell,
} from 'recharts'

import { cn, formatDate } from '@/lib/utils'
import type { WeeklyDay } from '@/types'

interface WeeklyChartProps {
  days: WeeklyDay[]
  goal: number
  className?: string
}

interface ChartData {
  day: string
  date: string
  consumed: number
  burned: number
  net: number
  isGoalMet: boolean
}

export function WeeklyChart({ days, goal, className }: WeeklyChartProps) {
  const data: ChartData[] = useMemo(() => {
    return days.map((day) => ({
      day: new Date(day.date).toLocaleDateString('en-US', { weekday: 'short' }),
      date: day.date,
      consumed: day.calories_consumed,
      burned: day.calories_burned,
      net: day.calories_consumed - day.calories_burned,
      isGoalMet: day.is_goal_met,
    }))
  }, [days])
  
  const CustomTooltip = ({ active, payload, label }: {
    active?: boolean
    payload?: Array<{ value: number; dataKey: string }>
    label?: string
  }) => {
    if (active && payload && payload.length) {
      const data = payload[0].payload as ChartData
      return (
        <div className="rounded-lg border border-slate-700 bg-slate-900/95 p-3 shadow-xl">
          <p className="mb-1 text-sm font-medium text-slate-200">
            {new Date(data.date).toLocaleDateString('en-US', {
              weekday: 'long',
              month: 'short',
              day: 'numeric',
            })}
          </p>
          <div className="space-y-1 text-xs">
            <p className="text-emerald-400">
              Consumed: {Math.round(data.consumed)} cal
            </p>
            <p className="text-cyan-400">
              Burned: {Math.round(data.burned)} cal
            </p>
            <p className="text-slate-400">
              Net: {Math.round(data.net)} cal
            </p>
            <p className={data.isGoalMet ? 'text-emerald-400' : 'text-amber-400'}>
              {data.isGoalMet ? 'Goal met' : 'Goal exceeded'}
            </p>
          </div>
        </div>
      )
    }
    return null
  }
  
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5 }}
      className={cn('space-y-4', className)}
    >
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-slate-400">Weekly Overview</h3>
        <div className="flex items-center gap-4 text-xs">
          <div className="flex items-center gap-1">
            <div className="h-3 w-3 rounded bg-emerald-500" />
            <span className="text-slate-400">Consumed</span>
          </div>
          <div className="flex items-center gap-1">
            <div className="h-3 w-3 rounded bg-cyan-500" />
            <span className="text-slate-400">Burned</span>
          </div>
        </div>
      </div>
      
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            margin={{ top: 10, right: 10, left: -10, bottom: 0 }}
            barGap={4}
          >
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="#334155"
              vertical={false}
            />
            <XAxis
              dataKey="day"
              axisLine={false}
              tickLine={false}
              tick={{ fill: '#94a3b8', fontSize: 12 }}
            />
            <YAxis
              axisLine={false}
              tickLine={false}
              tick={{ fill: '#94a3b8', fontSize: 12 }}
              tickFormatter={(value) => `${value}`}
            />
            <Tooltip content={<CustomTooltip />} />
            <ReferenceLine
              y={goal}
              stroke="#10b981"
              strokeDasharray="5 5"
              strokeWidth={2}
              label={{
                value: 'Goal',
                fill: '#10b981',
                fontSize: 10,
                position: 'right',
              }}
            />
            <Bar
              dataKey="consumed"
              fill="#10b981"
              radius={[4, 4, 0, 0]}
              maxBarSize={40}
            >
              {data.map((entry, index) => (
                <Cell
                  key={`cell-${index}`}
                  fill={entry.isGoalMet ? '#10b981' : '#ef4444'}
                />
              ))}
            </Bar>
            <Bar
              dataKey="burned"
              fill="#06b6d4"
              radius={[4, 4, 0, 0]}
              maxBarSize={40}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      
      {/* Summary stats */}
      <div className="grid grid-cols-3 gap-4 rounded-lg bg-slate-800/50 p-3">
        <div className="text-center">
          <p className="text-xs text-slate-500">Avg Consumed</p>
          <p className="text-lg font-semibold text-emerald-400">
            {Math.round(data.reduce((acc, d) => acc + d.consumed, 0) / data.length)}
          </p>
        </div>
        <div className="text-center">
          <p className="text-xs text-slate-500">Avg Burned</p>
          <p className="text-lg font-semibold text-cyan-400">
            {Math.round(data.reduce((acc, d) => acc + d.burned, 0) / data.length)}
          </p>
        </div>
        <div className="text-center">
          <p className="text-xs text-slate-500">Goal Met</p>
          <p className="text-lg font-semibold text-slate-200">
            {data.filter((d) => d.isGoalMet).length}/{data.length}
          </p>
        </div>
      </div>
    </motion.div>
  )
}
