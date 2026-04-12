import { useState } from 'react'
import { cn } from '@/lib/utils'
import { Loader2, Play, Zap, ChevronDown } from 'lucide-react'

// ── Catálogo de estrategias ───────────────────────────────────────────────────

interface StrategyDef {
  key: string
  label: string
  desc: string
  max: number
}

interface GroupDef {
  label: string
  colorClass: string   // text color class
  dotClass: string     // bg color for the vertical bar
  strategies: StrategyDef[]
}

const STRATEGY_GROUPS: GroupDef[] = [
  {
    label: 'Fuerza Relativa',
    colorClass: 'text-accent',
    dotClass: 'bg-accent',
    strategies: [
      {
        key: 'fr_pbs',
        label: 'Fuerza Relativa — PBS-BKS',
        desc: 'Top ETF por RS (19 ETFs) → universo de empresas → PBS-BKS → Top 3',
        max: 3,
      },
      {
        key: 'fr_momentum',
        label: 'Fuerza Relativa — Momentum',
        desc: 'Top ETF por RS (19 ETFs) → universo de empresas → Momentum → Top 3',
        max: 3,
      },
      {
        key: 'fr_asimetria',
        label: 'Fuerza Relativa — Asimetría',
        desc: 'Top ETF por RS (19 ETFs) → universo de empresas → Asimetría → Top 3',
        max: 3,
      },
    ],
  },
  {
    label: 'Análisis Macroeconómico',
    colorClass: 'text-bearish',
    dotClass: 'bg-bearish',
    strategies: [
      {
        key: 'macro_pbs',
        label: 'Macro — PBS-BKS',
        desc: 'Señales macro (TLT/TIP/HYG/VIX…) → Top 3 sectores GICS → PBS-BKS → 9 señales',
        max: 9,
      },
      {
        key: 'macro_momentum',
        label: 'Macro — Momentum',
        desc: 'Señales macro (TLT/TIP/HYG/VIX…) → Top 3 sectores GICS → Momentum → 9 señales',
        max: 9,
      },
      {
        key: 'macro_asimetria',
        label: 'Macro — Asimetría',
        desc: 'Señales macro (TLT/TIP/HYG/VIX…) → Top 3 sectores GICS → Asimetría → 9 señales',
        max: 9,
      },
    ],
  },
  {
    label: 'Estrategias Técnicas',
    colorClass: 'text-info',
    dotClass: 'bg-info',
    strategies: [
      { key: 'pbs',             label: 'PBS-BKS',          desc: 'Pullback Buy System — SP500 + NASDAQ',    max: 3 },
      { key: 'momentum',        label: 'Momentum SP500',   desc: 'ROC + RSI + ADX — S&P 500',              max: 3 },
      { key: 'momentum_nasdaq', label: 'Momentum NASDAQ',  desc: 'ROC + RSI + ADX — NASDAQ 100',           max: 3 },
      { key: 'momentum_euro',   label: 'Momentum EURO',    desc: 'ROC + RSI + ADX — EUROSTOXX 50',         max: 3 },
      { key: 'momentum_dax',    label: 'Momentum DAX',     desc: 'ROC + RSI + ADX — DAX 40',               max: 3 },
      { key: 'momentum_ftse',   label: 'Momentum FTSE',    desc: 'ROC + RSI + ADX — FTSE 100',             max: 3 },
      { key: 'momentum_ibex',   label: 'Momentum IBEX',    desc: 'ROC + RSI + ADX — IBEX 35',              max: 3 },
      { key: 'momentum_cac',    label: 'Momentum CAC40',   desc: 'ROC + RSI + ADX — CAC 40',               max: 3 },
      { key: 'volatility',      label: 'Volatilidad',      desc: 'Asimetría de retornos + Hot Stocks — NASDAQ', max: 1 },
      { key: 'pairs_sector',    label: 'Pairs Trading Sector', desc: 'Cointegración intrasector (SP500+NASDAQ): entrada ±2.0σ, salida ±0.5σ', max: 3 },
    ],
  },
]

function findStrategy(key: string): { group: GroupDef; def: StrategyDef } | null {
  for (const group of STRATEGY_GROUPS) {
    const def = group.strategies.find(s => s.key === key)
    if (def) return { group, def }
  }
  return null
}

// ── Componente ────────────────────────────────────────────────────────────────

interface ScanControlsProps {
  isScanning: boolean
  activeStrategy: string | null
  onScan: (strategy: string) => void
  onScanAll: () => void
}

export function ScanControls({ isScanning, activeStrategy, onScan, onScanAll }: ScanControlsProps) {
  const [selected, setSelected] = useState<string>('fr_pbs')

  const current    = findStrategy(selected)
  const activeInfo = activeStrategy ? findStrategy(activeStrategy) : null

  return (
    <div className="flex flex-col gap-2">
      {/* ── Fila principal: barra de color · selector · botones ── */}
      <div className="flex items-center gap-2">
        {/* Barra de color del grupo seleccionado */}
        <div className={cn('w-1.5 h-8 rounded-full shrink-0 transition-colors', current?.group.dotClass ?? 'bg-muted')} />

        {/* Menú desplegable */}
        <div className="relative flex-1">
          <select
            value={selected}
            onChange={e => setSelected(e.target.value)}
            disabled={isScanning}
            className={cn(
              'w-full bg-surface-100 border border-white/10 rounded-lg text-sm text-white',
              'pl-3 pr-8 py-2 appearance-none cursor-pointer',
              'focus:outline-none focus:border-accent/50',
              'disabled:opacity-50 disabled:cursor-not-allowed',
            )}
          >
            {STRATEGY_GROUPS.map(group => (
              <optgroup key={group.label} label={group.label}>
                {group.strategies.map(s => (
                  <option key={s.key} value={s.key} className="bg-surface-100 text-white">
                    {s.label}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
          <ChevronDown
            size={14}
            className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-500"
          />
        </div>

        {/* Botón Ejecutar */}
        <button
          onClick={() => onScan(selected)}
          disabled={isScanning}
          className={cn(
            'shrink-0 flex items-center gap-1.5 px-4 py-2 rounded-lg font-semibold text-sm',
            'bg-accent hover:bg-accent/80 text-white transition-colors',
            'disabled:opacity-50 disabled:cursor-not-allowed',
          )}
        >
          {isScanning && activeStrategy === selected ? (
            <Loader2 size={14} className="animate-spin" />
          ) : (
            <Play size={14} fill="currentColor" />
          )}
          Ejecutar
        </button>

        {/* Botón Todo (secundario) */}
        <button
          onClick={onScanAll}
          disabled={isScanning}
          className={cn(
            'shrink-0 flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs',
            'border border-white/10 hover:border-white/25 text-muted hover:text-white transition-colors',
            'disabled:opacity-50 disabled:cursor-not-allowed',
            activeStrategy === 'all' && 'border-accent/40 text-accent',
          )}
        >
          {isScanning && activeStrategy === 'all' ? (
            <Loader2 size={12} className="animate-spin text-accent" />
          ) : (
            <Zap size={12} />
          )}
          Todo
        </button>
      </div>

      {/* ── Descripción de la estrategia seleccionada ── */}
      {current && (
        <div className="flex items-center gap-2 pl-4 pr-1">
          <span className={cn('text-[10px] font-semibold tracking-wide shrink-0', current.group.colorClass)}>
            {current.group.label}
          </span>
          <span className="text-[10px] text-gray-600">·</span>
          <span className="text-[10px] text-gray-500 flex-1 truncate">{current.def.desc}</span>
          <span className="text-[10px] font-mono text-gray-600 shrink-0">max {current.def.max} señales</span>
        </div>
      )}

      {/* ── Banner de escaneo activo ── */}
      {isScanning && activeInfo && (
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-accent/10 border border-accent/20 animate-pulse">
          <Loader2 size={11} className="animate-spin text-accent shrink-0" />
          <span className="text-xs text-accent font-medium">
            {activeStrategy === 'all'
              ? 'Escaneando todas las estrategias...'
              : `Escaneando: ${activeInfo.def.label}`}
          </span>
        </div>
      )}
    </div>
  )
}
