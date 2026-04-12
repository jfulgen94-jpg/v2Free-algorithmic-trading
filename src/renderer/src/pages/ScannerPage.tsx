import { useState, useCallback, useEffect, useMemo } from 'react'
import { toast } from 'sonner'
import {
  useSignals, useIsScanning, useScanProgress, useSelectedTicker,
  useSelectedSignal, useBackendConnected, useSetIsScanning,
  useSetScanProgress, useAddScanResult, useSetSelectedTicker,
  useSetSelectedSignal, useAddPosition, Signal, ScanMeta,
} from '@/store'
import { SignalTable } from '@/components/SignalTable'
import { ScanControls } from '@/components/ScanControls'
import { ScanFlowSteps } from '@/components/ScanFlowSteps'
import { ScanMetaPanel } from '@/components/ScanMetaPanel'
import { TradingChart } from '@/components/TradingChart'
import { PairsSpreadChart } from '@/components/PairsSpreadChart'
import { useChartData } from '@/hooks/useChartData'
import { Clock, Download, AlertTriangle, DollarSign, X, ShoppingCart, Zap, Cpu } from 'lucide-react'
import { timeAgo, formatCurrency, cn } from '@/lib/utils'

// ─── Strategy Name Map ──────────────────────────────────────
const STRATEGY_NAMES: Record<string, string> = {
  pbs: 'PBS-BKS',
  momentum: 'Momentum SP500',
  momentum_nasdaq: 'Momentum NASDAQ',
  momentum_euro: 'Momentum EUROSTOXX',
  volatility: 'Volatilidad',
  pairs_sector: 'Pairs Trading Sector',
  momentum_dax: 'Momentum DAX',
  momentum_ftse: 'Momentum FTSE100',
  momentum_ibex: 'Momentum Ibex35',
  momentum_cac: 'Momentum CAC40',
  fr_pbs: 'FR — PBS-BKS',
  fr_momentum: 'FR — Momentum',
  fr_asimetria: 'FR — Asimetría',
  macro_pbs: 'Macro — PBS-BKS',
  macro_momentum: 'Macro — Momentum',
  macro_asimetria: 'Macro — Asimetría',
}

// ─── Regime helpers ──────────────────────────────────────────
const REGIME_LABEL_TO_KEY: Record<string, string> = {
  'PBS-BKS Normal':     'pbs',
  'Momentum SP500':     'momentum',
  'Momentum NASDAQ':    'momentum_nasdaq',
  'Momentum EuroStoxx': 'momentum_euro',
  'Volatilidad NASDAQ': 'volatility',
}
const REGIME_BADGE_CLASS: Record<string, string> = {
  BULL_QUIET:    'bg-green-900/30 text-green-300 border border-green-700/40',
  BULL_VOLATILE: 'bg-yellow-900/30 text-yellow-300 border border-yellow-700/40',
  BEAR_QUIET:    'bg-orange-900/30 text-orange-300 border border-orange-700/40',
  BEAR_VOLATILE: 'bg-red-900/30 text-red-300 border border-red-700/40',
  SIDEWAYS:      'bg-gray-800/50 text-gray-400 border border-gray-600/40',
}

export function ScannerPage() {
  const signals = useSignals()
  const isScanning = useIsScanning()
  const scanProgress = useScanProgress()
  const selectedTicker = useSelectedTicker()
  const selectedSignal = useSelectedSignal()
  const backendConnected = useBackendConnected()
  const setIsScanning = useSetIsScanning()
  const setScanProgress = useSetScanProgress()
  const addScanResult = useAddScanResult()
  const setSelectedTicker = useSetSelectedTicker()
  const setSelectedSignal = useSetSelectedSignal()
  const addPosition = useAddPosition()

  const [activeStrategy, setActiveStrategy] = useState<string | null>(null)
  const [lastScanTime, setLastScanTime] = useState<string | null>(null)
  const [lastScanMeta, setLastScanMeta] = useState<{ strategy: string; meta: ScanMeta } | null>(null)

  // Market regime state (fetched once on connect, refreshed every 30min)
  type RegimeResult = Awaited<ReturnType<typeof window.api.getMarketRegime>>
  const [regime, setRegime] = useState<RegimeResult | null>(null)

  // Derive set of recommended strategy keys from regime
  const recommendedStrategyKeys = useMemo<Set<string> | null>(() => {
    if (!regime?.recommended_strategies) return null
    return new Set(
      regime.recommended_strategies
        .map((label) => REGIME_LABEL_TO_KEY[label])
        .filter(Boolean)
    )
  }, [regime])

  useEffect(() => {
    if (!backendConnected) return
    let cancelled = false
    const fetch = async () => {
      try {
        const res = await window.api.getMarketRegime()
        if (!cancelled && !res.error) setRegime(res)
      } catch { /* advisory only */ }
    }
    fetch()
    const id = setInterval(fetch, 30 * 60_000)
    return () => { cancelled = true; clearInterval(id) }
  }, [backendConnected])

  // M12: Shared chart data hook (replaces duplicated chart loading logic)
  const { chartData, volumeData: chartVolume, loading: chartLoading } = useChartData(
    selectedTicker, '1y', backendConnected
  )
  const pairLeg2Ticker = selectedSignal?.pair_leg2 ?? null
  const { chartData: pairLeg2ChartData, loading: pairLeg2Loading } = useChartData(
    pairLeg2Ticker, '1y', backendConnected && Boolean(pairLeg2Ticker)
  )

  // Pairs-only spread/z-score series for dedicated chart panel.
  const pairsZData = useMemo(() => {
    if (!selectedSignal?.pair_ticker || !chartData || !pairLeg2ChartData || chartData.length < 80 || pairLeg2ChartData.length < 80) {
      return null
    }
    const beta = selectedSignal.hedge_ratio && selectedSignal.hedge_ratio > 0 ? selectedSignal.hedge_ratio : 1
    const mapLeg2 = new Map(pairLeg2ChartData.map((c) => [c.time, c.close]))

    const aligned: Array<{ time: number; spread: number }> = []
    for (const a of chartData) {
      const bClose = mapLeg2.get(a.time)
      if (!bClose || a.close <= 0 || bClose <= 0) continue
      const spread = Math.log(a.close) - beta * Math.log(bClose)
      aligned.push({ time: a.time, spread })
    }
    if (aligned.length < 80) return null

    const window = 60
    const series: Array<{ time: number; value: number }> = []
    for (let i = 0; i < aligned.length; i++) {
      if (i < window - 1) continue
      const slice = aligned.slice(i - window + 1, i + 1).map((v) => v.spread)
      const mean = slice.reduce((s, v) => s + v, 0) / slice.length
      const variance = slice.reduce((s, v) => s + (v - mean) * (v - mean), 0) / slice.length
      const std = Math.sqrt(variance)
      if (!std || std < 1e-8) continue
      const z = (aligned[i].spread - mean) / std
      series.push({ time: aligned[i].time, value: Number(z.toFixed(4)) })
    }
    return series.length > 0 ? series : null
  }, [selectedSignal, chartData, pairLeg2ChartData])

  // Buy dialog state
  const [buyDialogOpen, setBuyDialogOpen] = useState(false)
  const [buySignal, setBuySignal] = useState<Signal | null>(null)
  const [buyAmount, setBuyAmount] = useState('')
  const [kellyHint, setKellyHint] = useState<number | null>(null)
  const [kellyLoading, setKellyLoading] = useState(false)
  const [kellyBalance, setKellyBalance] = useState<string>(() => localStorage.getItem('kelly_balance') ?? '')

  // ─── Load real chart — handled by useChartData hook (M12) ──

  // ─── Run single strategy scan ─────────────────────────────
  const handleScan = useCallback(async (strategy: string) => {
    if (!backendConnected) {
      toast.error('Backend no conectado. Esperando conexión...')
      return
    }
    setIsScanning(true)
    setActiveStrategy(strategy)
    const name = STRATEGY_NAMES[strategy] || strategy
    setScanProgress(`Escaneando ${name}...`)
    toast.loading(`Escaneando ${name}... (puede tardar 2-5 min)`, { id: 'scan' })

    try {
      const result = await window.api.runScan(strategy)
      if (result.error) throw new Error(result.error)
      addScanResult(result)
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const meta = (result as any).meta as ScanMeta | undefined
      if (meta) {
        setLastScanMeta({ strategy, meta })
      }
      toast.success(`${name}: ${result.signals?.length || 0} señales encontradas (${result.duration}s)`, {
        id: 'scan', duration: 5000,
      })
      setLastScanTime(new Date().toISOString())
    } catch (err: any) {
      toast.error(`Error en ${name}: ${err.message}`, { id: 'scan' })
    } finally {
      setIsScanning(false)
      setActiveStrategy(null)
      setScanProgress('')
    }
  }, [backendConnected, addScanResult, setIsScanning, setScanProgress])

  // ─── Run ALL strategies via optimized endpoint (H6) ──────
  const handleScanAll = useCallback(async () => {
    if (!backendConnected) {
      toast.error('Backend no conectado.')
      return
    }
    setIsScanning(true)
    setActiveStrategy('all')
    setScanProgress('Escaneando TODAS las estrategias...')
    toast.loading('Escaneando TODAS las estrategias... (puede tardar 5-10 min)', { id: 'scan' })

    try {
      // H6: Use the optimized /api/scan-all endpoint instead of 5 individual calls
      const result = await window.api.runAllScans()
      if (result.error) throw new Error(result.error)

      // Process results from the combined response
      if (result.results && Array.isArray(result.results)) {
        for (const stratResult of result.results) {
          addScanResult(stratResult)
        }
      } else if (result.signals) {
        addScanResult({
          strategy: 'All',
          signals: result.signals,
          timestamp: new Date().toISOString(),
          duration: result.duration ?? 0,
        })
      }

      const totalSignals = result.count || result.signals?.length || 0
      const cacheInfo = result.from_weekly_cache ? ' (cache semanal)' : ''
      toast.success(`Escaneo completo: ${totalSignals} señales totales${cacheInfo}`, { id: 'scan', duration: 5000 })
      setLastScanTime(new Date().toISOString())
    } catch (err: any) {
      toast.error(`Error: ${err.message}`, { id: 'scan' })
    } finally {
      setIsScanning(false)
      setActiveStrategy(null)
      setScanProgress('')
    }
  }, [backendConnected, addScanResult, setIsScanning, setScanProgress])

  const onScan = useCallback((strategy: string) => {
    return handleScan(strategy)
  }, [handleScan])

  // ─── Export CSV — full field set ────────────────────────
  const handleExportCSV = useCallback(() => {
    if (signals.length === 0) { toast.error('No hay señales para exportar'); return }
    const esc = (v: unknown): string => {
      const s = String(v ?? '')
      return s.includes(',') || s.includes('"') || s.includes('\n')
        ? `"${s.replace(/"/g, '""')}"`
        : s
    }
    const headers = [
      'Ticker','Company','Strategy','Action','Price','Target','StopLoss',
      'R/R','Confidence','RSI','ADX','ROC_252','Pullback%','Sector',
      'MacroSector','MacroScore','FRStrategy','Volume','Timestamp',
    ]
    const rows = signals.map((s) => {
      const rrNum = s.ratio_rr != null && s.ratio_rr !== ''
        ? (typeof s.ratio_rr === 'number'
            ? s.ratio_rr.toFixed(2)
            : String(s.ratio_rr))
        : (s.price && s.target && s.stopLoss && s.price !== s.stopLoss
            ? ((s.target - s.price) / (s.price - s.stopLoss)).toFixed(2)
            : '')
      return [
        s.ticker, s.company, s.strategy, s.action,
        s.price, s.target, s.stopLoss,
        rrNum, s.confidence, s.rsi, s.adx ?? '',
        s.roc_252 ?? '', s.change,
        s.sector, s.macro_sector ?? '', s.macro_score ?? '',
        s.fr_strategy ?? '', s.volume, s.timestamp,
      ].map(esc).join(',')
    })
    const csv = [headers.join(','), ...rows].join('\n')
    const blob = new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `v2free_signals_${new Date().toISOString().slice(0, 10)}.csv`
    a.click()
    URL.revokeObjectURL(url)
    toast.success(`${signals.length} señales exportadas a CSV`)
  }, [signals])

  // ─── Handle Buy ───────────────────────────────────────────
  const handleOpenBuy = useCallback(async (signal: Signal) => {
    setBuySignal(signal)
    setBuyAmount('')
    setKellyHint(null)
    setBuyDialogOpen(true)
    // Auto-fetch Kelly sizing if a balance is saved
    const bal = parseFloat(localStorage.getItem('kelly_balance') ?? kellyBalance)
    if (!isNaN(bal) && bal > 0) {
      setKellyLoading(true)
      try {
        const res = await window.api.calcKelly({
          account_balance: bal,
          ticker: signal.ticker,
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          atr_pct: (signal as any).atr_pct ?? 2.5,
          entry_price: signal.price,
        })
        if (res && res.sizing && typeof res.sizing.invest_simple_usd === 'number') {
          setKellyHint(res.sizing.invest_simple_usd)
        }
      } catch {
        // silently ignore — Kelly is a hint, not required
      } finally {
        setKellyLoading(false)
      }
    }
  }, [kellyBalance])

  const handleConfirmBuy = useCallback(async () => {
    if (!buySignal || !buyAmount) return
    const amount = parseFloat(buyAmount)
    if (isNaN(amount) || amount <= 0) {
      toast.error('Introduce una cantidad válida')
      return
    }

    try {
      const result = await window.api.addPosition({
        ticker: buySignal.ticker,
        company: buySignal.company,
        entryPrice: buySignal.price,
        amount,
        strategy: buySignal.strategy,
        target: buySignal.target,
        stopLoss: buySignal.stopLoss,
        confidence: buySignal.confidence,
      })
      if (result.error) throw new Error(result.error)
      addPosition(result)
      toast.success(`Compra registrada: ${buySignal.ticker} — $${amount.toLocaleString()}`)
      setBuyDialogOpen(false)
    } catch (err: any) {
      toast.error(`Error: ${err.message}`)
    }
  }, [buySignal, buyAmount, addPosition])

  // ─── Ticker select from table ─────────────────────────────
  const handleSelectTicker = useCallback((ticker: string) => {
    setSelectedTicker(ticker)
    const signal = signals.find(s => s.ticker === ticker)
    if (signal) setSelectedSignal(signal)
  }, [signals, setSelectedTicker, setSelectedSignal])

  return (
    <div className="h-full flex flex-col gap-3 p-3 overflow-hidden">
      {/* Top bar */}
      <div className="flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-bold text-white">Scanner de Señales</h1>
          {lastScanTime && (
            <span className="text-xs text-gray-500 flex items-center gap-1">
              <Clock size={11} />
              Último scan: {timeAgo(lastScanTime)}
            </span>
          )}
          {backendConnected ? (
            <span className="badge-bullish text-[10px]">REAL — Yahoo Finance</span>
          ) : (
            <span className="badge-warning text-[10px] flex items-center gap-1">
              <AlertTriangle size={10} />
              BACKEND DESCONECTADO
            </span>
          )}
          {/* Market regime badge */}
          {regime?.regime && (
            <span
              className={cn('flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full font-medium', REGIME_BADGE_CLASS[regime.regime] ?? 'bg-gray-800 text-gray-400')}
              title={`${regime.description ?? ''} — F&G: ${regime.fear_greed?.score?.toFixed(0) ?? '?'} (${regime.fear_greed?.label ?? ''})`}
            >
              <Cpu size={9} />
              {regime.regime.replace('_', ' ')}
            </span>
          )}
          {scanProgress && (
            <span className="text-xs text-accent animate-pulse">{scanProgress}</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button onClick={handleExportCSV} className="btn-ghost flex items-center gap-1.5" disabled={signals.length === 0}>
            <Download size={14} />
            Exportar CSV
          </button>
        </div>
      </div>

      {/* Scan controls */}
      <div className="shrink-0">
        <ScanControls
          isScanning={isScanning}
          activeStrategy={activeStrategy}
          onScan={onScan}
          onScanAll={handleScanAll}
        />
      </div>

      {/* Pipeline flow steps — shown during scan */}
      {isScanning && activeStrategy && (
        <div className="shrink-0 panel px-3 py-1">
          <ScanFlowSteps strategy={activeStrategy} isScanning={isScanning} />
        </div>
      )}

      {/* Scan meta context panel — shown after scan completes */}
      {!isScanning && lastScanMeta && (
        <ScanMetaPanel strategy={lastScanMeta.strategy} meta={lastScanMeta.meta} />
      )}

      {/* Main content: table + chart + detail */}
      <div className="flex-1 flex gap-3 overflow-hidden min-h-0">
        {/* Signal table */}
        <div className="flex-1 panel overflow-hidden flex flex-col">
          <div className="panel-header">
            <span>Señales {signals.length > 0 ? `(${signals.length})` : ''}</span>
            {signals.length > 0 && selectedSignal && (
              <button
                onClick={() => handleOpenBuy(selectedSignal)}
                className="btn-success flex items-center gap-1 text-xs py-1 px-2"
              >
                <ShoppingCart size={12} />
                Comprar {selectedSignal.ticker}
              </button>
            )}
          </div>
          <div className="flex-1 overflow-hidden">
            {signals.length === 0 && !isScanning ? (
              <div className="flex flex-col items-center justify-center h-full text-gray-500">
                <AlertTriangle size={40} className="mb-3 text-gray-600" />
                <p className="text-sm">No hay señales</p>
                <p className="text-xs text-gray-600 mt-1">
                  {backendConnected
                    ? 'Ejecuta un escaneo para descubrir oportunidades'
                    : 'Esperando conexión con el backend Python...'}
                </p>
              </div>
            ) : (
              <SignalTable
                signals={signals}
                onSelectTicker={handleSelectTicker}
                selectedTicker={selectedTicker}
                activeStrategy={lastScanMeta?.strategy ?? null}
                recommendedStrategyKeys={recommendedStrategyKeys}
              />
            )}
          </div>
        </div>

        {/* Right panel: chart + signal detail */}
        <div className="w-[480px] shrink-0 flex flex-col gap-3 min-h-0">
          {/* Chart */}
          <div className="flex-1 panel overflow-hidden flex flex-col">
            <div className="panel-header">
              <span>Gráfico {selectedTicker ? `— ${selectedTicker}` : ''}</span>
              <span className="text-xs text-gray-500">1Y Diario</span>
            </div>
            <div className="flex-1">
              {chartLoading ? (
                <div className="flex items-center justify-center h-full text-gray-500 text-sm">
                  Cargando gráfico...
                </div>
              ) : chartData ? (
                <TradingChart
                  candlestickData={chartData as any}
                  volumeData={(chartVolume || undefined) as any}
                  ticker={selectedTicker || ''}
                  height={300}
                />
              ) : (
                <div className="flex items-center justify-center h-full text-gray-600 text-xs">
                  Selecciona un ticker para ver el gráfico
                </div>
              )}
            </div>
          </div>

          {/* Pairs-specific spread view */}
          {selectedSignal?.pair_ticker && (
            <div className="panel shrink-0 overflow-hidden">
              <div className="panel-header">
                <span>Pairs View — {selectedSignal.pair_ticker}</span>
                <span className="text-xs text-gray-500">Z-score spread (60d)</span>
              </div>
              <div>
                {pairLeg2Loading ? (
                  <div className="px-3 py-6 text-xs text-gray-500">Cargando segunda pata del par...</div>
                ) : pairsZData && pairsZData.length > 10 ? (
                  <PairsSpreadChart
                    data={pairsZData as any}
                    pairLabel={selectedSignal.pair_ticker}
                    entryZ={2.0}
                    exitZ={0.5}
                    height={170}
                  />
                ) : (
                  <div className="px-3 py-6 text-xs text-gray-600">
                    No hay suficientes datos para construir el spread del par.
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Signal detail card */}
          {selectedSignal && (
            <div className="panel shrink-0">
              <div className="panel-header">
                <span>{selectedSignal.ticker} — Detalle</span>
                <span className={cn('badge', selectedSignal.action === 'BUY' ? 'badge-bullish' : 'badge-bearish')}>
                  {selectedSignal.action}
                </span>
              </div>
              <div className="p-3 grid grid-cols-3 gap-2 text-xs">
                <div>
                  <span className="text-gray-500">Precio</span>
                  <div className="font-mono text-white">${selectedSignal.price.toFixed(2)}</div>
                </div>
                <div>
                  <span className="text-gray-500">Target</span>
                  <div className="font-mono text-bullish">${selectedSignal.target.toFixed(2)}</div>
                </div>
                <div>
                  <span className="text-gray-500">Stop Loss</span>
                  <div className="font-mono text-bearish">${selectedSignal.stopLoss.toFixed(2)}</div>
                </div>
                <div>
                  <span className="text-gray-500">Confianza</span>
                  <div className="font-mono text-white">{selectedSignal.confidence}%</div>
                </div>
                <div>
                  <span className="text-gray-500">RSI</span>
                  <div className="font-mono text-white">{selectedSignal.rsi.toFixed(1)}</div>
                </div>
                <div>
                  <span className="text-gray-500">Pullback</span>
                  <div className="font-mono text-bearish">{selectedSignal.change.toFixed(1)}%</div>
                </div>
                <div>
                  <span className="text-gray-500">Sector</span>
                  <div className="text-gray-300 truncate">{selectedSignal.sector}</div>
                </div>
                <div>
                  <span className="text-gray-500">Volumen</span>
                  <div className="font-mono text-gray-300">{selectedSignal.volume}</div>
                </div>
                <div>
                  <span className="text-gray-500">Estrategia</span>
                  <div className="text-accent truncate">{selectedSignal.strategy}</div>
                </div>
                {selectedSignal.pair_ticker && (
                  <>
                    <div>
                      <span className="text-gray-500">Par</span>
                      <div className="font-mono text-cyan-300">{selectedSignal.pair_ticker}</div>
                    </div>
                    <div>
                      <span className="text-gray-500">Z-Score</span>
                      <div className={cn('font-mono', (selectedSignal.zscore ?? 0) >= 0 ? 'text-bearish' : 'text-bullish')}>
                        {selectedSignal.zscore != null ? `${selectedSignal.zscore >= 0 ? '+' : ''}${selectedSignal.zscore.toFixed(2)}` : '—'}
                      </div>
                    </div>
                    <div>
                      <span className="text-gray-500">Beta hedge</span>
                      <div className="font-mono text-gray-300">
                        {selectedSignal.hedge_ratio != null ? selectedSignal.hedge_ratio.toFixed(2) : '—'}
                      </div>
                    </div>
                  </>
                )}
              </div>
              <div className="px-3 pb-3">
                <button
                  onClick={() => handleOpenBuy(selectedSignal)}
                  className="w-full btn-success flex items-center justify-center gap-2"
                >
                  <ShoppingCart size={14} />
                  Comprar {selectedSignal.ticker}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* ─── Buy Dialog ─────────────────────────────────────── */}
      {buyDialogOpen && buySignal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
          <div className="panel w-[420px] shadow-2xl">
            <div className="panel-header">
              <span className="flex items-center gap-2">
                <DollarSign size={16} className="text-bullish" />
                Comprar {buySignal.ticker}
              </span>
              <button onClick={() => setBuyDialogOpen(false)} className="text-gray-500 hover:text-white">
                <X size={16} />
              </button>
            </div>
            <div className="p-4 space-y-4">
              {/* Signal summary */}
              <div className="grid grid-cols-2 gap-3 p-3 bg-surface-50 rounded-lg">
                <div>
                  <span className="text-[10px] text-gray-500 uppercase">Ticker</span>
                  <div className="text-white font-bold">{buySignal.ticker}</div>
                  <div className="text-xs text-gray-400">{buySignal.company}</div>
                </div>
                <div>
                  <span className="text-[10px] text-gray-500 uppercase">Precio</span>
                  <div className="text-white font-mono font-bold">${buySignal.price.toFixed(2)}</div>
                  <div className="text-xs text-gray-400">{buySignal.strategy}</div>
                </div>
                <div>
                  <span className="text-[10px] text-gray-500 uppercase">Target</span>
                  <div className="text-bullish font-mono">${buySignal.target.toFixed(2)}</div>
                  <div className="text-xs text-bullish/60">+{((buySignal.target / buySignal.price - 1) * 100).toFixed(1)}%</div>
                </div>
                <div>
                  <span className="text-[10px] text-gray-500 uppercase">Stop Loss</span>
                  <div className="text-bearish font-mono">${buySignal.stopLoss.toFixed(2)}</div>
                  <div className="text-xs text-bearish/60">{((buySignal.stopLoss / buySignal.price - 1) * 100).toFixed(1)}%</div>
                </div>
              </div>

              {/* Kelly balance setup (shown only if no balance saved) */}
              {!kellyBalance && (
                <div className="flex items-center gap-2 p-2 bg-yellow-900/20 border border-yellow-800/30 rounded-lg">
                  <Zap size={12} className="text-yellow-400 shrink-0" />
                  <span className="text-[10px] text-yellow-300">Para sugerencias Kelly, ingresa tu capital:</span>
                  <input
                    type="number"
                    placeholder="Ej: 50000"
                    className="input text-xs py-0.5 px-2 w-28 font-mono"
                    onBlur={(e) => {
                      const val = e.target.value
                      if (val && parseFloat(val) > 0) {
                        setKellyBalance(val)
                        localStorage.setItem('kelly_balance', val)
                      }
                    }}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') (e.target as HTMLInputElement).blur()
                    }}
                  />
                </div>
              )}

              {/* Amount input */}
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-xs text-gray-400">
                    ¿Cuánto quieres invertir? (USD)
                  </label>
                  {kellyLoading && (
                    <span className="text-[10px] text-accent animate-pulse flex items-center gap-1">
                      <Zap size={10} /> Calculando Kelly...
                    </span>
                  )}
                  {!kellyLoading && kellyHint !== null && (
                    <button
                      onClick={() => setBuyAmount(String(Math.round(kellyHint)))}
                      className="flex items-center gap-1 text-[10px] px-2 py-0.5 rounded bg-accent/20 text-accent hover:bg-accent/30 transition-colors"
                      title="Basado en Kelly Criterion con tu historial de trades"
                    >
                      <Zap size={10} />
                      Kelly: {formatCurrency(kellyHint)}
                    </button>
                  )}
                </div>
                <div className="relative">
                  <DollarSign size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" />
                  <input
                    type="number"
                    value={buyAmount}
                    onChange={(e) => setBuyAmount(e.target.value)}
                    placeholder="Ej: 5000"
                    className="input pl-8 text-lg font-mono"
                    autoFocus
                    min={1}
                    step={100}
                  />
                </div>
              </div>

              {/* Calculated shares */}
              {buyAmount && parseFloat(buyAmount) > 0 && (
                <div className="p-3 bg-surface-50 rounded-lg space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-gray-500">Acciones</span>
                    <span className="font-mono text-white">
                      {(parseFloat(buyAmount) / buySignal.price).toFixed(2)}
                    </span>
                  </div>
                  <div className="flex justify-between text-xs">
                    <span className="text-gray-500">Riesgo (hasta stop loss)</span>
                    <span className="font-mono text-bearish">
                      -${(parseFloat(buyAmount) * (1 - buySignal.stopLoss / buySignal.price)).toFixed(2)}
                    </span>
                  </div>
                  <div className="flex justify-between text-xs">
                    <span className="text-gray-500">Beneficio potencial (target)</span>
                    <span className="font-mono text-bullish">
                      +${(parseFloat(buyAmount) * (buySignal.target / buySignal.price - 1)).toFixed(2)}
                    </span>
                  </div>
                </div>
              )}

              {/* Quick amounts */}
              <div className="flex gap-2">
                {[1000, 2500, 5000, 10000].map((amt) => (
                  <button
                    key={amt}
                    onClick={() => setBuyAmount(String(amt))}
                    className={cn(
                      'flex-1 py-1.5 rounded text-xs font-mono transition-colors',
                      buyAmount === String(amt)
                        ? 'bg-accent text-white'
                        : 'bg-surface-50 text-gray-400 hover:text-white hover:bg-white/5'
                    )}
                  >
                    ${amt >= 1000 ? `${amt / 1000}K` : amt}
                  </button>
                ))}
              </div>

              {/* Confirm */}
              <button
                onClick={handleConfirmBuy}
                disabled={!buyAmount || parseFloat(buyAmount) <= 0}
                className="w-full btn-success py-3 text-sm font-semibold disabled:opacity-30"
              >
                Confirmar Compra — {buyAmount ? formatCurrency(parseFloat(buyAmount)) : '$0.00'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
