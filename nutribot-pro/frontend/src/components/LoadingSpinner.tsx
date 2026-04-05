/**
 * Loading Spinner Component
 * Animated loading indicator
 */
import { cn } from '@/lib/utils'

interface LoadingSpinnerProps {
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

const sizeClasses = {
  sm: 'h-4 w-4 border-2',
  md: 'h-8 w-8 border-2',
  lg: 'h-12 w-12 border-3',
}

export function LoadingSpinner({ size = 'md', className }: LoadingSpinnerProps) {
  return (
    <div
      className={cn(
        'animate-spin rounded-full border-emerald-500 border-t-transparent',
        sizeClasses[size],
        className
      )}
    />
  )
}

/**
 * Page Loading Component
 * Full-page loading state
 */
export function PageLoading() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-950">
      <LoadingSpinner size="lg" />
      <p className="mt-4 text-sm text-slate-500">Loading...</p>
    </div>
  )
}

/**
 * Skeleton Loading Component
 * For content placeholders
 */
interface SkeletonProps {
  className?: string
}

export function Skeleton({ className }: SkeletonProps) {
  return (
    <div
      className={cn(
        'animate-pulse rounded-md bg-slate-800',
        className
      )}
    />
  )
}
