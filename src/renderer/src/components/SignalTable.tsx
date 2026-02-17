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

const columnHelper = createColumnHelper<Signal>()

interface SignalTableProps {
  signals: Signal[]
  onSelectTicker?: (ticker: string) => void
  selectedTicker?: string | null
}

export function SignalTable({ signals, onSelectTicker, selectedTicker }: SignalTableProps) {
  const [sorting, setSorting] = useState<SortingState>([{ id: 'confidence', desc: true }])
  const [globalFilter, setGlobalFilter] = useState('')

  const columns = useMemo(
    () => [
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
        header: 'Company',
        size: 160,
        cell: (info) => (
          <span className="text-gray-400 truncate block max-w-[160px]">{info.getValue()}</span>
        ),
      }),
      columnHelper.accessor('strategy', {
        header: 'Strategy',
        size: 100,
        cell: (info) => {
          const v = info.getValue()
          const colors: Record<string, string> = {
            'PBS-BKS': 'badge-info',
            'Momentum': 'badge-bullish',
            'Volatility': 'badge-warning',
          }
          return <span className={colors[v] || 'badge'}>{v}</span>
        },
      }),
      columnHelper.accessor('price', {
        header: 'Price',
        size: 90,
        cell: (info) => (
          <span className="font-mono text-white">${formatNumber(info.getValue())}</span>
        ),
      }),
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
      columnHelper.accessor('confidence', {
        header: 'Score',
        size: 70,
        cell: (info) => {
          const v = info.getValue()
          return (
            <div className="flex items-center gap-1.5">
              <div className="w-10 h-1.5 bg-surface-50 rounded-full overflow-hidden">
                <div
                  className={cn(
                    'h-full rounded-full transition-all',
                    v >= 80 ? 'bg-bullish' : v >= 60 ? 'bg-warning' : 'bg-bearish'
                  )}
                  style={{ width: `${v}%` }}
                />
              </div>
              <span className="font-mono text-xs text-gray-300">{v}</span>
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
        size: 120,
        cell: (info) => (
          <span className="text-gray-500 text-xs">{info.getValue()}</span>
        ),
      }),
    ],
    []
  )

  const table = useReactTable({
    data: signals,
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
