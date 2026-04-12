import { useEffect, useMemo, useCallback, useState } from 'react'
import { toast } from 'sonner'
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  createColumnHelper,
} from '@tanstack/react-table'
import {
  usePositions, useSetPositions, useRemovePosition, useBackendConnected,
  useTradeHistory, useTradeStats, useSetTradeHistory, useSetTradeStats, useSetEquityCurve, useAddTradeRecord,
  PortfolioPosition, TradeRecord
} from '@/store'
import { formatCurrency, formatPercent, cn } from '@/lib/utils'
import { TrendingUp, TrendingDown, Wallet, RefreshCw, DollarSign, Download, History, X, Scale, Info, BarChart2, AlertTriangle } from 'lucide-react'

const posColumnHelper = createColumnHelper<PortfolioPosition>()
const tradeColumnHelper = createColumnHelper<TradeRecord>()

export function PortfolioPage() {
  const positions = usePositions()
  const setPositions = useSetPositions()
  const removePosition = useRemovePosition()
  const backendConnected = useBackendConnected()
  const tradeHistory = useTradeHistory()
  const tradeStats = useTradeStats()
  const setTradeHistory = useSetTradeHistory()
  const setTradeStats = useSetTradeStats()
  const setEquityCurve = useSetEquityCurve()
  const addTradeRecord = useAddTradeRecord()
  const [loading, setLoading] = useState(false)
  const [activeTab, setActiveTab] = useState<'positions' | 'history'>('positions')

  // Sell dialog state
  const [sellDialogOpen, setSellDialogOpen] = useState(false)
  const [sellPosition, setSellPosition] = useState<PortfolioPosition | null>(null)
  const [sellPrice, setSellPrice] = useState('')
  const [selling, setSelling] = useState(false)

  // Kelly / position sizing state
  type KellyResult = Awaited<ReturnType<typeof window.api.calcKelly>>
  const [kellyResult, setKellyResult] = useState<KellyResult | null>(null)
  const [kellyBalance, setKellyBalance] = useState('')
  const [kellyLoading, setKellyLoading] = useState(false)

  // Portfolio risk / correlation state
  type RiskResult = Awaited<ReturnType<typeof window.api.getPortfolioRisk>>
  const [riskResult, setRiskResult] = useState<RiskResult | null>(null)
  const [riskLoading, setRiskLoading] = useState(false)

  const handleCalcKelly = useCallback(async () => {
    const balance = parseFloat(kellyBalance)
    if (isNaN(balance) || balance <= 0) {
      toast.error('Introduce tu capital total disponible')
      return
    }
    setKellyLoading(true)
    try {
      const res = await window.api.calcKelly({ account_balance: balance })
      if (res.error) throw new Error(res.error as string)
      setKellyResult(res)
    } catch (err: any) {
      toast.error(`Error Kelly: ${err.message}`)
    } finally {
      setKellyLoading(false)
    }
  }, [kellyBalance])

  const handleCalcRisk = useCallback(async () => {
    if (positions.length < 2) {
      toast.error('Necesitas al menos 2 posiciones para analizar correlación')
      return
    }
    setRiskLoading(true)
    try {
      const res = await window.api.getPortfolioRisk()
      if (res.error) throw new Error(res.error as string)
      setRiskResult(res)
    } catch (err: any) {
      toast.error(`Error análisis riesgo: ${err.message}`)
    } finally {
      setRiskLoading(false)
    }
  }, [positions.length])

  // Load portfolio from backend on mount
  const loadPortfolio = useCallback(async () => {
    if (!backendConnected) return
    setLoading(true)
    try {
      const res = await window.api.getPortfolio()
      if (res?.positions) {
        setPositions(res.positions)
      }
    } catch {
      // silent
    } finally {
      setLoading(false)
    }
  }, [backendConnected, setPositions])

  // Load trade history
  const loadTradeHistory = useCallback(async () => {
    if (!backendConnected) return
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
  }, [backendConnected, setTradeHistory, setTradeStats, setEquityCurve])

  useEffect(() => {
    loadPortfolio()
    loadTradeHistory()
  }, [loadPortfolio, loadTradeHistory])

  // Open sell dialog
  const handleOpenSell = useCallback((pos: PortfolioPosition) => {
    setSellPosition(pos)
    setSellPrice(pos.currentPrice?.toString() || '')
    setSellDialogOpen(true)
  }, [])

  // Confirm sell
  const handleConfirmSell = useCallback(async () => {
    if (!sellPosition || !sellPrice) return
    const exitPrice = parseFloat(sellPrice)
    if (isNaN(exitPrice) || exitPrice <= 0) {
      toast.error('Precio de venta inválido')
      return
    }
    setSelling(true)
    try {
      const res = await window.api.sellPosition(sellPosition.id, exitPrice)
      if (res?.error) throw new Error(res.error)
      // Remove from open positions
      removePosition(sellPosition.id)
      // Add to trade history locally
      const trade: TradeRecord = {
        id: res.id || sellPosition.id,
        ticker: sellPosition.ticker,
        company: sellPosition.company,
        strategy: sellPosition.strategy,
        entryPrice: sellPosition.entryPrice,
        exitPrice,
        amount: sellPosition.amount,
        shares: sellPosition.shares,
        profit: res.profit ?? (exitPrice - sellPosition.entryPrice) * sellPosition.shares,
        profitPct: res.profitPct ?? ((exitPrice - sellPosition.entryPrice) / sellPosition.entryPrice) * 100,
        entryDate: sellPosition.entryDate,
        exitDate: new Date().toISOString().split('T')[0],
        holdDays: 0,
        result: (res.result as 'WIN' | 'LOSS' | 'EVEN') || (exitPrice > sellPosition.entryPrice ? 'WIN' : exitPrice < sellPosition.entryPrice ? 'LOSS' : 'EVEN'),
      }
      addTradeRecord(trade)
      const profitStr = trade.profit >= 0 ? `+${formatCurrency(trade.profit)}` : formatCurrency(trade.profit)
      toast.success(`${sellPosition.ticker} vendido: ${profitStr} (${formatPercent(trade.profitPct)})`)
      setSellDialogOpen(false)
      setSellPosition(null)
      // Reload trade history to get updated stats
      loadTradeHistory()
    } catch (err: any) {
      toast.error(`Error al vender: ${err.message}`)
    } finally {
      setSelling(false)
    }
  }, [sellPosition, sellPrice, removePosition, addTradeRecord, loadTradeHistory])

  // Download CSV
  const handleDownloadCsv = useCallback(async () => {
    try {
      const csvText = await window.api.downloadTradeHistoryCsv()
      if (!csvText || typeof csvText !== 'string') {
        toast.error('No hay historial para exportar')
        return
      }
      const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `v2free_trade_history_${new Date().toISOString().split('T')[0]}.csv`
      a.click()
      URL.revokeObjectURL(url)
      toast.success('CSV exportado correctamente')
    } catch (err: any) {
      toast.error(`Error al exportar CSV: ${err.message}`)
    }
  }, [])

  const totals = useMemo(() => {
    const totalInvested = positions.reduce((sum, p) => sum + p.amount, 0)
    const totalValue = positions.reduce((sum, p) => sum + p.currentPrice * p.shares, 0)
    const totalPnl = positions.reduce((sum, p) => sum + p.pnl, 0)
    const totalPnlPct = totalInvested > 0 ? (totalPnl / totalInvested) * 100 : 0
    return { totalInvested, totalValue, totalPnl, totalPnlPct }
  }, [positions])

  // Position columns (with sell button)
  const posColumns = useMemo(
    () => [
      posColumnHelper.accessor('ticker', {
        header: 'Ticker',
        cell: (info) => (
          <div>
            <span className="font-semibold text-white">{info.getValue()}</span>
            <span className="block text-[11px] text-gray-500">{info.row.original.company}</span>
          </div>
        ),
      }),
      posColumnHelper.accessor('strategy', {
        header: 'Estrategia',
        cell: (info) => {
          const v = info.getValue()
          const c: Record<string, string> = {
            'PBS-BKS Normal': 'badge-info',
            'Momentum SP500': 'badge-bullish',
            'Momentum NASDAQ': 'badge-bullish',
            'Momentum EUROSTOXX': 'badge-bullish',
            'Volatilidad NASDAQ': 'badge-warning',
          }
          return <span className={c[v] || 'badge'}>{v}</span>
        },
      }),
      posColumnHelper.accessor('amount', {
        header: 'Invertido',
        cell: (info) => (
          <span className="font-mono text-accent">{formatCurrency(info.getValue())}</span>
        ),
      }),
      posColumnHelper.accessor('shares', {
        header: 'Acciones',
        cell: (info) => <span className="font-mono text-gray-300">{info.getValue().toFixed(2)}</span>,
      }),
      posColumnHelper.accessor('entryPrice', {
        header: 'Entrada',
        cell: (info) => <span className="font-mono text-gray-400">{formatCurrency(info.getValue())}</span>,
      }),
      posColumnHelper.accessor('currentPrice', {
        header: 'Actual',
        cell: (info) => <span className="font-mono text-white">{formatCurrency(info.getValue())}</span>,
      }),
      posColumnHelper.accessor('pnl', {
        header: 'P&L',
        cell: (info) => {
          const v = info.getValue()
          return (
            <span className={cn('font-mono font-medium', v >= 0 ? 'text-bullish' : 'text-bearish')}>
              {v >= 0 ? '+' : ''}{formatCurrency(v)}
            </span>
          )
        },
      }),
      posColumnHelper.accessor('pnlPct', {
        header: 'P&L %',
        cell: (info) => {
          const v = info.getValue()
          return (
            <div className="flex items-center gap-1">
              {v >= 0 ? <TrendingUp size={12} className="text-bullish" /> : <TrendingDown size={12} className="text-bearish" />}
              <span className={cn('font-mono', v >= 0 ? 'text-bullish' : 'text-bearish')}>
                {formatPercent(v)}
              </span>
            </div>
          )
        },
      }),
      posColumnHelper.accessor('entryDate', {
        header: 'Fecha',
        cell: (info) => <span className="text-xs text-gray-500">{info.getValue()}</span>,
      }),
      posColumnHelper.display({
        id: 'actions',
        header: '',
        size: 80,
        cell: (info) => (
          <button
            onClick={(e) => { e.stopPropagation(); handleOpenSell(info.row.original) }}
            className="px-2.5 py-1 text-xs font-semibold rounded bg-accent/20 text-accent hover:bg-accent/30 transition-colors flex items-center gap-1"
            title="Vender posición"
          >
            <DollarSign size={12} />
            Vender
          </button>
        ),
      }),
    ],
    [handleOpenSell]
  )

  // Trade history columns
  const tradeColumns = useMemo(
    () => [
      tradeColumnHelper.accessor('ticker', {
        header: 'Ticker',
        cell: (info) => (
          <div>
            <span className="font-semibold text-white">{info.getValue()}</span>
            <span className="block text-[11px] text-gray-500">{info.row.original.company}</span>
          </div>
        ),
      }),
      tradeColumnHelper.accessor('strategy', {
        header: 'Estrategia',
        cell: (info) => {
          const v = info.getValue()
          const c: Record<string, string> = {
            'PBS-BKS Normal': 'badge-info',
            'Momentum SP500': 'badge-bullish',
            'Momentum NASDAQ': 'badge-bullish',
            'Momentum EUROSTOXX': 'badge-bullish',
            'Volatilidad NASDAQ': 'badge-warning',
          }
          return <span className={c[v] || 'badge'}>{v}</span>
        },
      }),
      tradeColumnHelper.accessor('entryPrice', {
        header: 'Entrada',
        cell: (info) => <span className="font-mono text-gray-400">{formatCurrency(info.getValue())}</span>,
      }),
      tradeColumnHelper.accessor('exitPrice', {
        header: 'Salida',
        cell: (info) => <span className="font-mono text-white">{formatCurrency(info.getValue())}</span>,
      }),
      tradeColumnHelper.accessor('amount', {
        header: 'Invertido',
        cell: (info) => <span className="font-mono text-accent">{formatCurrency(info.getValue())}</span>,
      }),
      tradeColumnHelper.accessor('profit', {
        header: 'Beneficio',
        cell: (info) => {
          const v = info.getValue()
          return (
            <span className={cn('font-mono font-medium', v >= 0 ? 'text-bullish' : 'text-bearish')}>
              {v >= 0 ? '+' : ''}{formatCurrency(v)}
            </span>
          )
        },
      }),
      tradeColumnHelper.accessor('profitPct', {
        header: '% B/P',
        cell: (info) => {
          const v = info.getValue()
          return (
            <div className="flex items-center gap-1">
              {v >= 0 ? <TrendingUp size={12} className="text-bullish" /> : <TrendingDown size={12} className="text-bearish" />}
              <span className={cn('font-mono', v >= 0 ? 'text-bullish' : 'text-bearish')}>
                {formatPercent(v)}
              </span>
            </div>
          )
        },
      }),
      tradeColumnHelper.accessor('entryDate', {
        header: 'Compra',
        cell: (info) => <span className="text-xs text-gray-500">{info.getValue()}</span>,
      }),
      tradeColumnHelper.accessor('exitDate', {
        header: 'Venta',
        cell: (info) => <span className="text-xs text-gray-500">{info.getValue()}</span>,
      }),
      tradeColumnHelper.accessor('result', {
        header: 'Resultado',
        cell: (info) => {
          const v = info.getValue()
          const cls = v === 'WIN' ? 'badge-bullish' : v === 'LOSS' ? 'badge-bearish' : 'badge-warning'
          return <span className={cls}>{v}</span>
        },
      }),
    ],
    []
  )

  const posTable = useReactTable({
    data: positions,
    columns: posColumns,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  const tradeTable = useReactTable({
    data: tradeHistory,
    columns: tradeColumns,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  // Sell P&L preview
  const sellPreview = useMemo(() => {
    if (!sellPosition || !sellPrice) return null
    const exit = parseFloat(sellPrice)
    if (isNaN(exit)) return null
    const profit = (exit - sellPosition.entryPrice) * sellPosition.shares
    const profitPct = ((exit - sellPosition.entryPrice) / sellPosition.entryPrice) * 100
    return { profit, profitPct }
  }, [sellPosition, sellPrice])

  return (
    <div className="h-full flex flex-col gap-3 p-3">
      {/* Header */}
      <div className="flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-bold text-white">Portfolio</h1>
          {backendConnected ? (
            <span className="badge-bullish text-[10px]">CONECTADO</span>
          ) : (
            <span className="badge-warning text-[10px]">DESCONECTADO</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {activeTab === 'history' && tradeHistory.length > 0 && (
            <button onClick={handleDownloadCsv} className="btn-ghost flex items-center gap-1.5 text-accent">
              <Download size={14} />
              Exportar CSV
            </button>
          )}
          <button
            onClick={() => { loadPortfolio(); loadTradeHistory() }}
            disabled={loading || !backendConnected}
            className="btn-ghost flex items-center gap-1.5"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            Actualizar
          </button>
        </div>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-4 gap-3 shrink-0">
        <div className="panel p-4">
          <span className="text-xs text-gray-500 uppercase tracking-wider">Total Invertido</span>
          <div className="text-xl font-bold font-mono text-accent mt-1">{formatCurrency(totals.totalInvested)}</div>
        </div>
        <div className="panel p-4">
          <span className="text-xs text-gray-500 uppercase tracking-wider">Valor Actual</span>
          <div className="text-xl font-bold font-mono text-white mt-1">{formatCurrency(totals.totalValue)}</div>
        </div>
        <div className="panel p-4">
          <span className="text-xs text-gray-500 uppercase tracking-wider">P&L Abierto</span>
          <div className={cn('text-xl font-bold font-mono mt-1', totals.totalPnl >= 0 ? 'text-bullish' : 'text-bearish')}>
            {totals.totalPnl >= 0 ? '+' : ''}{formatCurrency(totals.totalPnl)}
          </div>
        </div>
        <div className="panel p-4">
          <span className="text-xs text-gray-500 uppercase tracking-wider">
            {tradeStats ? 'Beneficio Cerrado' : 'Rentabilidad'}
          </span>
          <div className={cn('text-xl font-bold font-mono mt-1 flex items-center gap-1',
            tradeStats ? (tradeStats.totalProfit >= 0 ? 'text-bullish' : 'text-bearish') : (totals.totalPnlPct >= 0 ? 'text-bullish' : 'text-bearish')
          )}>
            {tradeStats ? (
              <>
                {tradeStats.totalProfit >= 0 ? '+' : ''}{formatCurrency(tradeStats.totalProfit)}
              </>
            ) : (
              <>
                {totals.totalPnlPct >= 0 ? <TrendingUp size={18} /> : <TrendingDown size={18} />}
                {formatPercent(totals.totalPnlPct)}
              </>
            )}
          </div>
        </div>
      </div>

      {/* Trade stats bar (when there are trades) */}
      {tradeStats && tradeStats.totalTrades > 0 && (
        <div className="grid grid-cols-6 gap-2 shrink-0">
          <div className="panel p-2 text-center">
            <span className="text-[10px] text-gray-500">Trades</span>
            <div className="text-sm font-bold text-white">{tradeStats.totalTrades}</div>
          </div>
          <div className="panel p-2 text-center">
            <span className="text-[10px] text-gray-500">Win Rate</span>
            <div className={cn('text-sm font-bold', tradeStats.winRate >= 50 ? 'text-bullish' : 'text-bearish')}>{tradeStats.winRate.toFixed(1)}%</div>
          </div>
          <div className="panel p-2 text-center">
            <span className="text-[10px] text-gray-500">P. Factor</span>
            <div className={cn('text-sm font-bold', tradeStats.profitFactor >= 1 ? 'text-bullish' : 'text-bearish')}>{tradeStats.profitFactor.toFixed(2)}</div>
          </div>
          <div className="panel p-2 text-center">
            <span className="text-[10px] text-gray-500">Avg Win</span>
            <div className="text-sm font-bold text-bullish">{formatCurrency(tradeStats.avgWin)}</div>
          </div>
          <div className="panel p-2 text-center">
            <span className="text-[10px] text-gray-500">Avg Loss</span>
            <div className="text-sm font-bold text-bearish">{formatCurrency(tradeStats.avgLoss)}</div>
          </div>
          <div className="panel p-2 text-center">
            <span className="text-[10px] text-gray-500">Avg Hold</span>
            <div className="text-sm font-bold text-white">{tradeStats.avgHoldDays.toFixed(0)}d</div>
          </div>
        </div>
      )}

      {/* ── Kelly Criterion + Position Sizing ─────────────────────────── */}
      <div className="panel p-4 shrink-0">
        <div className="flex items-center gap-2 mb-3">
          <Scale size={14} className="text-accent" />
          <span className="text-xs font-semibold text-white uppercase tracking-wider">Tamaño de Posición — Kelly Criterion</span>
          <span
            className="text-[9px] text-gray-500 cursor-help ml-1"
            title="Kelly Criterion calcula el % óptimo del capital a arriesgar por operación basado en tu historial de trades. Se usa la mitad del Kelly completo (Half-Kelly) para reducir la volatilidad de la cartera."
          >
            <Info size={11} className="inline" />
          </span>
        </div>
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <label className="text-[10px] text-gray-500 mb-1 block">Capital disponible ($)</label>
            <input
              type="number"
              min="100"
              step="100"
              value={kellyBalance}
              onChange={(e) => setKellyBalance(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleCalcKelly()}
              placeholder="Ej: 10000"
              className="w-full px-3 py-1.5 bg-surface-200 border border-white/10 rounded-lg text-white font-mono text-sm focus:border-accent focus:outline-none"
            />
          </div>
          <button
            onClick={handleCalcKelly}
            disabled={kellyLoading || !backendConnected}
            className="px-4 py-1.5 text-xs font-semibold bg-accent text-white rounded-lg hover:bg-accent/80 disabled:opacity-50 transition-colors flex items-center gap-1.5"
          >
            <Scale size={12} />
            {kellyLoading ? 'Calculando...' : 'Calcular'}
          </button>
        </div>

        {kellyResult?.ok && kellyResult.kelly && kellyResult.sizing && (
          <div className="mt-3 grid grid-cols-5 gap-2">
            {/* Win Rate */}
            <div className="bg-surface-200 rounded-lg p-2.5 text-center">
              <span className="text-[9px] text-gray-500 block uppercase">Win Rate</span>
              <span className={cn('text-sm font-bold font-mono', kellyResult.kelly.win_rate >= 0.5 ? 'text-bullish' : 'text-bearish')}>
                {(kellyResult.kelly.win_rate * 100).toFixed(1)}%
              </span>
              <span className="text-[8px] text-gray-600 block">
                {kellyResult.based_on_trades > 0 ? `${kellyResult.based_on_trades} trades` : 'sin historial'}
              </span>
            </div>
            {/* Profit Factor */}
            <div className="bg-surface-200 rounded-lg p-2.5 text-center">
              <span className="text-[9px] text-gray-500 block uppercase">P. Factor</span>
              <span className={cn('text-sm font-bold font-mono', kellyResult.kelly.profit_factor >= 1.5 ? 'text-bullish' : 'text-warning')}>
                {kellyResult.kelly.profit_factor.toFixed(2)}
              </span>
            </div>
            {/* Half-Kelly % */}
            <div className="bg-surface-200 rounded-lg p-2.5 text-center" title="Porcentaje recomendado del capital total a invertir por operación (Half-Kelly)">
              <span className="text-[9px] text-gray-500 block uppercase">% por trade</span>
              <span className="text-sm font-bold font-mono text-accent">
                {kellyResult.kelly.recommended_risk_pct.toFixed(1)}%
              </span>
            </div>
            {/* $ a invertir (simple) */}
            <div className="bg-surface-200 rounded-lg p-2.5 text-center" title="Importe a invertir por operación basado en el % Kelly sobre tu capital">
              <span className="text-[9px] text-gray-500 block uppercase">Invertir/trade</span>
              <span className="text-sm font-bold font-mono text-white">
                {formatCurrency(kellyResult.sizing.invest_simple_usd)}
              </span>
            </div>
            {/* Máx riesgo $ */}
            <div className="bg-surface-200 rounded-lg p-2.5 text-center" title="Máximo importe a perder por operación (stop loss máximo recomendado)">
              <span className="text-[9px] text-gray-500 block uppercase">Riesgo máx.</span>
              <span className="text-sm font-bold font-mono text-bearish">
                {formatCurrency(kellyResult.sizing.max_risk_usd)}
              </span>
            </div>
          </div>
        )}

        {kellyResult?.ok && (kellyResult.based_on_trades ?? 0) < 5 && (
          <p className="text-[10px] text-warning/80 mt-2">
            ⚠️ Con menos de 5 trades cerrados los valores son estimaciones conservadoras. Cierra más operaciones para afinar el cálculo.
          </p>
        )}
      </div>

      {/* ── Correlación + Riesgo de Portfolio ─────────────────────────── */}
      <div className="panel p-4 shrink-0">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <BarChart2 size={14} className="text-accent" />
            <span className="text-xs font-semibold text-white uppercase tracking-wider">Correlación y Riesgo</span>
            <span
              className="text-[9px] text-gray-500 cursor-help ml-1"
              title="Analiza la correlación entre posiciones. Alta correlación = riesgo concentrado. Descarga precios históricos de Yahoo Finance (~30s)."
            >
              <Info size={11} className="inline" />
            </span>
          </div>
          <button
            onClick={handleCalcRisk}
            disabled={riskLoading || !backendConnected || positions.length < 2}
            className="px-3 py-1 text-xs font-semibold bg-surface-200 text-gray-300 rounded-lg hover:bg-white/10 disabled:opacity-40 transition-colors flex items-center gap-1.5"
            title={positions.length < 2 ? 'Necesitas al menos 2 posiciones' : 'Analizar correlación y riesgo (descarga datos históricos)'}
          >
            <BarChart2 size={11} />
            {riskLoading ? 'Analizando...' : 'Analizar'}
          </button>
        </div>

        {riskResult && !riskResult.error && riskResult.metrics && riskResult.diversification && (() => {
          const m = riskResult.metrics!
          const d = riskResult.diversification!
          const tickers = riskResult.tickers ?? []
          const avgCorr = m.avg_correlation
          const divScore = d.diversification_score
          const matrix = d.correlation_matrix

          // Warnings
          const warnings: { level: 'red' | 'yellow' | 'green'; msg: string }[] = []
          if (avgCorr > 0.75) warnings.push({ level: 'red', msg: `Correlación media muy alta (${avgCorr.toFixed(2)}) — posiciones muy similares, riesgo concentrado.` })
          else if (avgCorr > 0.5) warnings.push({ level: 'yellow', msg: `Correlación media moderada (${avgCorr.toFixed(2)}) — considera añadir activos no correlacionados.` })
          else warnings.push({ level: 'green', msg: `Buena diversificación — correlación media baja (${avgCorr.toFixed(2)}).` })
          if (m.sharpe_ratio < 0.5) warnings.push({ level: 'yellow', msg: `Sharpe ratio bajo (${m.sharpe_ratio.toFixed(2)}) — rentabilidad ajustada al riesgo mejorable.` })
          if (m.expected_max_drawdown_pct < -30) warnings.push({ level: 'red', msg: `Drawdown máximo esperado elevado (${m.expected_max_drawdown_pct.toFixed(1)}%).` })

          // Heatmap cell color
          const corrColor = (v: number, isSelf: boolean) => {
            if (isSelf) return 'bg-surface-300 text-gray-400'
            const abs = Math.abs(v)
            if (abs >= 0.75) return 'bg-red-900/60 text-red-300'
            if (abs >= 0.5) return 'bg-yellow-900/50 text-yellow-300'
            return 'bg-green-900/40 text-green-300'
          }

          return (
            <>
              {/* Warnings */}
              <div className="space-y-1 mb-3">
                {warnings.map((w, i) => (
                  <div key={i} className={cn(
                    'flex items-start gap-1.5 text-[10px] px-2 py-1 rounded',
                    w.level === 'red' ? 'bg-red-900/20 text-red-300' :
                    w.level === 'yellow' ? 'bg-yellow-900/20 text-yellow-300' :
                    'bg-green-900/20 text-green-300'
                  )}>
                    <AlertTriangle size={10} className="mt-0.5 shrink-0" />
                    {w.msg}
                  </div>
                ))}
              </div>

              {/* Key metrics row */}
              <div className="grid grid-cols-4 gap-2 mb-3">
                <div className="bg-surface-200 rounded-lg p-2 text-center">
                  <span className="text-[9px] text-gray-500 block uppercase">Sharpe</span>
                  <span className={cn('text-sm font-bold font-mono', m.sharpe_ratio >= 1 ? 'text-bullish' : m.sharpe_ratio >= 0.5 ? 'text-warning' : 'text-bearish')}>
                    {m.sharpe_ratio.toFixed(2)}
                  </span>
                </div>
                <div className="bg-surface-200 rounded-lg p-2 text-center">
                  <span className="text-[9px] text-gray-500 block uppercase">Sortino</span>
                  <span className={cn('text-sm font-bold font-mono', m.sortino_ratio >= 1 ? 'text-bullish' : 'text-warning')}>
                    {m.sortino_ratio.toFixed(2)}
                  </span>
                </div>
                <div className="bg-surface-200 rounded-lg p-2 text-center" title="Score de 0-100: mayor = mejor diversificación">
                  <span className="text-[9px] text-gray-500 block uppercase">Diversif.</span>
                  <span className={cn('text-sm font-bold font-mono', divScore >= 70 ? 'text-bullish' : divScore >= 40 ? 'text-warning' : 'text-bearish')}>
                    {divScore.toFixed(0)}
                  </span>
                </div>
                <div className="bg-surface-200 rounded-lg p-2 text-center" title="Drawdown máximo esperado (simulación Monte Carlo)">
                  <span className="text-[9px] text-gray-500 block uppercase">Max DD</span>
                  <span className="text-sm font-bold font-mono text-bearish">
                    {m.expected_max_drawdown_pct.toFixed(1)}%
                  </span>
                </div>
              </div>

              {/* Correlation heatmap */}
              {tickers.length > 1 && (
                <div className="overflow-x-auto">
                  <table className="text-[9px] border-collapse w-full">
                    <thead>
                      <tr>
                        <th className="w-14" />
                        {tickers.map(t => (
                          <th key={t} className="text-center text-gray-500 pb-1 px-0.5 font-mono">{t}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {tickers.map(rowT => (
                        <tr key={rowT}>
                          <td className="text-gray-500 font-mono pr-1 text-right">{rowT}</td>
                          {tickers.map(colT => {
                            const val = matrix[rowT]?.[colT] ?? 0
                            const isSelf = rowT === colT
                            return (
                              <td
                                key={colT}
                                className={cn('text-center font-mono rounded px-0.5 py-0.5 m-px', corrColor(val, isSelf))}
                                title={isSelf ? rowT : `${rowT} / ${colT}: ${val.toFixed(2)}`}
                              >
                                {isSelf ? '—' : val.toFixed(2)}
                              </td>
                            )
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )
        })()}

        {riskResult?.error && (
          <p className="text-[10px] text-bearish/80">⚠️ {riskResult.error}</p>
        )}
        {!riskResult && !riskLoading && (
          <p className="text-[10px] text-gray-600">
            Pulsa "Analizar" para calcular la correlación entre posiciones y detectar riesgo concentrado.
          </p>
        )}
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-1 shrink-0">
        <button
          onClick={() => setActiveTab('positions')}
          className={cn('px-4 py-1.5 text-xs font-medium rounded-t transition-colors',
            activeTab === 'positions' ? 'bg-surface-100 text-white border-b-2 border-accent' : 'text-gray-500 hover:text-gray-300'
          )}
        >
          <Wallet size={12} className="inline mr-1.5" />
          Posiciones Abiertas ({positions.length})
        </button>
        <button
          onClick={() => setActiveTab('history')}
          className={cn('px-4 py-1.5 text-xs font-medium rounded-t transition-colors',
            activeTab === 'history' ? 'bg-surface-100 text-white border-b-2 border-accent' : 'text-gray-500 hover:text-gray-300'
          )}
        >
          <History size={12} className="inline mr-1.5" />
          Historial de Trades ({tradeHistory.length})
        </button>
      </div>

      {/* Table area */}
      <div className="flex-1 panel overflow-hidden flex flex-col">
        {activeTab === 'positions' ? (
          <>
            <div className="panel-header">
              <span className="flex items-center gap-2">
                <Wallet size={14} />
                Posiciones Abiertas
              </span>
              <span className="text-xs text-gray-500">{positions.length} posiciones</span>
            </div>
            <div className="flex-1 overflow-auto">
              {positions.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-full text-gray-500">
                  <Wallet size={40} className="mb-3 text-gray-600" />
                  <p className="text-sm">No hay posiciones abiertas</p>
                  <p className="text-xs text-gray-600 mt-1">
                    Ve al Scanner, ejecuta un escaneo y compra una señal
                  </p>
                </div>
              ) : (
                <table className="w-full">
                  <thead className="sticky top-0 bg-surface-100 z-10">
                    {posTable.getHeaderGroups().map((headerGroup) => (
                      <tr key={headerGroup.id}>
                        {headerGroup.headers.map((header) => (
                          <th key={header.id} className="table-header text-left">
                            {flexRender(header.column.columnDef.header, header.getContext())}
                          </th>
                        ))}
                      </tr>
                    ))}
                  </thead>
                  <tbody>
                    {posTable.getRowModel().rows.map((row) => (
                      <tr key={row.id} className="table-row">
                        {row.getVisibleCells().map((cell) => (
                          <td key={cell.id} className="table-cell">
                            {flexRender(cell.column.columnDef.cell, cell.getContext())}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </>
        ) : (
          <>
            <div className="panel-header">
              <span className="flex items-center gap-2">
                <History size={14} />
                Historial de Trades
              </span>
              <span className="text-xs text-gray-500">{tradeHistory.length} trades cerrados</span>
            </div>
            <div className="flex-1 overflow-auto">
              {tradeHistory.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-full text-gray-500">
                  <History size={40} className="mb-3 text-gray-600" />
                  <p className="text-sm">No hay trades cerrados</p>
                  <p className="text-xs text-gray-600 mt-1">
                    Vende una posición abierta para registrar el trade
                  </p>
                </div>
              ) : (
                <table className="w-full">
                  <thead className="sticky top-0 bg-surface-100 z-10">
                    {tradeTable.getHeaderGroups().map((headerGroup) => (
                      <tr key={headerGroup.id}>
                        {headerGroup.headers.map((header) => (
                          <th key={header.id} className="table-header text-left">
                            {flexRender(header.column.columnDef.header, header.getContext())}
                          </th>
                        ))}
                      </tr>
                    ))}
                  </thead>
                  <tbody>
                    {tradeTable.getRowModel().rows.map((row) => (
                      <tr key={row.id} className="table-row">
                        {row.getVisibleCells().map((cell) => (
                          <td key={cell.id} className="table-cell">
                            {flexRender(cell.column.columnDef.cell, cell.getContext())}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </>
        )}
      </div>

      {/* Sell Dialog */}
      {sellDialogOpen && sellPosition && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70" onClick={() => setSellDialogOpen(false)}>
          <div className="bg-surface-100 border border-white/10 rounded-xl p-6 w-[420px] shadow-2xl" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-white">Vender {sellPosition.ticker}</h3>
              <button onClick={() => setSellDialogOpen(false)} className="text-gray-500 hover:text-white">
                <X size={18} />
              </button>
            </div>

            <div className="space-y-3 mb-4">
              <div className="flex justify-between text-sm">
                <span className="text-gray-400">Empresa</span>
                <span className="text-white">{sellPosition.company}</span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-gray-400">Estrategia</span>
                <span className="text-white">{sellPosition.strategy}</span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-gray-400">Acciones</span>
                <span className="font-mono text-white">{sellPosition.shares.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-gray-400">Precio entrada</span>
                <span className="font-mono text-white">{formatCurrency(sellPosition.entryPrice)}</span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-gray-400">Invertido</span>
                <span className="font-mono text-accent">{formatCurrency(sellPosition.amount)}</span>
              </div>
            </div>

            <div className="mb-4">
              <label className="text-xs text-gray-400 mb-1 block">Precio de Venta (USD)</label>
              <input
                type="number"
                step="0.01"
                value={sellPrice}
                onChange={(e) => setSellPrice(e.target.value)}
                className="w-full px-3 py-2 bg-surface-200 border border-white/10 rounded-lg text-white font-mono focus:border-accent focus:outline-none"
                placeholder="Precio de venta..."
                autoFocus
              />
            </div>

            {/* P&L preview */}
            {sellPreview && (
              <div className={cn('rounded-lg p-3 mb-4', sellPreview.profit >= 0 ? 'bg-bullish/10 border border-bullish/20' : 'bg-bearish/10 border border-bearish/20')}>
                <div className="flex justify-between items-center">
                  <span className="text-xs text-gray-400">Resultado estimado</span>
                  <div className="text-right">
                    <div className={cn('text-lg font-bold font-mono', sellPreview.profit >= 0 ? 'text-bullish' : 'text-bearish')}>
                      {sellPreview.profit >= 0 ? '+' : ''}{formatCurrency(sellPreview.profit)}
                    </div>
                    <div className={cn('text-xs font-mono', sellPreview.profit >= 0 ? 'text-bullish' : 'text-bearish')}>
                      {formatPercent(sellPreview.profitPct)}
                    </div>
                  </div>
                </div>
              </div>
            )}

            <div className="flex gap-2">
              <button
                onClick={() => setSellDialogOpen(false)}
                className="flex-1 px-4 py-2 text-sm bg-surface-200 text-gray-300 rounded-lg hover:bg-surface-300 transition-colors"
              >
                Cancelar
              </button>
              <button
                onClick={handleConfirmSell}
                disabled={selling || !sellPrice || parseFloat(sellPrice) <= 0}
                className="flex-1 px-4 py-2 text-sm bg-accent text-white rounded-lg hover:bg-accent/80 transition-colors disabled:opacity-50 font-semibold flex items-center justify-center gap-1.5"
              >
                <DollarSign size={14} />
                {selling ? 'Vendiendo...' : 'Confirmar Venta'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
