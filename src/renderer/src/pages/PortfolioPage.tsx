import { useEffect, useMemo, useCallback, useState } from 'react'
import { toast } from 'sonner'
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  createColumnHelper,
} from '@tanstack/react-table'
import { usePositions, useSetPositions, useRemovePosition, useBackendConnected, PortfolioPosition } from '@/store'
import { formatCurrency, formatPercent, cn } from '@/lib/utils'
import { TrendingUp, TrendingDown, Wallet, RefreshCw, Trash2 } from 'lucide-react'

const columnHelper = createColumnHelper<PortfolioPosition>()

export function PortfolioPage() {
  const positions = usePositions()
  const setPositions = useSetPositions()
  const removePosition = useRemovePosition()
  const backendConnected = useBackendConnected()
  const [loading, setLoading] = useState(false)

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

  useEffect(() => {
    loadPortfolio()
  }, [loadPortfolio])

  const handleRemove = useCallback(async (pos: PortfolioPosition) => {
    try {
      const res = await window.api.removePosition(pos.id)
      if (res?.error) throw new Error(res.error)
      removePosition(pos.id)
      toast.success(`Posición ${pos.ticker} eliminada`)
    } catch (err: any) {
      toast.error(`Error: ${err.message}`)
    }
  }, [removePosition])

  const totals = useMemo(() => {
    const totalInvested = positions.reduce((sum, p) => sum + p.amount, 0)
    const totalValue = positions.reduce((sum, p) => sum + p.currentPrice * p.shares, 0)
    const totalPnl = positions.reduce((sum, p) => sum + p.pnl, 0)
    const totalPnlPct = totalInvested > 0 ? (totalPnl / totalInvested) * 100 : 0
    return { totalInvested, totalValue, totalPnl, totalPnlPct }
  }, [positions])

  const columns = useMemo(
    () => [
      columnHelper.accessor('ticker', {
        header: 'Ticker',
        cell: (info) => (
          <div>
            <span className="font-semibold text-white">{info.getValue()}</span>
            <span className="block text-[11px] text-gray-500">{info.row.original.company}</span>
          </div>
        ),
      }),
      columnHelper.accessor('strategy', {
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
      columnHelper.accessor('amount', {
        header: 'Invertido',
        cell: (info) => (
          <span className="font-mono text-accent">{formatCurrency(info.getValue())}</span>
        ),
      }),
      columnHelper.accessor('shares', {
        header: 'Acciones',
        cell: (info) => <span className="font-mono text-gray-300">{info.getValue().toFixed(2)}</span>,
      }),
      columnHelper.accessor('entryPrice', {
        header: 'Entrada',
        cell: (info) => <span className="font-mono text-gray-400">{formatCurrency(info.getValue())}</span>,
      }),
      columnHelper.accessor('currentPrice', {
        header: 'Actual',
        cell: (info) => <span className="font-mono text-white">{formatCurrency(info.getValue())}</span>,
      }),
      columnHelper.accessor('pnl', {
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
      columnHelper.accessor('pnlPct', {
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
      columnHelper.accessor('entryDate', {
        header: 'Fecha',
        cell: (info) => <span className="text-xs text-gray-500">{info.getValue()}</span>,
      }),
      columnHelper.display({
        id: 'actions',
        header: '',
        size: 40,
        cell: (info) => (
          <button
            onClick={(e) => { e.stopPropagation(); handleRemove(info.row.original) }}
            className="text-gray-600 hover:text-bearish transition-colors"
            title="Eliminar posición"
          >
            <Trash2 size={14} />
          </button>
        ),
      }),
    ],
    [handleRemove]
  )

  const table = useReactTable({
    data: positions,
    columns,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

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
        <button
          onClick={loadPortfolio}
          disabled={loading || !backendConnected}
          className="btn-ghost flex items-center gap-1.5"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Actualizar Precios
        </button>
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
          <span className="text-xs text-gray-500 uppercase tracking-wider">P&L Total</span>
          <div className={cn('text-xl font-bold font-mono mt-1', totals.totalPnl >= 0 ? 'text-bullish' : 'text-bearish')}>
            {totals.totalPnl >= 0 ? '+' : ''}{formatCurrency(totals.totalPnl)}
          </div>
        </div>
        <div className="panel p-4">
          <span className="text-xs text-gray-500 uppercase tracking-wider">Rentabilidad</span>
          <div className={cn('text-xl font-bold font-mono mt-1 flex items-center gap-1', totals.totalPnlPct >= 0 ? 'text-bullish' : 'text-bearish')}>
            {totals.totalPnlPct >= 0 ? <TrendingUp size={18} /> : <TrendingDown size={18} />}
            {formatPercent(totals.totalPnlPct)}
          </div>
        </div>
      </div>

      {/* Positions table */}
      <div className="flex-1 panel overflow-hidden flex flex-col">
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
                {table.getHeaderGroups().map((headerGroup) => (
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
                {table.getRowModel().rows.map((row) => (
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
      </div>
    </div>
  )
}
