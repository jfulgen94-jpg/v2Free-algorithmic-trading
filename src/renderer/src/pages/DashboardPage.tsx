import { useMemo, useState, useEffect, useCallback } from 'react'
import { useSignals, usePositions, useSelectedTicker, useSetSelectedTicker, useBackendConnected } from '@/store'
import { DashboardStats } from '@/components/StatsCards'
import { SignalTable } from '@/components/SignalTable'
import { TradingChart } from '@/components/TradingChart'
import { useChartData } from '@/hooks/useChartData'
import { Activity, TrendingUp, PieChart, AlertTriangle } from 'lucide-react'

export function DashboardPage() {
  const signals = useSignals()
  const positions = usePositions()
  const selectedTicker = useSelectedTicker()
  const setSelectedTicker = useSetSelectedTicker()
  const backendConnected = useBackendConnected()

  // M12: Shared chart data hook (replaces duplicated chart loading logic)
  const { chartData, volumeData: chartVolume } = useChartData(
    selectedTicker, '3mo', backendConnected
  )

  const stats = useMemo(() => {
    const buy = signals.filter((s) => s.action === 'BUY').length
    const sell = signals.filter((s) => s.action === 'SELL').length
    const avgConf = signals.length > 0
      ? signals.reduce((sum, s) => sum + s.confidence, 0) / signals.length
      : 0
    const totalInvested = positions.reduce((sum, p) => sum + p.amount, 0)
    const totalPnl = positions.reduce((sum, p) => sum + p.pnl, 0)
    return { total: signals.length, buy, sell, avgConf, totalInvested, totalPnl }
  }, [signals, positions])

  // Strategy breakdown
  const strategyBreakdown = useMemo(() => {
    const map: Record<string, number> = {}
    signals.forEach((s) => { map[s.strategy] = (map[s.strategy] || 0) + 1 })
    return Object.entries(map).map(([name, count]) => ({ name, count }))
  }, [signals])

  // Sector breakdown
  const sectorBreakdown = useMemo(() => {
    const map: Record<string, number> = {}
    signals.forEach((s) => { map[s.sector] = (map[s.sector] || 0) + 1 })
    return Object.entries(map)
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 6)
  }, [signals])

  return (
    <div className="h-full flex flex-col gap-3 p-3 overflow-auto">
      {/* Title */}
      <div className="flex items-center gap-3 shrink-0">
        <h1 className="text-lg font-bold text-white">Dashboard</h1>
        {backendConnected ? (
          <span className="badge-bullish text-[10px]">REAL — ONLINE</span>
        ) : (
          <span className="badge-warning text-[10px]">DESCONECTADO</span>
        )}
      </div>

      {/* Stats grid */}
      <div className="shrink-0">
        <DashboardStats
          totalSignals={stats.total}
          buySignals={stats.buy}
          sellSignals={stats.sell}
          avgConfidence={stats.avgConf}
          portfolioValue={stats.totalInvested}
          dailyPnl={stats.totalPnl}
        />
      </div>

      {/* Bottom: Table + chart + breakdowns */}
      <div className="flex-1 grid grid-cols-12 gap-3 min-h-0">
        {/* Signal table */}
        <div className="col-span-7 panel overflow-hidden flex flex-col">
          <div className="panel-header">
            <span className="flex items-center gap-2">
              <Activity size={14} />
              Señales Actuales
            </span>
          </div>
          <div className="flex-1 overflow-hidden">
            {signals.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-full text-gray-500">
                <AlertTriangle size={30} className="mb-2 text-gray-600" />
                <p className="text-xs">No hay señales — ejecuta un escaneo primero</p>
              </div>
            ) : (
              <SignalTable
                signals={signals.slice(0, 20)}
                onSelectTicker={setSelectedTicker}
                selectedTicker={selectedTicker}
              />
            )}
          </div>
        </div>

        {/* Right column */}
        <div className="col-span-5 flex flex-col gap-3 min-h-0">
          {/* Mini chart */}
          <div className="panel flex-1 overflow-hidden">
            <div className="panel-header">
              <span className="flex items-center gap-2">
                <TrendingUp size={14} />
                {selectedTicker ? `${selectedTicker} — 3M` : 'Gráfico'}
              </span>
            </div>
            {chartData ? (
              <TradingChart
                candlestickData={chartData}
                volumeData={chartVolume || undefined}
                ticker={selectedTicker || ''}
                height={250}
              />
            ) : (
              <div className="flex items-center justify-center h-full text-gray-600 text-xs">
                Selecciona un ticker de la tabla
              </div>
            )}
          </div>

          {/* Breakdowns */}
          <div className="grid grid-cols-2 gap-3 shrink-0">
            {/* Strategy breakdown */}
            <div className="panel">
              <div className="panel-header">
                <span className="flex items-center gap-2">
                  <PieChart size={14} />
                  Por Estrategia
                </span>
              </div>
              <div className="p-3 space-y-2">
                {strategyBreakdown.length === 0 ? (
                  <p className="text-xs text-gray-600">Sin datos</p>
                ) : strategyBreakdown.map((item) => {
                  const colors: Record<string, string> = {
                    'PBS-BKS Normal': 'bg-info',
                    'Momentum SP500': 'bg-bullish',
                    'Momentum NASDAQ': 'bg-bullish',
                    'Momentum EUROSTOXX': 'bg-bullish',
                    'Volatilidad NASDAQ': 'bg-warning',
                  }
                  return (
                    <div key={item.name} className="flex items-center gap-2">
                      <div className={`w-2 h-2 rounded-full ${colors[item.name] || 'bg-accent'}`} />
                      <span className="text-xs text-gray-400 flex-1 truncate">{item.name}</span>
                      <span className="text-xs font-mono text-white">{item.count}</span>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Sector breakdown */}
            <div className="panel">
              <div className="panel-header">
                <span>Por Sector</span>
              </div>
              <div className="p-3 space-y-2">
                {sectorBreakdown.length === 0 ? (
                  <p className="text-xs text-gray-600">Sin datos</p>
                ) : sectorBreakdown.map((item) => (
                  <div key={item.name} className="flex items-center gap-2">
                    <div className="w-2 h-2 rounded-full bg-accent" />
                    <span className="text-xs text-gray-400 flex-1 truncate">{item.name}</span>
                    <span className="text-xs font-mono text-white">{item.count}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
