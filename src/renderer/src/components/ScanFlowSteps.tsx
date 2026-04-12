import { useEffect, useState } from 'react'
import { Check, Loader2, Circle } from 'lucide-react'
import { cn } from '@/lib/utils'

// ── Step definitions per strategy group ────────────────────────────────────────

interface Step {
  label: string
  detail: string
}

function getSteps(strategy: string): Step[] {
  if (strategy === 'all') {
    return [
      { label: 'Carga de índices',      detail: 'SP500 · NASDAQ · Europa' },
      { label: 'Descarga de precios',   detail: 'Yahoo Finance — datos reales' },
      { label: 'Análisis técnico',      detail: 'PBS · Momentum · Asimetría' },
      { label: 'Consolidación',         detail: 'Ranking cruzado de todas las estrategias' },
    ]
  }
  if (strategy.startsWith('fr_')) {
    return [
      { label: 'Universo ETF',          detail: '19 ETFs sector + país' },
      { label: 'RS Scoring',            detail: '0.4×ROC252 + 0.3×ROC126 + 0.2×ROC63 + 0.1×ROC21' },
      { label: 'Top ETF → Empresas',    detail: 'Universo del ETF líder seleccionado' },
      { label: 'Señales',               detail: 'PBS-BKS · Momentum · Asimetría aplicados' },
    ]
  }
  if (strategy.startsWith('macro_')) {
    return [
      { label: 'Datos macro',           detail: 'TLT · TIP · HYG · VIX · UUP · XLE · GLD' },
      { label: 'Ranking sectorial',     detail: '11 sectores GICS · 13 reglas de scoring' },
      { label: 'Universo sectorial',    detail: 'SP500 + NASDAQ100 filtrados por GICS' },
      { label: 'Señales',               detail: 'Top 3 sectores × 3 señales cada uno' },
    ]
  }
  if (strategy === 'pairs_sector' || strategy === 'Pairs Trading Sector') {
    return [
      { label: 'Universo sectorial',    detail: 'SP500 + NASDAQ100 agrupados por sector' },
      { label: 'Descarga de precios',   detail: 'Histórico 2y para pares intrasector' },
      { label: 'Spread y cointegración', detail: 'Beta hedge · spread log · z-score · ADF/coint' },
      { label: 'Selección final',       detail: 'Entrada ±2.0σ · salida ±0.5σ · top 3 pares' },
    ]
  }
  return [
    { label: 'Índice',                  detail: 'SP500 · NASDAQ · DAX · FTSE · CAC · IBEX' },
    { label: 'Descarga de precios',     detail: 'Yahoo Finance — histórico real' },
    { label: 'Análisis técnico',        detail: 'RSI · ADX · ROC · Bandas Pullback' },
    { label: 'Señales',                 detail: 'Top señales filtradas por score' },
  ]
}

// ── How long (ms) to wait before advancing each step ───────────────────────────
// Steps advance faster at start (data download takes longest at step 2-3)
const STEP_DELAYS = [0, 4_000, 18_000, 55_000]

// ── Component ──────────────────────────────────────────────────────────────────

interface ScanFlowStepsProps {
  strategy: string
  isScanning: boolean
}

type StepState = 'pending' | 'active' | 'done'

export function ScanFlowSteps({ strategy, isScanning }: ScanFlowStepsProps) {
  const steps = getSteps(strategy)
  const [stepStates, setStepStates] = useState<StepState[]>(() =>
    steps.map((_, i) => (i === 0 ? 'active' : 'pending'))
  )

  // Re-initialise when strategy changes or scan starts
  useEffect(() => {
    if (!isScanning) {
      // Mark all done when scan finishes
      setStepStates(steps.map(() => 'done'))
      return
    }
    // Reset
    setStepStates(steps.map((_, i) => (i === 0 ? 'active' : 'pending')))

    // Schedule step advances
    const timers: ReturnType<typeof setTimeout>[] = []
    steps.forEach((_, i) => {
      if (i === 0) return
      timers.push(
        setTimeout(() => {
          setStepStates((prev) => {
            const next = [...prev]
            next[i - 1] = 'done'
            next[i] = 'active'
            return next
          })
        }, STEP_DELAYS[i])
      )
    })

    return () => timers.forEach(clearTimeout)
  }, [isScanning, strategy]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!isScanning && stepStates.every((s) => s !== 'done')) return null

  // Determine color scheme by strategy group
  const colorClass = strategy.startsWith('fr_')
    ? 'text-accent'
    : strategy.startsWith('macro_')
    ? 'text-bearish'
    : strategy === 'pairs_sector' || strategy === 'Pairs Trading Sector'
    ? 'text-cyan-300'
    : 'text-info'

  const activeBarClass = strategy.startsWith('fr_')
    ? 'bg-accent'
    : strategy.startsWith('macro_')
    ? 'bg-bearish'
    : strategy === 'pairs_sector' || strategy === 'Pairs Trading Sector'
    ? 'bg-cyan-400'
    : 'bg-info'

  return (
    <div className="flex items-start gap-0 px-1 py-2 overflow-hidden">
      {steps.map((step, i) => {
        const state = stepStates[i]
        const isLast = i === steps.length - 1

        return (
          <div key={i} className="flex items-center flex-1 min-w-0">
            {/* Step node */}
            <div className="flex flex-col items-center shrink-0">
              {/* Icon */}
              <div
                className={cn(
                  'w-6 h-6 rounded-full flex items-center justify-center transition-all',
                  state === 'done'
                    ? cn(activeBarClass, 'text-white')
                    : state === 'active'
                    ? 'border-2 border-current animate-pulse bg-transparent'
                    : 'border border-white/10 bg-transparent text-gray-600',
                  state !== 'done' && colorClass
                )}
              >
                {state === 'done' ? (
                  <Check size={12} strokeWidth={3} />
                ) : state === 'active' ? (
                  <Loader2 size={11} className="animate-spin" />
                ) : (
                  <Circle size={8} fill="currentColor" stroke="none" />
                )}
              </div>

              {/* Label + detail */}
              <div className="mt-1 text-center max-w-[90px]">
                <div
                  className={cn(
                    'text-[10px] font-semibold leading-tight',
                    state === 'done'
                      ? colorClass
                      : state === 'active'
                      ? 'text-white'
                      : 'text-gray-600'
                  )}
                >
                  {step.label}
                </div>
                {state === 'active' && (
                  <div className="text-[9px] text-gray-500 leading-tight mt-0.5 line-clamp-2">
                    {step.detail}
                  </div>
                )}
              </div>
            </div>

            {/* Connector line */}
            {!isLast && (
              <div
                className={cn(
                  'flex-1 h-px mx-1 mt-[-10px] transition-all duration-700',
                  stepStates[i] === 'done' ? activeBarClass : 'bg-white/10'
                )}
              />
            )}
          </div>
        )
      })}
    </div>
  )
}
