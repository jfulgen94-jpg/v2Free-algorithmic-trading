import { useMemo, useState } from 'react'
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  getFilteredRowModel,
  flexRender,
  createColumnHelper,
  SortingState,
} from '@tanstack/react-table'
import { ArrowUpDown, ArrowUp, ArrowDown, TrendingUp, TrendingDown, ScanLine } from 'lucide-react'
import { Signal } from '@/store'
import { formatNumber, formatPercent, cn } from '@/lib/utils'

const columnHelper = createColumnHelper<Signal & { _rank?: number }>()

interface SignalTableProps {
  signals: Signal[]
  onSelectTicker?: (ticker: string) => void
  selectedTicker?: string | null
  /** When set, extra columns relevant to the strategy group are shown */
  activeStrategy?: string | null
  /** Strategy keys recommended by current market regime. null = regime unknown (no tag shown) */
  recommendedStrategyKeys?: Set<string> | null
}

export function SignalTable({ signals, onSelectTicker, selectedTicker, activeStrategy, recommendedStrategyKeys }: SignalTableProps) {
  const [sorting, setSorting] = useState<SortingState>([{ id: 'confidence', desc: true }])
  const [globalFilter, setGlobalFilter] = useState('')
  const isPairsStrategy = activeStrategy === 'pairs_sector' || activeStrategy === 'Pairs Trading Sector'

  // Pre-rank signals by confidence (sorted desc) so rank is stable regardless of user re-sort
  const rankedSignals = useMemo(() => {
    const sorted = [...signals].sort((a, b) => b.confidence - a.confidence)
    const rankMap = new Map(sorted.map((s, i) => [s.ticker, i + 1]))
    return signals.map((s) => ({ ...s, _rank: rankMap.get(s.ticker) ?? 0 }))
  }, [signals])

  const columns = useMemo(
    () => [
      // ── Rank ────────────────────────────────────────────────────────
      columnHelper.display({
        id: 'rank',
        header: '#',
        size: 40,
        cell: ({ row }) => {
          const rank = (row.original as Signal & { _rank?: number })._rank ?? 0
          const stratKey = row.original.strategy
          const isRecommended = recommendedStrategyKeys != null ? recommendedStrategyKeys.has(stratKey) : null
          const dot = isRecommended === true
            ? <span className="w-1.5 h-1.5 rounded-full bg-bullish shrink-0 ml-0.5" title="Estrategia recomendada para el régimen actual" />
            : isRecommended === false
              ? <span className="w-1.5 h-1.5 rounded-full bg-gray-600 shrink-0 ml-0.5" title="Estrategia no prioritaria en el régimen actual" />
              : null
          const medal =
            rank === 1 ? <span className="text-base leading-none" title="Nº 1 por score">🥇</span> :
            rank === 2 ? <span className="text-base leading-none" title="Nº 2 por score">🥈</span> :
            rank === 3 ? <span className="text-base leading-none" title="Nº 3 por score">🥉</span> :
            <span className="font-bold text-xs tabular-nums text-gray-500">{rank}</span>
          return <div className="flex flex-col items-center gap-0.5">{medal}{dot}</div>
        },
      }),
      columnHelper.accessor('action', {
        header: '',
        size: 36,
        cell: (info) => {
          const action = info.getValue()
          return (
            <div className="flex items-center justify-center">
              {action === 'BUY' ? (
                <TrendingUp size={14} className="text-bullish" />
              ) : action === 'SELL' ? (
                <TrendingDown size={14} className="text-bearish" />
              ) : (
                <div className="w-2 h-2 rounded-full bg-gray-500" />
              )}
            </div>
          )
        },
      }),
      columnHelper.accessor('ticker', {
        header: 'Ticker',
        size: 80,
        cell: (info) => (
          <span className="font-semibold text-white">{info.getValue()}</span>
        ),
      }),
      columnHelper.accessor('company', {
        header: 'Empresa / Fundamentales',
        size: 220,
        cell: (info) => {
          const row = info.row.original
          const rg = row.revenue_growth
          const gm = row.gross_margins
          const fpe = row.forward_pe
          const score = row.confidence
          const strategy = row.strategy
          const pairTicker = row.pair_ticker
          const z = row.zscore
          const isRecommended = recommendedStrategyKeys != null ? recommendedStrategyKeys.has(strategy) : null
          const chips: Array<{ label: string; title: string; color: string }> = []
          if (rg != null) chips.push({
            label: `Ing. ${rg >= 0 ? '+' : ''}${rg.toFixed(0)}%`,
            title: `Crecimiento de ingresos: ${rg.toFixed(1)}%`,
            color: rg >= 10 ? 'text-bullish' : rg >= 0 ? 'text-gray-400' : 'text-bearish',
          })
          if (gm != null) chips.push({
            label: `Margen ${gm.toFixed(0)}%`,
            title: `Margen bruto: ${gm.toFixed(1)}%  (≥50% excelente, ≥25% aceptable)`,
            color: gm >= 50 ? 'text-bullish' : gm >= 25 ? 'text-gray-400' : 'text-bearish',
          })
          if (fpe != null && fpe > 0) chips.push({
            label: `PER ${fpe.toFixed(0)}x`,
            title: `PER (Price/Earnings forward): ${fpe.toFixed(1)}x  (menor = más barato)`,
            color: fpe < 15 ? 'text-bullish' : fpe < 35 ? 'text-gray-400' : 'text-bearish',
          })
          return (
            <div className="flex flex-col gap-1 py-0.5">
              {/* Fila 1: nombre + badge de estrategia + régimen */}
              <div className="flex items-center gap-1.5 min-w-0">
                <span className="text-gray-300 truncate text-xs font-medium" title={String(info.getValue())}>{info.getValue()}</span>
                {strategy && (
                  <span className="shrink-0 badge text-[8px] px-1 py-0 leading-tight" title={`Estrategia: ${strategy}`}>{strategy}</span>
                )}
                {isRecommended === true && (
                  <span
                    className="shrink-0 text-[8px] px-1 py-0 leading-tight rounded font-semibold bg-green-900/40 text-green-400 border border-green-700/30"
                    title="Estrategia recomendada para el régimen de mercado actual"
                  >
                    ✓ régimen
                  </span>
                )}
                {isRecommended === false && (
                  <span
                    className="shrink-0 text-[8px] px-1 py-0 leading-tight rounded font-semibold bg-gray-800/60 text-gray-500 border border-gray-700/30"
                    title="Estrategia no prioritaria en el régimen actual — señal válida pero fuera del contexto recomendado"
                  >
                    fuera
                  </span>
                )}
              </div>
              {/* Fila 2: barra de score */}
              <div className="flex items-center gap-1.5" title={`Score combinado (técnico + fundamental): ${score}/100`}>
                <div className="w-16 h-1.5 bg-surface-50 rounded-full overflow-hidden">
                  <div
                    className={cn('h-full rounded-full transition-all', score >= 80 ? 'bg-bullish' : score >= 60 ? 'bg-warning' : 'bg-bearish')}
                    style={{ width: `${score}%` }}
                  />
                </div>
                <span className="text-[9px] font-mono font-semibold text-gray-400">Score {score}</span>
              </div>
              {/* Fila 3: chips de fundamentales con etiquetas completas */}
              {(chips.length > 0 || pairTicker) && (
                <div className="flex gap-2 flex-wrap">
                  {pairTicker && (
                    <span
                      className="text-[9px] font-mono font-semibold text-cyan-300 cursor-help"
                      title={`Par cointegrado ${pairTicker}${typeof z === 'number' ? ` · Z-score ${z.toFixed(2)}` : ''}`}
                    >
                      {typeof z === 'number' ? `Pairs z=${z.toFixed(2)}` : 'Pairs'}
                    </span>
                  )}
                  {chips.map((c) => (
                    <span key={c.label} className={cn('text-[9px] font-mono font-semibold cursor-help', c.color)} title={c.title}>{c.label}</span>
                  ))}
                </div>
              )}
            </div>
          )
        },
      }),

      columnHelper.accessor('price', {
        header: 'Price',
        size: 90,
        cell: (info) => (
          <span className="font-mono text-white">${formatNumber(info.getValue())}</span>
        ),
      }),
      ...(isPairsStrategy ? [
        columnHelper.accessor('pair_ticker', {
          id: 'pair_ticker',
          header: 'Par',
          size: 96,
          cell: (info) => info.getValue()
            ? <span className="font-mono text-cyan-300 text-xs">{info.getValue()}</span>
            : <span className="text-gray-600 text-xs">—</span>,
        }),
        columnHelper.accessor('zscore', {
          id: 'zscore',
          header: 'Z-Score',
          size: 76,
          cell: (info) => {
            const value = info.getValue()
            if (typeof value !== 'number') return <span className="text-gray-600 text-xs">—</span>
            return (
              <span className={cn('font-mono text-xs font-semibold', value >= 0 ? 'text-bearish' : 'text-bullish')}>
                {value >= 0 ? '+' : ''}{value.toFixed(2)}
              </span>
            )
          },
        }),
        columnHelper.accessor('spread', {
          id: 'spread',
          header: 'Spread',
          size: 76,
          cell: (info) => {
            const value = info.getValue()
            return typeof value === 'number'
              ? <span className="font-mono text-xs text-gray-300">{value.toFixed(3)}</span>
              : <span className="text-gray-600 text-xs">—</span>
          },
        }),
        columnHelper.accessor('hedge_ratio', {
          id: 'hedge_ratio',
          header: 'Beta',
          size: 68,
          cell: (info) => {
            const value = info.getValue()
            return typeof value === 'number'
              ? <span className="font-mono text-xs text-gray-300">{value.toFixed(2)}</span>
              : <span className="text-gray-600 text-xs">—</span>
          },
        }),
      ] : []),
      columnHelper.accessor('change', {
        header: 'Change',
        size: 80,
        cell: (info) => {
          const v = info.getValue()
          return (
            <span className={cn('font-mono', v >= 0 ? 'text-bullish' : 'text-bearish')}>
              {formatPercent(v)}
            </span>
          )
        },
      }),
      columnHelper.accessor('target', {
        header: 'Target',
        size: 90,
        cell: (info) => (
          <span className="font-mono text-bullish/80">${formatNumber(info.getValue())}</span>
        ),
      }),
      columnHelper.accessor('stopLoss', {
        header: 'Stop Loss',
        size: 90,
        cell: (info) => (
          <span className="font-mono text-bearish/80">${formatNumber(info.getValue())}</span>
        ),
      }),
      columnHelper.display({
        id: 'rr',
        header: 'R/R',
        size: 60,
        cell: ({ row }) => {
          const s = row.original
          const rr = s.ratio_rr
          if (rr && rr !== '' && rr !== 0) {
            const rrNum = typeof rr === 'string' ? parseFloat(rr) : rr
            const good = !isNaN(rrNum) && rrNum >= 2
            return (
              <span className={cn('font-mono text-xs', good ? 'text-bullish' : 'text-gray-400')}>
                {typeof rrNum === 'number' && !isNaN(rrNum) ? `${rrNum.toFixed(1)}x` : String(rr)}
              </span>
            )
          }
          const price = s.price
          const target = s.target
          const stop = s.stopLoss
          if (price && target && stop && price !== stop) {
            const r = (target - price) / (price - stop)
            const good = r >= 2
            return (
              <span className={cn('font-mono text-xs', good ? 'text-bullish' : 'text-gray-400')}>
                {r.toFixed(1)}x
              </span>
            )
          }
          return <span className="text-gray-600">—</span>
        },
      }),
      // ── YTD % ────────────────────────────────────────────────────────
      columnHelper.display({
        id: 'ytd',
        header: 'YTD%',
        size: 72,
        cell: ({ row }) => {
          const ytd = row.original.ytd_pct
          if (ytd == null) return <span className="text-gray-600 text-xs">—</span>
          const good = ytd >= 0
          return (
            <span className={cn('font-mono text-xs font-semibold', good ? 'text-bullish' : 'text-bearish')}>
              {good ? '+' : ''}{ytd.toFixed(1)}%
            </span>
          )
        },
      }),
      columnHelper.accessor('confidence', {
        header: 'Score V2',
        size: 100,
        cell: (info) => {
          const v = info.getValue()
          const row = info.row.original
          const tech = row.tech_confidence ?? null
          const fund = row.fundamental_score ?? null
          const scoreColor = v >= 75 ? 'text-bullish' : v >= 55 ? 'text-warning' : 'text-bearish'
          return (
            <div className="flex flex-col gap-1 py-0.5">
              {/* Score total */}
              <div className="flex items-center gap-1.5" title={`Score V2Free (60% técnico + 40% fundamental): ${v}/100`}>
                <div className="w-14 h-2 bg-surface-50 rounded-full overflow-hidden">
                  <div
                    className={cn('h-full rounded-full transition-all', v >= 75 ? 'bg-bullish' : v >= 55 ? 'bg-warning' : 'bg-bearish')}
                    style={{ width: `${v}%` }}
                  />
                </div>
                <span className={cn('font-mono text-xs font-bold', scoreColor)}>{v}</span>
              </div>
              {/* Desglose técnico */}
              {tech != null && (
                <div className="flex items-center gap-1" title={`Técnico (tendencia + momentum + volumen + R/R): ${tech}/100`}>
                  <span className="text-[8px] text-gray-600 w-5">Téc</span>
                  <div className="w-10 h-1 bg-surface-50 rounded-full overflow-hidden">
                    <div className="h-full rounded-full bg-accent/70" style={{ width: `${tech}%` }} />
                  </div>
                  <span className="text-[9px] font-mono text-gray-500">{tech}</span>
                </div>
              )}
              {/* Desglose fundamental */}
              {fund != null && (
                <div className="flex items-center gap-1" title={`Fundamental (ingresos + márgenes + beneficios): ${fund}/100`}>
                  <span className="text-[8px] text-gray-600 w-5">Fun</span>
                  <div className="w-10 h-1 bg-surface-50 rounded-full overflow-hidden">
                    <div className={cn('h-full rounded-full', fund >= 70 ? 'bg-accent' : fund >= 50 ? 'bg-gray-500' : 'bg-bearish/50')} style={{ width: `${fund}%` }} />
                  </div>
                  <span className="text-[9px] font-mono text-gray-500">{fund}</span>
                </div>
              )}
            </div>
          )
        },
      }),
      columnHelper.accessor('rsi', {
        header: 'RSI',
        size: 60,
        cell: (info) => {
          const v = info.getValue()
          return (
            <span
              className={cn(
                'font-mono',
                v < 30 ? 'text-bearish' : v > 70 ? 'text-bullish' : 'text-gray-300'
              )}
            >
              {v.toFixed(1)}
            </span>
          )
        },
      }),
      columnHelper.accessor('volume', {
        header: 'Volume',
        size: 80,
        cell: (info) => (
          <span className="font-mono text-gray-400">{info.getValue()}</span>
        ),
      }),
      columnHelper.accessor('sector', {
        header: 'Sector',
        size: 130,
        cell: (info) => {
          const row = info.row.original
          const sector = info.getValue()
          const macroSector = row.macro_sector
          return (
            <div className="flex flex-col gap-0.5">
              <span className="text-gray-500 text-xs truncate">{sector}</span>
              {macroSector && macroSector !== sector && (
                <span className="text-[9px] text-bearish/70 truncate">{macroSector}</span>
              )}
            </div>
          )
        },
      }),
    ],
    [activeStrategy, isPairsStrategy]
  )

  const table = useReactTable({
    data: rankedSignals,
    columns,
    state: { sorting, globalFilter },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  })

  return (
    <div className="flex flex-col h-full">
      {/* Filter bar */}
      <div className="px-4 py-2 border-b border-border flex items-center gap-3">
        <input
          type="text"
          placeholder="Search ticker, company, sector..."
          value={globalFilter}
          onChange={(e) => setGlobalFilter(e.target.value)}
          className="input max-w-xs text-xs"
        />
        <span className="text-xs text-gray-500 ml-auto">
          {table.getFilteredRowModel().rows.length} signals
        </span>
      </div>

      {/* Table */}
      <div className="flex-1 overflow-auto">
        <table className="w-full">
          <thead className="sticky top-0 bg-surface-100 z-10">
            {table.getHeaderGroups().map((headerGroup) => (
              <tr key={headerGroup.id}>
                {headerGroup.headers.map((header) => (
                  <th
                    key={header.id}
                    className="table-header text-left cursor-pointer select-none"
                    onClick={header.column.getToggleSortingHandler()}
                    style={{ width: header.getSize() }}
                  >
                    <div className="flex items-center gap-1">
                      {flexRender(header.column.columnDef.header, header.getContext())}
                      {header.column.getIsSorted() === 'asc' ? (
                        <ArrowUp size={12} className="text-accent" />
                      ) : header.column.getIsSorted() === 'desc' ? (
                        <ArrowDown size={12} className="text-accent" />
                      ) : (
                        <ArrowUpDown size={12} className="text-gray-600" />
                      )}
                    </div>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((row) => (
              <tr
                key={row.id}
                className={cn(
                  'table-row cursor-pointer',
                  selectedTicker === row.original.ticker && 'bg-accent/10'
                )}
                onClick={() => onSelectTicker?.(row.original.ticker)}
              >
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="table-cell">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>

        {signals.length === 0 && (
          <div className="flex flex-col items-center justify-center py-20 text-gray-500">
            <ScanLine size={40} className="mb-3 text-gray-600" />
            <p className="text-sm">No signals yet</p>
            <p className="text-xs text-gray-600 mt-1">Run a scan to discover opportunities</p>
          </div>
        )}
      </div>
    </div>
  )
}
