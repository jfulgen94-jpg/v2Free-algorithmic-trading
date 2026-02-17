import { cn } from '@/lib/utils'
import { formatCurrency, formatPercent, formatNumber } from '@/lib/utils'
import { TrendingUp, TrendingDown, Activity, DollarSign, BarChart2, Target, Shield, Zap } from 'lucide-react'

interface StatsCardProps {
  title: string
  value: string | number
  change?: number
  icon?: React.ReactNode
  variant?: 'default' | 'bullish' | 'bearish' | 'info'
}

export function StatsCard({ title, value, change, icon, variant = 'default' }: StatsCardProps) {
  const colorMap = {
    default: 'text-white',
    bullish: 'text-bullish',
    bearish: 'text-bearish',
    info: 'text-info',
  }

  const bgMap = {
    default: 'bg-white/5',
    bullish: 'bg-bullish/10',
    bearish: 'bg-bearish/10',
    info: 'bg-info/10',
  }

  return (
    <div className="panel p-4 flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="text-xs text-gray-500 font-medium uppercase tracking-wider">{title}</span>
        {icon && (
          <div className={cn('w-8 h-8 rounded-lg flex items-center justify-center', bgMap[variant])}>
            {icon}
          </div>
        )}
      </div>
      <div className="flex items-end gap-2">
        <span className={cn('text-2xl font-bold font-mono tabular-nums', colorMap[variant])}>
          {value}
        </span>
        {change !== undefined && (
          <span
            className={cn(
              'text-sm font-mono mb-0.5 flex items-center gap-0.5',
              change >= 0 ? 'text-bullish' : 'text-bearish'
            )}
          >
            {change >= 0 ? <TrendingUp size={12} /> : <TrendingDown size={12} />}
            {formatPercent(change)}
          </span>
        )}
      </div>
    </div>
  )
}

interface DashboardStatsProps {
  totalSignals: number
  buySignals: number
  sellSignals: number
  avgConfidence: number
  portfolioValue?: number
  dailyPnl?: number
}

export function DashboardStats({
  totalSignals,
  buySignals,
  sellSignals,
  avgConfidence,
  portfolioValue = 0,
  dailyPnl = 0,
}: DashboardStatsProps) {
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <StatsCard
        title="Señales Totales"
        value={totalSignals}
        icon={<Activity size={16} className="text-info" />}
        variant="info"
      />
      <StatsCard
        title="Señales BUY"
        value={buySignals}
        icon={<TrendingUp size={16} className="text-bullish" />}
        variant="bullish"
      />
      <StatsCard
        title="Confianza Media"
        value={totalSignals > 0 ? `${avgConfidence.toFixed(0)}%` : '—'}
        icon={<Target size={16} className="text-accent" />}
      />
      <StatsCard
        title="Capital Invertido"
        value={portfolioValue > 0 ? formatCurrency(portfolioValue) : '$0'}
        icon={<DollarSign size={16} className="text-bullish" />}
        variant={dailyPnl >= 0 ? 'bullish' : 'bearish'}
      />
    </div>
  )
}
