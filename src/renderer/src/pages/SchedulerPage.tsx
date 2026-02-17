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

const STRATEGIES = [
  { key: 'pbs', label: 'PBS-BKS Normal' },
  { key: 'momentum', label: 'Momentum SP500' },
  { key: 'momentum_nasdaq', label: 'Momentum NASDAQ' },
  { key: 'momentum_euro', label: 'Momentum EUROSTOXX' },
  { key: 'volatility', label: 'Volatilidad NASDAQ' },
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

  // Load schedules from settings on mount
  useEffect(() => {
    window.api.loadSettings().then((settings: Record<string, any>) => {
      if (settings?.schedules && Array.isArray(settings.schedules)) {
        setSchedules(settings.schedules)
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

  // Check scheduled scans every 30 seconds
  useEffect(() => {
    if (!loaded || !backendConnected) return

    const checkSchedule = () => {
      const now = new Date()
      const currentDay = now.getDay()
      const currentTime = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`

      for (const entry of schedules) {
        if (!entry.enabled) continue
        if (!entry.days.includes(currentDay)) continue
        if (entry.time !== currentTime) continue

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
  }, [loaded, backendConnected, schedules])

  const runScheduledScan = async (entry: ScheduleEntry) => {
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

      {/* Info banner */}
      <div className="shrink-0 p-3 rounded-lg bg-accent/5 border border-accent/20 text-xs text-gray-400">
        <p>
          <span className="text-accent font-medium">Escaneos programados:</span> Se ejecutan automáticamente
          mientras la app esté abierta. Configura día y hora para cada estrategia.
        </p>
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
