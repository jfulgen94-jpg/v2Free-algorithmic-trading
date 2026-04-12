import { TrendingUp, TrendingDown, Minus, BarChart2, Clock, Database } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ScanMeta } from '@/store'

// ── Macro signal labels & icons ────────────────────────────────────────────────

const MACRO_SIGNAL_META: Record<
  string,
  { label: string; icon: 'up' | 'down' | 'neutral'; color: string; proxy: string }
> = {
  rates_falling:     { label: 'Tipos bajando',       icon: 'down',    color: 'text-bullish',  proxy: 'TLT↑' },
  rates_rising:      { label: 'Tipos subiendo',      icon: 'up',      color: 'text-bearish',  proxy: 'TLT↓' },
  inflation_high:    { label: 'Inflación alta',       icon: 'up',      color: 'text-warning',  proxy: 'TIP↑' },
  inflation_low:     { label: 'Inflación moderada',   icon: 'down',    color: 'text-bullish',  proxy: 'TIP↓' },
  liquidity_risk_off:{ label: 'Riesgo OFF',           icon: 'down',    color: 'text-bearish',  proxy: 'HYG↓' },
  liquidity_risk_on: { label: 'Riesgo ON',            icon: 'up',      color: 'text-bullish',  proxy: 'HYG↑' },
  dollar_strong:     { label: 'Dólar fuerte',         icon: 'up',      color: 'text-warning',  proxy: 'UUP↑' },
  dollar_weak:       { label: 'Dólar débil',          icon: 'down',    color: 'text-bullish',  proxy: 'UUP↓' },
  energy_rising:     { label: 'Energía alcista',      icon: 'up',      color: 'text-bullish',  proxy: 'XLE↑' },
  energy_falling:    { label: 'Energía bajista',      icon: 'down',    color: 'text-bearish',  proxy: 'XLE↓' },
  vix_extreme:       { label: 'VIX extremo',          icon: 'up',      color: 'text-bearish',  proxy: 'VIX>30' },
  vix_high:          { label: 'VIX elevado',          icon: 'up',      color: 'text-warning',  proxy: 'VIX>20' },
  vix_normal:        { label: 'VIX normal',           icon: 'neutral', color: 'text-bullish',  proxy: 'VIX<20' },
  gold_rising:       { label: 'Oro alcista',          icon: 'up',      color: 'text-warning',  proxy: 'GLD↑' },
  gold_neutral:      { label: 'Oro lateral',          icon: 'neutral', color: 'text-muted',    proxy: 'GLD→' },
}

function SignalIcon({ icon, color }: { icon: 'up' | 'down' | 'neutral'; color: string }) {
  if (icon === 'up')      return <TrendingUp  size={11} className={color} />
  if (icon === 'down')    return <TrendingDown size={11} className={color} />
  return                         <Minus        size={11} className={color} />
}

// ── Sector score bar ───────────────────────────────────────────────────────────

function SectorBar({ sector, score, reasons, rank }: {
  sector: string
  score: number
  reasons: string[]
  rank: number
}) {
  const maxScore = 8  // approximate max possible score
  const pct = Math.min(100, Math.round((score / maxScore) * 100))
  const color = rank === 0 ? 'bg-bullish' : rank === 1 ? 'bg-accent' : 'bg-info'
  const textColor = rank === 0 ? 'text-bullish' : rank === 1 ? 'text-accent' : 'text-info'

  return (
    <div className="space-y-0.5">
      <div className="flex items-center justify-between">
        <span className={cn('text-[11px] font-semibold', textColor)}>
          #{rank + 1} {sector}
        </span>
        <span className="text-[11px] font-mono text-white">+{score} pts</span>
      </div>
      <div className="h-1.5 bg-surface-50 rounded-full overflow-hidden">
        <div
          className={cn('h-full rounded-full transition-all duration-700', color)}
          style={{ width: `${pct}%` }}
        />
      </div>
      {reasons.length > 0 && (
        <div className="text-[9px] text-gray-500 truncate">
          {reasons.slice(0, 2).join(' · ')}
        </div>
      )}
    </div>
  )
}

// ── Props ──────────────────────────────────────────────────────────────────────

interface ScanMetaPanelProps {
  strategy: string
  meta: ScanMeta
}

// ── Component ──────────────────────────────────────────────────────────────────

export function ScanMetaPanel({ strategy, meta }: ScanMetaPanelProps) {
  const isMacro = strategy.startsWith('macro_')
  const isFR    = strategy.startsWith('fr_')
  const isPairs = strategy === 'pairs_sector' || strategy === 'Pairs Trading Sector'

  return (
    <div className="panel shrink-0">
      {/* ── Header stats row ── */}
      <div className="flex items-center gap-4 px-3 py-1.5 border-b border-border text-[10px] text-gray-500">
        {meta.universe_size !== undefined && (
          <span className="flex items-center gap-1">
            <Database size={10} />
            {meta.universe_size} candidatos escaneados
          </span>
        )}
        {meta.filtered_count !== undefined && (
          <span className="flex items-center gap-1">
            <BarChart2 size={10} />
            {meta.filtered_count} señales seleccionadas
          </span>
        )}
        {meta.duration !== undefined && (
          <span className="flex items-center gap-1 ml-auto">
            <Clock size={10} />
            {meta.duration}s
          </span>
        )}
      </div>

      {/* ── Macro context ── */}
      {isMacro && meta.macro_signals && (
        <div className="p-3 space-y-3">
          {/* Market signals pills */}
          <div>
            <div className="text-[10px] text-gray-500 mb-1.5 uppercase tracking-wide font-semibold">
              Señales de Mercado
            </div>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(meta.macro_signals).map(([key, val]) => {
                const m = MACRO_SIGNAL_META[val]
                if (!m) return null
                return (
                  <div
                    key={key}
                    className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-surface-100 border border-white/5"
                  >
                    <SignalIcon icon={m.icon} color={m.color} />
                    <span className={cn('text-[10px]', m.color)}>{m.label}</span>
                    <span className="text-[9px] text-gray-600 ml-0.5">{m.proxy}</span>
                  </div>
                )
              })}
            </div>
          </div>

          {/* Sector rankings */}
          {meta.top_sectors && meta.top_sectors.length > 0 && (
            <div>
              <div className="text-[10px] text-gray-500 mb-1.5 uppercase tracking-wide font-semibold">
                Ranking Sectorial GICS
              </div>
              <div className="space-y-2">
                {meta.top_sectors.slice(0, 3).map((ts, i) => (
                  <SectorBar
                    key={ts.sector}
                    sector={ts.sector}
                    score={ts.score}
                    reasons={ts.reasons}
                    rank={i}
                  />
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── FR context ── */}
      {isFR && (meta.fr_etf || meta.fr_sector) && (
        <div className="p-3">
          <div className="text-[10px] text-gray-500 mb-1.5 uppercase tracking-wide font-semibold">
            ETF Líder por Fuerza Relativa
          </div>
          <div className="flex items-center gap-3">
            {meta.fr_etf && (
              <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-accent/10 border border-accent/20">
                <TrendingUp size={13} className="text-accent shrink-0" />
                <div>
                  <div className="text-[11px] font-bold text-accent">{meta.fr_etf}</div>
                  {meta.fr_sector && (
                    <div className="text-[9px] text-gray-500">{meta.fr_sector}</div>
                  )}
                </div>
              </div>
            )}
            <div className="text-[10px] text-gray-500">
              Señales generadas desde el universo de empresas del ETF con mayor RS
            </div>
          </div>
        </div>
      )}

      {/* ── Pairs context ── */}
      {isPairs && (
        <div className="p-3 space-y-3">
          <div>
            <div className="text-[10px] text-gray-500 mb-1.5 uppercase tracking-wide font-semibold">
              Cointegración Intrasector
            </div>
            <div className="flex flex-wrap gap-1.5">
              <div className="px-2 py-1 rounded-lg bg-cyan-500/10 border border-cyan-500/20">
                <div className="text-[9px] text-gray-500">Entrada / salida</div>
                <div className="text-[11px] font-semibold text-cyan-300">
                  ±{meta.pairs_entry_z?.toFixed(1) ?? '2.0'}σ / ±{meta.pairs_exit_z?.toFixed(1) ?? '0.5'}σ
                </div>
              </div>
              <div className="px-2 py-1 rounded-lg bg-surface-100 border border-white/5">
                <div className="text-[9px] text-gray-500">Pares evaluados</div>
                <div className="text-[11px] font-semibold text-white">{meta.pairs_tested ?? 0}</div>
              </div>
              <div className="px-2 py-1 rounded-lg bg-surface-100 border border-white/5">
                <div className="text-[9px] text-gray-500">Candidatos</div>
                <div className="text-[11px] font-semibold text-white">{meta.pairs_candidates ?? 0}</div>
              </div>
              <div className="px-2 py-1 rounded-lg bg-surface-100 border border-white/5">
                <div className="text-[9px] text-gray-500">Statsmodels</div>
                <div className={cn('text-[11px] font-semibold', meta.pairs_statsmodels_enabled ? 'text-bullish' : 'text-warning')}>
                  {meta.pairs_statsmodels_enabled ? 'activo' : 'degradado'}
                </div>
              </div>
            </div>
          </div>

          {(meta.pairs_best_pair || (meta.pairs_top_sectors && meta.pairs_top_sectors.length > 0)) && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="rounded-lg border border-cyan-500/20 bg-cyan-500/5 px-3 py-2">
                <div className="text-[10px] text-gray-500 uppercase tracking-wide font-semibold">Par más extremo</div>
                <div className="mt-1 text-[12px] font-semibold text-cyan-300">{meta.pairs_best_pair ?? '—'}</div>
                <div className="text-[10px] text-gray-500 mt-0.5">
                  |z| máximo {meta.pairs_best_zscore != null ? meta.pairs_best_zscore.toFixed(2) : '—'}
                </div>
              </div>
              <div className="rounded-lg border border-white/5 bg-surface-100 px-3 py-2">
                <div className="text-[10px] text-gray-500 uppercase tracking-wide font-semibold">Sectores con señal</div>
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {(meta.pairs_top_sectors ?? []).slice(0, 3).map((item) => (
                    <span key={item.sector} className="text-[10px] px-2 py-0.5 rounded-full bg-surface-50 text-gray-300 border border-white/5">
                      {item.sector} · {item.count}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Technical: just stats (already shown in header) ── */}
      {!isMacro && !isFR && !isPairs && (
        <div className="px-3 py-2 text-[10px] text-gray-500">
          Escaneo técnico completado — universo amplio filtrado por score cuantitativo
        </div>
      )}
    </div>
  )
}
