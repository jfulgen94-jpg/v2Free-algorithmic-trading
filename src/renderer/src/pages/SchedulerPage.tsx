import { useState, useEffect, useCallback } from 'react'
import { toast } from 'sonner'
import { useBackendConnected, useAddScanResult } from '@/store'
import {
  Clock,
  Play,
  Pause,
  Trash2,
  Plus,
  Calendar,
  AlertTriangle,
  CheckCircle,
  RefreshCw,
  ShieldOff,
  Shield,
  Settings2,
  Cpu,
  TrendingUp,
  TrendingDown,
  Minus,
} from 'lucide-react'
import { cn } from '@/lib/utils'

// ─── Scheduler: program scans on a weekly schedule ──────────
// Schedules are persisted to the local settings file.
// When the app is open, scheduled scans run automatically.
// "Even with app off" uses the backend's /api/scheduler/* endpoints.

interface ScheduleEntry {
  id: string
  strategy: string
  label: string
  enabled: boolean
  days: number[]        // 0=Sun, 1=Mon, ... 6=Sat
  time: string          // HH:MM format
  lastRun?: string      // ISO timestamp
  lastResult?: string   // e.g. "12 señales"
}

// Maps regime recommended_strategy labels → strategy keys used in ScheduleEntry
const REGIME_LABEL_TO_KEY: Record<string, string> = {
  'PBS-BKS Normal':     'pbs',
  'Momentum SP500':     'momentum',
  'Momentum NASDAQ':    'momentum_nasdaq',
  'Momentum EuroStoxx': 'momentum_euro',
  'Volatilidad NASDAQ': 'volatility',
}

const REGIME_COLORS: Record<string, string> = {
  BULL_QUIET:    'text-bullish bg-green-900/20 border-green-700/40',
  BULL_VOLATILE: 'text-yellow-300 bg-yellow-900/20 border-yellow-700/40',
  BEAR_QUIET:    'text-orange-300 bg-orange-900/20 border-orange-700/40',
  BEAR_VOLATILE: 'text-bearish bg-red-900/20 border-red-700/40',
  SIDEWAYS:      'text-gray-300 bg-gray-800/40 border-gray-600/40',
}
const STRATEGIES = [
  { key: 'pbs', label: 'PBS-BKS Normal' },
  { key: 'momentum', label: 'Momentum SP500' },
  { key: 'momentum_nasdaq', label: 'Momentum NASDAQ' },
  { key: 'momentum_euro', label: 'Momentum EUROSTOXX' },
  { key: 'volatility', label: 'Volatilidad NASDAQ' },
  { key: 'pairs_sector', label: 'Pairs Trading Sector' },
  { key: 'all', label: 'Ejecutar Todos' },
]

const DAY_NAMES = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb']

const DEFAULT_SCHEDULES: ScheduleEntry[] = [
  {
    id: 'default-weekly',
    strategy: 'all',
    label: 'Escaneo semanal completo',
    enabled: false,
    days: [1], // Monday
    time: '09:30',
  },
]

export function SchedulerPage() {
  const backendConnected = useBackendConnected()
  const addScanResult = useAddScanResult()
  const [schedules, setSchedules] = useState<ScheduleEntry[]>(DEFAULT_SCHEDULES)
  const [loaded, setLoaded] = useState(false)
  const [runningId, setRunningId] = useState<string | null>(null)
  const [showAdd, setShowAdd] = useState(false)

  // Drawdown shutdown state
  const [ddShutdown, setDdShutdown] = useState(false)
  const [ddInfo, setDdInfo] = useState<{ drawdown_pct: number; peak: number; current: number; message: string } | null>(null)
  const [ddThreshold, setDdThreshold] = useState(20)
  const [showDdSettings, setShowDdSettings] = useState(false)

  // Market regime state
  type RegimeResult = Awaited<ReturnType<typeof window.api.getMarketRegime>>
  const [regime, setRegime] = useState<RegimeResult | null>(null)
  const [regimeLoading, setRegimeLoading] = useState(false)
  const [autoRegime, setAutoRegime] = useState(false)

  // Load schedules from settings on mount
  useEffect(() => {
    window.api.loadSettings().then((settings: Record<string, any>) => {
      if (settings?.schedules && Array.isArray(settings.schedules)) {
        setSchedules(settings.schedules)
      }
      if (typeof settings?.ddThreshold === 'number') {
        setDdThreshold(settings.ddThreshold)
      }
      if (typeof settings?.autoRegime === 'boolean') {
        setAutoRegime(settings.autoRegime)
      }
      setLoaded(true)
    }).catch(() => setLoaded(true))
  }, [])

  // Persist schedules
  const persistSchedules = useCallback((updated: ScheduleEntry[]) => {
    window.api.loadSettings().then((settings: Record<string, any>) => {
      window.api.saveSettings({ ...settings, schedules: updated })
    })
  }, [])

  // Check drawdown status every 5 minutes (and on load)
  const refreshDrawdown = useCallback(async () => {
    if (!backendConnected) return
    try {
      const res = await window.api.checkDrawdown(ddThreshold)
      setDdShutdown(res.shutdown)
      setDdInfo({ drawdown_pct: res.drawdown_pct, peak: res.peak, current: res.current, message: res.message })
    } catch {
      // ignore — drawdown check is advisory only
    }
  }, [backendConnected, ddThreshold])

  useEffect(() => {
    if (!loaded || !backendConnected) return
    refreshDrawdown()
    const interval = setInterval(refreshDrawdown, 5 * 60_000)
    return () => clearInterval(interval)
  }, [loaded, backendConnected, refreshDrawdown])

  // Fetch market regime on load + every 30 minutes
  const refreshRegime = useCallback(async () => {
    if (!backendConnected) return
    setRegimeLoading(true)
    try {
      const res = await window.api.getMarketRegime()
      setRegime(res.error ? null : res)
    } catch {
      // ignore — regime is advisory
    } finally {
      setRegimeLoading(false)
    }
  }, [backendConnected])

  useEffect(() => {
    if (!loaded || !backendConnected) return
    refreshRegime()
    const interval = setInterval(refreshRegime, 30 * 60_000)
    return () => clearInterval(interval)
  }, [loaded, backendConnected, refreshRegime])

  // Check scheduled scans every 30 seconds
  useEffect(() => {
    if (!loaded || !backendConnected) return

    const checkSchedule = () => {
      // Skip all scans when drawdown shutdown is active
      if (ddShutdown) return

      const now = new Date()
      const currentDay = now.getDay()
      const currentTime = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`

      // Regime-recommended strategy keys (empty = allow all)
      const allowedKeys: Set<string> | null =
        autoRegime && regime?.recommended_strategies
          ? new Set([
              'all', // 'all' always allowed
              ...regime.recommended_strategies
                .map((label) => REGIME_LABEL_TO_KEY[label])
                .filter(Boolean),
            ])
          : null

      for (const entry of schedules) {
        if (!entry.enabled) continue
        if (!entry.days.includes(currentDay)) continue
        if (entry.time !== currentTime) continue

        // Regime auto-filter
        if (allowedKeys && !allowedKeys.has(entry.strategy)) continue

        // Check if already ran this minute
        if (entry.lastRun) {
          const lastRunDate = new Date(entry.lastRun)
          const diffMs = now.getTime() - lastRunDate.getTime()
          if (diffMs < 60_000) continue // Already ran within last minute
        }

        // Execute scheduled scan
        runScheduledScan(entry)
      }
    }

    const interval = setInterval(checkSchedule, 30_000)
    // Check immediately
    checkSchedule()
    return () => clearInterval(interval)
  }, [loaded, backendConnected, schedules, ddShutdown, autoRegime, regime])

  const runScheduledScan = async (entry: ScheduleEntry) => {
    // Guard: Drawdown shutdown
    if (ddShutdown) {
      toast.error(`Scan bloqueado — Drawdown shutdown activo (${ddInfo?.drawdown_pct.toFixed(1)}% caída)`, { duration: 5000 })
      return
    }
    setRunningId(entry.id)
    toast.loading(`Ejecutando scan programado: ${entry.label}`, { id: `sched-${entry.id}` })

    try {
      let result: any
      if (entry.strategy === 'all') {
        result = await window.api.runAllScans()
      } else {
        result = await window.api.runScan(entry.strategy)
      }

      if (result && !result.error) {
        if (result.signals) {
          addScanResult(result)
        } else if (result.results) {
          // scan-all returns results array
          for (const r of result.results) {
            addScanResult(r)
          }
        }

        const count = result.count || result.signals?.length || 0
        // Update entry
        setSchedules((prev) => {
          const updated = prev.map((s) =>
            s.id === entry.id
              ? { ...s, lastRun: new Date().toISOString(), lastResult: `${count} señales` }
              : s
          )
          persistSchedules(updated)
          return updated
        })

        toast.success(`${entry.label}: ${count} señales`, {
          id: `sched-${entry.id}`,
          duration: 5000,
        })
      }
    } catch (err: any) {
      toast.error(`Error en scan programado: ${err.message}`, { id: `sched-${entry.id}` })
    } finally {
      setRunningId(null)
    }
  }

  const toggleEntry = (id: string) => {
    setSchedules((prev) => {
      const updated = prev.map((s) => (s.id === id ? { ...s, enabled: !s.enabled } : s))
      persistSchedules(updated)
      return updated
    })
  }

  const removeEntry = (id: string) => {
    setSchedules((prev) => {
      const updated = prev.filter((s) => s.id !== id)
      persistSchedules(updated)
      return updated
    })
  }

  const addEntry = (entry: ScheduleEntry) => {
    setSchedules((prev) => {
      const updated = [...prev, entry]
      persistSchedules(updated)
      return updated
    })
    setShowAdd(false)
  }

  if (!loaded) {
    return (
      <div className="h-full flex items-center justify-center text-gray-500 text-sm">
        Cargando programaciones...
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col gap-3 p-3 overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-bold text-white flex items-center gap-2">
            <Clock size={20} className="text-accent" />
            Scheduler
          </h1>
          <span className="text-xs text-gray-500">Programa escaneos automáticos</span>
          {!backendConnected && (
            <span className="badge-warning text-[10px] flex items-center gap-1">
              <AlertTriangle size={10} />
              BACKEND DESCONECTADO
            </span>
          )}
        </div>
        <button onClick={() => setShowAdd(true)} className="btn-primary flex items-center gap-1.5">
          <Plus size={14} />
          Nueva Programación
        </button>
      </div>

      {/* Drawdown shutdown banner */}
      {ddShutdown && ddInfo && (
        <div className="shrink-0 p-3 rounded-lg bg-red-900/30 border border-red-700/50 flex items-start gap-3">
          <ShieldOff size={16} className="text-red-400 mt-0.5 shrink-0" />
          <div className="flex-1 min-w-0">
            <p className="text-xs font-semibold text-red-300">⛔ DRAWDOWN SHUTDOWN — Escaneos automáticos desactivados</p>
            <p className="text-[10px] text-red-400/80 mt-0.5">
              Equity caída {ddInfo.drawdown_pct.toFixed(1)}% desde el pico (${ddInfo.peak.toFixed(0)} → ${ddInfo.current.toFixed(0)}).
              Umbral: {ddThreshold}%. Los scans manuales siguen disponibles.
            </p>
          </div>
          <button
            onClick={refreshDrawdown}
            className="text-red-400 hover:text-red-200 shrink-0"
            title="Re-verificar drawdown"
          >
            <RefreshCw size={12} />
          </button>
        </div>
      )}

      {!ddShutdown && ddInfo && (
        <div className="shrink-0 px-3 py-1.5 rounded-lg bg-green-900/15 border border-green-800/30 flex items-center gap-2">
          <Shield size={12} className="text-green-400 shrink-0" />
          <span className="text-[10px] text-green-400/80">{ddInfo.message}</span>
        </div>
      )}

      {/* Info banner */}
      <div className="shrink-0 p-3 rounded-lg bg-accent/5 border border-accent/20 text-xs text-gray-400 flex items-start justify-between gap-3">
        <p>
          <span className="text-accent font-medium">Escaneos programados:</span> Se ejecutan automáticamente
          mientras la app esté abierta. Configura día y hora para cada estrategia.
        </p>
        <button
          onClick={() => setShowDdSettings(!showDdSettings)}
          className="shrink-0 text-gray-500 hover:text-gray-300 flex items-center gap-1"
          title="Configurar umbral de drawdown shutdown"
        >
          <Settings2 size={12} />
          <span className="text-[10px]">DD</span>
        </button>
      </div>

      {/* Drawdown threshold config */}
      {showDdSettings && (
        <div className="shrink-0 p-3 rounded-lg bg-surface-100 border border-white/10 text-xs flex items-center gap-3">
          <ShieldOff size={12} className="text-warning shrink-0" />
          <span className="text-gray-400">Parar scans si equity cae más de:</span>
          <input
            type="number"
            min={5}
            max={50}
            step={5}
            value={ddThreshold}
            onChange={(e) => setDdThreshold(Number(e.target.value))}
            className="w-16 px-2 py-0.5 bg-surface-200 border border-white/10 rounded text-white font-mono text-xs focus:border-accent focus:outline-none"
          />
          <span className="text-gray-500">%</span>
          <button
            onClick={async () => {
              const settings = await window.api.loadSettings()
              await window.api.saveSettings({ ...settings, ddThreshold })
              await refreshDrawdown()
              setShowDdSettings(false)
              toast.success(`Umbral drawdown: ${ddThreshold}%`)
            }}
            className="px-2 py-0.5 bg-accent text-white rounded text-xs hover:bg-accent/80"
          >
            Guardar
          </button>
        </div>
      )}

      {/* Market Regime panel */}
      <div className={cn(
        'shrink-0 p-3 rounded-lg border text-xs',
        regime?.regime ? REGIME_COLORS[regime.regime] : 'bg-surface-100/30 border-white/10 text-gray-500'
      )}>
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 min-w-0">
            <Cpu size={13} className="shrink-0" />
            <span className="font-semibold">
              {regimeLoading
                ? 'Detectando régimen...'
                : regime?.regime
                  ? regime.regime.replace('_', ' ')
                  : 'Régimen de mercado'}
            </span>
            {regime?.fear_greed && (
              <span className="text-[10px] opacity-70">
                F&G: {regime.fear_greed.score.toFixed(0)} — {regime.fear_greed.label}
              </span>
            )}
            {regime?.metrics && (
              regime.metrics.above_sma200
                ? <TrendingUp size={11} className="text-bullish shrink-0" />
                : <TrendingDown size={11} className="text-bearish shrink-0" />
            )}
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {/* Auto-régimen toggle */}
            <span className="text-[10px] opacity-60">Auto-régimen</span>
            <button
              onClick={async () => {
                const next = !autoRegime
                setAutoRegime(next)
                const settings = await window.api.loadSettings()
                window.api.saveSettings({ ...settings, autoRegime: next })
                toast.success(next
                  ? 'Auto-régimen ON — scans filtrados por régimen'
                  : 'Auto-régimen OFF — todos los scans activos')
              }}
              className={cn(
                'w-9 h-4.5 rounded-full transition-colors duration-200 relative',
                autoRegime ? 'bg-accent' : 'bg-gray-600'
              )}
              title="Cuando está activo, el scheduler solo ejecuta las estrategias recomendadas por el régimen actual"
            >
              <div className={cn(
                'w-3.5 h-3.5 rounded-full bg-white absolute top-0.5 transition-transform duration-200',
                autoRegime ? 'translate-x-4' : 'translate-x-0.5'
              )} />
            </button>
            <button
              onClick={refreshRegime}
              disabled={regimeLoading || !backendConnected}
              className="opacity-50 hover:opacity-100 disabled:opacity-30"
              title="Actualizar régimen (descarga datos SPY)"
            >
              <RefreshCw size={11} className={regimeLoading ? 'animate-spin' : ''} />
            </button>
          </div>
        </div>

        {regime?.description && (
          <p className="mt-1.5 text-[10px] opacity-70 leading-relaxed">{regime.description}</p>
        )}

        {regime?.recommended_strategies && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            <span className="text-[9px] opacity-50 uppercase tracking-wide">Recomendadas:</span>
            {regime.recommended_strategies.map((s) => {
              const key = REGIME_LABEL_TO_KEY[s]
              const isScheduled = schedules.some((e) => e.strategy === key && e.enabled)
              return (
                <span
                  key={s}
                  className={cn(
                    'text-[9px] px-1.5 py-0.5 rounded font-medium',
                    isScheduled ? 'bg-white/20 text-white' : 'bg-white/10 opacity-60'
                  )}
                  title={isScheduled ? 'Tiene scan programado y activo' : 'Sin scan programado'}
                >
                  {s}
                </span>
              )
            })}
          </div>
        )}

        {regime?.risk_adjustment && (
          <div className="mt-2 flex gap-3 text-[9px] opacity-60">
            <span>Tamaño posición: <strong>{(regime.risk_adjustment.position_size_multiplier * 100).toFixed(0)}%</strong></span>
            <span>Máx. posiciones: <strong>{regime.risk_adjustment.max_positions}</strong></span>
            {regime.risk_adjustment.stop_loss_tighter && <span className="text-warning">⚠ Stop loss más ajustado</span>}
          </div>
        )}

        {autoRegime && regime?.recommended_strategies && (
          <p className="mt-1.5 text-[9px] opacity-50">
            🤖 Auto-régimen activo — solo se ejecutarán: {regime.recommended_strategies.join(', ')}
          </p>
        )}
      </div>

      {/* Schedule list */}
      <div className="flex-1 panel overflow-auto">
        <div className="panel-header">
          <span>Programaciones ({schedules.length})</span>
        </div>
        {schedules.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-48 text-gray-500">
            <Calendar size={40} className="mb-3 text-gray-600" />
            <p className="text-sm">No hay escaneos programados</p>
            <p className="text-xs text-gray-600 mt-1">Pulsa "Nueva Programación" para añadir uno</p>
          </div>
        ) : (
          <div className="divide-y divide-border">
            {schedules.map((entry) => (
              <div
                key={entry.id}
                className={cn(
                  'p-4 flex items-center gap-4 transition-colors',
                  entry.enabled ? 'bg-transparent' : 'bg-white/[0.02] opacity-60'
                )}
              >
                {/* Toggle */}
                <button
                  onClick={() => toggleEntry(entry.id)}
                  className={cn(
                    'w-10 h-5 rounded-full transition-colors duration-200 relative shrink-0',
                    entry.enabled ? 'bg-accent' : 'bg-gray-600'
                  )}
                >
                  <div
                    className={cn(
                      'w-4 h-4 rounded-full bg-white absolute top-0.5 transition-transform duration-200',
                      entry.enabled ? 'translate-x-5' : 'translate-x-0.5'
                    )}
                  />
                </button>

                {/* Info */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-white truncate">{entry.label}</span>
                    <span className="badge-accent text-[10px]">{entry.strategy === 'all' ? 'TODOS' : entry.strategy.toUpperCase()}</span>
                  </div>
                  <div className="flex items-center gap-3 mt-1 text-xs text-gray-500">
                    <span className="flex items-center gap-1">
                      <Clock size={10} />
                      {entry.time}
                    </span>
                    <span>{entry.days.map((d) => DAY_NAMES[d]).join(', ')}</span>
                    {entry.lastRun && (
                      <span className="flex items-center gap-1 text-gray-600">
                        <CheckCircle size={10} className="text-bullish" />
                        Último: {new Date(entry.lastRun).toLocaleDateString()} — {entry.lastResult || ''}
                      </span>
                    )}
                  </div>
                </div>

                {/* Actions */}
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={() => runScheduledScan(entry)}
                    disabled={runningId === entry.id || !backendConnected}
                    className="btn-ghost p-1.5"
                    title="Ejecutar ahora"
                  >
                    {runningId === entry.id ? (
                      <RefreshCw size={14} className="animate-spin text-accent" />
                    ) : (
                      <Play size={14} />
                    )}
                  </button>
                  <button
                    onClick={() => removeEntry(entry.id)}
                    className="btn-ghost p-1.5 text-bearish/60 hover:text-bearish"
                    title="Eliminar"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Add dialog */}
      {showAdd && <AddScheduleDialog onAdd={addEntry} onClose={() => setShowAdd(false)} />}
    </div>
  )
}

function AddScheduleDialog({
  onAdd,
  onClose,
}: {
  onAdd: (entry: ScheduleEntry) => void
  onClose: () => void
}) {
  const [strategy, setStrategy] = useState('all')
  const [label, setLabel] = useState('')
  const [days, setDays] = useState<number[]>([1]) // Monday default
  const [time, setTime] = useState('09:30')

  const toggleDay = (d: number) => {
    setDays((prev) => (prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d]))
  }

  const handleAdd = () => {
    if (days.length === 0) {
      toast.error('Selecciona al menos un día')
      return
    }
    const strat = STRATEGIES.find((s) => s.key === strategy)
    onAdd({
      id: `sched-${Date.now()}`,
      strategy,
      label: label || strat?.label || strategy,
      enabled: true,
      days: days.sort(),
      time,
    })
    toast.success('Programación añadida')
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="panel w-[460px] shadow-2xl">
        <div className="panel-header">
          <span className="flex items-center gap-2">
            <Plus size={16} className="text-accent" />
            Nueva Programación
          </span>
          <button onClick={onClose} className="text-gray-500 hover:text-white">✕</button>
        </div>
        <div className="p-4 space-y-4">
          {/* Strategy */}
          <div>
            <label className="text-xs text-gray-400 mb-1.5 block">Estrategia</label>
            <select
              className="input w-full"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
            >
              {STRATEGIES.map((s) => (
                <option key={s.key} value={s.key}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>

          {/* Custom label */}
          <div>
            <label className="text-xs text-gray-400 mb-1.5 block">Nombre (opcional)</label>
            <input
              type="text"
              className="input w-full"
              placeholder={STRATEGIES.find((s) => s.key === strategy)?.label}
              value={label}
              onChange={(e) => setLabel(e.target.value)}
            />
          </div>

          {/* Days */}
          <div>
            <label className="text-xs text-gray-400 mb-1.5 block">Días de la semana</label>
            <div className="flex gap-1.5">
              {DAY_NAMES.map((name, i) => (
                <button
                  key={i}
                  onClick={() => toggleDay(i)}
                  className={cn(
                    'flex-1 py-2 rounded text-xs font-medium transition-colors',
                    days.includes(i) ? 'bg-accent text-white' : 'bg-surface-50 text-gray-500 hover:text-white'
                  )}
                >
                  {name}
                </button>
              ))}
            </div>
          </div>

          {/* Time */}
          <div>
            <label className="text-xs text-gray-400 mb-1.5 block">Hora (HH:MM)</label>
            <input
              type="time"
              className="input w-32"
              value={time}
              onChange={(e) => setTime(e.target.value)}
            />
          </div>

          {/* Actions */}
          <div className="flex gap-2 pt-2">
            <button onClick={onClose} className="flex-1 btn-ghost">
              Cancelar
            </button>
            <button onClick={handleAdd} className="flex-1 btn-primary">
              Añadir Programación
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
