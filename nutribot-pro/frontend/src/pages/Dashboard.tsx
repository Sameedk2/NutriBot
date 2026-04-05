/**
 * Dashboard Page
 * Main dashboard with nutrition widgets
 */
import { motion } from 'framer-motion'
import { Activity, TrendingUp, Droplets, Flame } from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { CalorieRing } from '@/components/CalorieRing'
import { WaterTracker } from '@/components/WaterTracker'
import { MacroBars } from '@/components/MacroBars'
import { WeeklyChart } from '@/components/WeeklyChart'
import { useTodayStats, useWeeklyStats, useQuickAddWater } from '@/hooks/useNutrition'
import { useAuthStore } from '@/stores/authStore'
import { cn, formatCalories } from '@/lib/utils'

export function Dashboard() {
  const { user } = useAuthStore()
  const { data: todayStats, isLoading: isTodayLoading } = useTodayStats()
  const { data: weeklyStats, isLoading: isWeeklyLoading } = useWeeklyStats()
  const quickAddWater = useQuickAddWater()

  return (
    <div className="space-y-6 p-6">
      {/* Header */}
      <motion.div
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex items-center justify-between"
      >
        <div>
          <h1 className="text-2xl font-bold text-slate-100">
            Good {getTimeOfDay()}, {user?.first_name || 'there'}!
          </h1>
          <p className="text-slate-500">Here's your nutrition overview for today.</p>
        </div>
        <div className="flex items-center gap-2 text-sm text-slate-500">
          <Activity className="h-4 w-4" />
          <span>{new Date().toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}</span>
        </div>
      </motion.div>

      {/* Stats Grid */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Calorie Ring */}
        <Card className="border-slate-800 bg-slate-900/50">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-lg font-medium text-slate-200">
              <Flame className="h-5 w-5 text-orange-400" />
              Calories
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isTodayLoading ? (
              <div className="flex h-48 items-center justify-center">
                <Skeleton className="h-40 w-40 rounded-full" />
              </div>
            ) : todayStats ? (
              <CalorieRing
                consumed={todayStats.calories_consumed}
                goal={todayStats.calories_goal}
                burned={todayStats.calories_burned}
                className="mx-auto"
              />
            ) : null}
          </CardContent>
        </Card>

        {/* Water Tracker */}
        <Card className="border-slate-800 bg-slate-900/50">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-lg font-medium text-slate-200">
              <Droplets className="h-5 w-5 text-cyan-400" />
              Hydration
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isTodayLoading ? (
              <div className="space-y-4">
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-full" />
              </div>
            ) : todayStats ? (
              <WaterTracker
                current={todayStats.water_ml}
                goal={todayStats.water_goal_ml}
                onAdd={quickAddWater.add250ml}
                isLoading={quickAddWater.isPending}
              />
            ) : null}
          </CardContent>
        </Card>

        {/* Macro Bars */}
        <Card className="border-slate-800 bg-slate-900/50">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-lg font-medium text-slate-200">
              <TrendingUp className="h-5 w-5 text-emerald-400" />
              Macros
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isTodayLoading ? (
              <div className="space-y-4">
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
              </div>
            ) : todayStats ? (
              <MacroBars macros={todayStats.macros} />
            ) : null}
          </CardContent>
        </Card>
      </div>

      {/* Weekly Chart */}
      <Card className="border-slate-800 bg-slate-900/50">
        <CardHeader>
          <CardTitle className="text-lg font-medium text-slate-200">
            Weekly Progress
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isWeeklyLoading ? (
            <Skeleton className="h-64 w-full" />
          ) : weeklyStats ? (
            <WeeklyChart
              days={weeklyStats.days}
              goal={todayStats?.calories_goal || 2000}
            />
          ) : null}
        </CardContent>
      </Card>

      {/* Quick Stats Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <QuickStatCard
          title="Food Entries"
          value={todayStats?.food_entries || 0}
          icon={Flame}
          color="text-orange-400"
          isLoading={isTodayLoading}
        />
        <QuickStatCard
          title="Exercise Entries"
          value={todayStats?.exercise_entries || 0}
          icon={Activity}
          color="text-cyan-400"
          isLoading={isTodayLoading}
        />
        <QuickStatCard
          title="Water Intake"
          value={formatCalories(todayStats?.water_ml || 0)}
          icon={Droplets}
          color="text-blue-400"
          isLoading={isTodayLoading}
        />
        <QuickStatCard
          title="Weekly Goal %"
          value={`${Math.round(weeklyStats?.goal_percentage || 0)}%`}
          icon={TrendingUp}
          color="text-emerald-400"
          isLoading={isWeeklyLoading}
        />
      </div>
    </div>
  )
}

function QuickStatCard({
  title,
  value,
  icon: Icon,
  color,
  isLoading,
}: {
  title: string
  value: string | number
  icon: React.ElementType
  color: string
  isLoading: boolean
}) {
  return (
    <Card className="border-slate-800 bg-slate-900/50">
      <CardContent className="flex items-center gap-4 p-4">
        <div className={cn('flex h-10 w-10 items-center justify-center rounded-lg bg-slate-800', color)}>
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <p className="text-sm text-slate-500">{title}</p>
          {isLoading ? (
            <Skeleton className="mt-1 h-6 w-16" />
          ) : (
            <p className="text-xl font-semibold text-slate-200">{value}</p>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

function getTimeOfDay(): string {
  const hour = new Date().getHours()
  if (hour < 12) return 'morning'
  if (hour < 18) return 'afternoon'
  return 'evening'
}
