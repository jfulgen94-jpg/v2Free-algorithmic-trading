import { useMemo, useState, useEffect, useCallback, useRef } from 'react'
import {
  useSignals, usePositions, useSelectedTicker, useSetSelectedTicker, useBackendConnected,
  useTradeHistory, useTradeStats, useEquityCurve,
  useSetTradeHistory, useSetTradeStats, useSetEquityCurve
} from '@/store'
import { DashboardStats } from '@/components/StatsCards'
import { SignalTable } from '@/components/SignalTable'
import { TradingChart } from '@/components/TradingChart'
import { useChartData } from '@/hooks/useChartData'
import { Activity, TrendingUp, PieChart, AlertTriangle, BarChart3, Award, Target } from 'lucide-react'
import { formatCurrency, formatPercent, cn } from '@/lib/utils'

export function DashboardPage() {
  const signals = useSignals()
  const positions = usePositions()
  const selectedTicker = useSelectedTicker()
  const setSelectedTicker = useSetSelectedTicker()
  const backendConnected = useBackendConnected()
  const tradeHistory = useTradeHistory()
  const tradeStats = useTradeStats()
  const equityCurve = useEquityCurve()
  const setTradeHistory = useSetTradeHistory()
  const setTradeStats = useSetTradeStats()
  const setEquityCurve = useSetEquityCurve()
  const equityChartRef = useRef<HTMLDivElement>(null)

  // M12: Shared chart data hook (replaces duplicated chart loading logic)
  const { chartData, volumeData: chartVolume } = useChartData(
    selectedTicker, '3mo', backendConnected
  )

  // Load trade history for dashboard stats
  useEffect(() => {
    if (!backendConnected) return
    ;(async () => {
      try {
        const res = await window.api.getTradeHistory()
        if (res?.trades) {
          setTradeHistory(res.trades)
          if (res.stats) setTradeStats(res.stats)
          if (res.equityCurve) setEquityCurve(res.equityCurve)
        }
      } catch {
        // silent
      }
    })()
  }, [backendConnected, setTradeHistory, setTradeStats, setEquityCurve])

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

      {/* ──── MyFXBook-style Performance Section ──── */}
      {tradeStats && tradeStats.totalTrades > 0 && (
        <div className="shrink-0 space-y-3 mt-2">
          {/* Section header */}
          <div className="flex items-center gap-2">
            <Award size={16} className="text-accent" />
            <h2 className="text-sm font-bold text-white">Rendimiento — Verificación Pública</h2>
            <span className="badge-info text-[10px]">MyFXBook Style</span>
          </div>

          {/* Performance stats grid */}
          <div className="grid grid-cols-8 gap-2">
            <div className="panel p-3 text-center">
              <span className="text-[10px] text-gray-500 uppercase">Total Trades</span>
              <div className="text-lg font-bold text-white mt-1">{tradeStats.totalTrades}</div>
            </div>
            <div className="panel p-3 text-center">
              <span className="text-[10px] text-gray-500 uppercase">Ganados</span>
              <div className="text-lg font-bold text-bullish mt-1">{tradeStats.wins}</div>
            </div>
            <div className="panel p-3 text-center">
              <span className="text-[10px] text-gray-500 uppercase">Perdidos</span>
              <div className="text-lg font-bold text-bearish mt-1">{tradeStats.losses}</div>
            </div>
            <div className="panel p-3 text-center">
              <span className="text-[10px] text-gray-500 uppercase">Win Rate</span>
              <div className={cn('text-lg font-bold mt-1', tradeStats.winRate >= 50 ? 'text-bullish' : 'text-bearish')}>
                {tradeStats.winRate.toFixed(1)}%
              </div>
            </div>
            <div className="panel p-3 text-center">
              <span className="text-[10px] text-gray-500 uppercase">Profit Factor</span>
              <div className={cn('text-lg font-bold mt-1', tradeStats.profitFactor >= 1 ? 'text-bullish' : 'text-bearish')}>
                {tradeStats.profitFactor.toFixed(2)}
              </div>
            </div>
            <div className="panel p-3 text-center">
              <span className="text-[10px] text-gray-500 uppercase">Beneficio Total</span>
              <div className={cn('text-lg font-bold mt-1', tradeStats.totalProfit >= 0 ? 'text-bullish' : 'text-bearish')}>
                {formatCurrency(tradeStats.totalProfit)}
              </div>
            </div>
            <div className="panel p-3 text-center">
              <span className="text-[10px] text-gray-500 uppercase">Mejor Trade</span>
              <div className="text-lg font-bold text-bullish mt-1">{formatCurrency(tradeStats.bestTrade)}</div>
            </div>
            <div className="panel p-3 text-center">
              <span className="text-[10px] text-gray-500 uppercase">Peor Trade</span>
              <div className="text-lg font-bold text-bearish mt-1">{formatCurrency(tradeStats.worstTrade)}</div>
            </div>
          </div>

          {/* Equity curve + monthly breakdown */}
          <div className="grid grid-cols-12 gap-3">
            {/* Equity curve */}
            <div className="col-span-8 panel">
              <div className="panel-header">
                <span className="flex items-center gap-2">
                  <TrendingUp size={14} />
                  Curva de Capital
                </span>
              </div>
              <div className="p-3" ref={equityChartRef}>
                {equityCurve.length > 0 ? (
                  <div className="h-[200px] flex items-end gap-[2px]">
                    {(() => {
                      const values = equityCurve.map(p => p.equity)
                      const min = Math.min(...values)
                      const max = Math.max(...values)
                      const range = max - min || 1
                      return equityCurve.map((point, i) => {
                        const h = ((point.equity - min) / range) * 180 + 20
                        const isPositive = point.equity >= 0
                        return (
                          <div
                            key={i}
                            className="flex-1 min-w-[3px] rounded-t transition-all hover:opacity-80"
                            style={{
                              height: `${h}px`,
                              backgroundColor: isPositive ? '#22c55e' : '#ef4444',
                              opacity: 0.7 + (i / equityCurve.length) * 0.3
                            }}
                            title={`${point.date}: ${formatCurrency(point.equity)} — ${point.trade}`}
                          />
                        )
                      })
                    })()}
                  </div>
                ) : (
                  <div className="flex items-center justify-center h-[200px] text-gray-600 text-xs">
                    Sin datos de equity
                  </div>
                )}
                {equityCurve.length > 0 && (
                  <div className="flex justify-between mt-2 text-[10px] text-gray-500">
                    <span>{equityCurve[0]?.date}</span>
                    <span className={cn('font-mono font-bold', equityCurve[equityCurve.length - 1]?.equity >= 0 ? 'text-bullish' : 'text-bearish')}>
                      {formatCurrency(equityCurve[equityCurve.length - 1]?.equity || 0)}
                    </span>
                    <span>{equityCurve[equityCurve.length - 1]?.date}</span>
                  </div>
                )}
              </div>
            </div>

            {/* Monthly P&L + avg stats */}
            <div className="col-span-4 flex flex-col gap-3">
              {/* Avg Win / Avg Loss */}
              <div className="panel p-3">
                <div className="text-[10px] text-gray-500 uppercase mb-2">Promedios</div>
                <div className="space-y-2">
                  <div className="flex justify-between">
                    <span className="text-xs text-gray-400">Avg Win</span>
                    <span className="text-xs font-mono font-bold text-bullish">{formatCurrency(tradeStats.avgWin)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-xs text-gray-400">Avg Loss</span>
                    <span className="text-xs font-mono font-bold text-bearish">{formatCurrency(tradeStats.avgLoss)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-xs text-gray-400">Avg Hold Days</span>
                    <span className="text-xs font-mono font-bold text-white">{tradeStats.avgHoldDays.toFixed(0)} días</span>
                  </div>
                  <div className="flex justify-between border-t border-white/10 pt-2 mt-2">
                    <span className="text-xs text-gray-400">Expectativa/Trade</span>
                    <span className={cn('text-xs font-mono font-bold',
                      (tradeStats.totalProfit / tradeStats.totalTrades) >= 0 ? 'text-bullish' : 'text-bearish')}>
                      {formatCurrency(tradeStats.totalProfit / tradeStats.totalTrades)}
                    </span>
                  </div>
                </div>
              </div>

              {/* Recent trades mini list */}
              <div className="panel flex-1">
                <div className="panel-header">
                  <span className="flex items-center gap-2">
                    <Target size={14} />
                    Últimos Trades
                  </span>
                </div>
                <div className="p-2 space-y-1 overflow-auto max-h-[150px]">
                  {tradeHistory.slice(0, 8).map((t) => (
                    <div key={t.id} className="flex items-center justify-between text-[11px] py-0.5">
                      <span className="font-semibold text-white">{t.ticker}</span>
                      <span className={cn('font-mono', t.profit >= 0 ? 'text-bullish' : 'text-bearish')}>
                        {t.profit >= 0 ? '+' : ''}{formatCurrency(t.profit)}
                      </span>
                    </div>
                  ))}
                  {tradeHistory.length === 0 && (
                    <p className="text-xs text-gray-600 text-center py-4">Sin trades</p>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
