import { useState, useCallback, useEffect } from 'react'
import { toast } from 'sonner'
import {
  useSignals, useIsScanning, useScanProgress, useSelectedTicker,
  useSelectedSignal, useBackendConnected, useSetIsScanning,
  useSetScanProgress, useAddScanResult, useSetSelectedTicker,
  useSetSelectedSignal, useAddPosition, Signal,
} from '@/store'
import { SignalTable } from '@/components/SignalTable'
import { ScanControls } from '@/components/ScanControls'
import { TradingChart } from '@/components/TradingChart'
import { useChartData } from '@/hooks/useChartData'
import { Clock, Download, AlertTriangle, DollarSign, X, ShoppingCart } from 'lucide-react'
import { timeAgo, formatCurrency, cn } from '@/lib/utils'

// ─── Strategy Name Map ──────────────────────────────────────
const STRATEGY_NAMES: Record<string, string> = {
  pbs: 'PBS-BKS',
  momentum: 'Momentum SP500',
  momentum_nasdaq: 'Momentum NASDAQ',
  momentum_euro: 'Momentum EUROSTOXX',
  volatility: 'Volatilidad',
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

  // M12: Shared chart data hook (replaces duplicated chart loading logic)
  const { chartData, volumeData: chartVolume, loading: chartLoading } = useChartData(
    selectedTicker, '1y', backendConnected
  )

  // Buy dialog state
  const [buyDialogOpen, setBuyDialogOpen] = useState(false)
  const [buySignal, setBuySignal] = useState<Signal | null>(null)
  const [buyAmount, setBuyAmount] = useState('')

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
        addScanResult(result)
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

  // ─── Export CSV ───────────────────────────────────────────
  // ─── Export CSV — M5: proper quoting to escape commas ────
  const handleExportCSV = useCallback(() => {
    if (signals.length === 0) { toast.error('No hay señales para exportar'); return }
    const esc = (v: unknown): string => {
      const s = String(v ?? '')
      return s.includes(',') || s.includes('"') || s.includes('\n')
        ? `"${s.replace(/"/g, '""')}"`
        : s
    }
    const rows = signals.map((s) =>
      [s.ticker, s.company, s.strategy, s.action, s.price, s.target, s.stopLoss, s.confidence, s.rsi, s.sector].map(esc).join(',')
    )
    const csv = ['Ticker,Company,Strategy,Action,Price,Target,StopLoss,Confidence,RSI,Sector', ...rows].join('\n')
    const blob = new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `v2free_signals_${new Date().toISOString().slice(0, 10)}.csv`
    a.click()
    URL.revokeObjectURL(url)
    toast.success('Señales exportadas a CSV')
  }, [signals])

  // ─── Handle Buy ───────────────────────────────────────────
  const handleOpenBuy = useCallback((signal: Signal) => {
    setBuySignal(signal)
    setBuyAmount('')
    setBuyDialogOpen(true)
  }, [])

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
          onScan={handleScan}
          onScanAll={handleScanAll}
        />
      </div>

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
                  candlestickData={chartData}
                  volumeData={chartVolume || undefined}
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

              {/* Amount input */}
              <div>
                <label className="text-xs text-gray-400 mb-1.5 block">
                  ¿Cuánto quieres invertir? (USD)
                </label>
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
