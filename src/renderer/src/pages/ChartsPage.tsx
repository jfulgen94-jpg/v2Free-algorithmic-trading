import { useState, useEffect, useCallback } from 'react'
import { TradingChart } from '@/components/TradingChart'
import { useChartData } from '@/hooks/useChartData'
import { useSelectedTicker, useBackendConnected, useSetSelectedTicker } from '@/store'
import { cn } from '@/lib/utils'
import { Search } from 'lucide-react'

const PERIODS = [
  { label: '1M', value: '1mo' },
  { label: '3M', value: '3mo' },
  { label: '6M', value: '6mo' },
  { label: '1Y', value: '1y' },
  { label: '3Y', value: '3y' },
  { label: '5Y', value: '5y' },
  { label: '10Y', value: '10y' },
  { label: 'TODO', value: 'max' },
]

export function ChartsPage() {
  const selectedTicker = useSelectedTicker()
  const backendConnected = useBackendConnected()
  const setSelectedTicker = useSetSelectedTicker()

  const [ticker, setTicker] = useState(selectedTicker || '')
  const [searchInput, setSearchInput] = useState(selectedTicker || '')
  const [activePeriod, setActivePeriod] = useState('1y')
  const [quoteData, setQuoteData] = useState<any>(null)

  // M12: Shared chart data hook (replaces duplicated logic + fixes M6 dep issues)
  const { chartData, volumeData, loading } = useChartData(
    ticker || null, activePeriod, backendConnected
  )

  // Sync from global selectedTicker (e.g. clicked in another page)
  useEffect(() => {
    if (selectedTicker && selectedTicker !== ticker) {
      setTicker(selectedTicker)
      setSearchInput(selectedTicker)
    }
  }, [selectedTicker, ticker])

  // Load quote when ticker changes
  useEffect(() => {
    if (!ticker || !backendConnected) {
      setQuoteData(null)
      return
    }
    let cancelled = false
    window.api.getQuote(ticker).then((res: any) => {
      if (!cancelled && res && !res.error) setQuoteData(res)
    }).catch(() => {})
    return () => { cancelled = true }
  }, [ticker, backendConnected])

  const handleSearch = useCallback(() => {
    const t = searchInput.trim().toUpperCase()
    if (t) {
      setTicker(t)
      setSelectedTicker(t)
    }
  }, [searchInput, setSelectedTicker])

  return (
    <div className="h-full flex flex-col p-3 gap-3">
      {/* Top bar */}
      <div className="flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-bold text-white">Gráficos</h1>
          {/* Search */}
          <div className="flex items-center gap-1">
            <div className="relative">
              <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-500" />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value.toUpperCase())}
                onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
                placeholder="Buscar ticker..."
                className="input pl-8 w-40 text-xs py-1.5"
              />
            </div>
            <button onClick={handleSearch} className="btn-primary py-1.5 px-3 text-xs">
              Cargar
            </button>
          </div>
          {/* Quote info */}
          {quoteData && (
            <div className="flex items-center gap-3 text-xs">
              <span className="text-white font-bold">{quoteData.name}</span>
              <span className="font-mono text-white">${quoteData.price?.toFixed(2)}</span>
              <span className={cn('font-mono', (quoteData.changePct || 0) >= 0 ? 'text-bullish' : 'text-bearish')}>
                {(quoteData.changePct || 0) >= 0 ? '+' : ''}{quoteData.changePct?.toFixed(2)}%
              </span>
            </div>
          )}
        </div>
        <div className="flex items-center gap-1">
          {PERIODS.map((p) => (
            <button
              key={p.value}
              onClick={() => setActivePeriod(p.value)}
              className={cn(
                'px-2.5 py-1 rounded text-xs font-medium transition-colors',
                activePeriod === p.value
                  ? 'bg-accent/20 text-accent'
                  : 'text-gray-400 hover:text-white hover:bg-white/5'
              )}
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {/* Full-size chart */}
      <div className="flex-1 panel overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center h-full text-gray-500">
            Cargando datos de {ticker}...
          </div>
        ) : chartData ? (
          <TradingChart
            candlestickData={chartData}
            volumeData={volumeData || undefined}
            ticker={ticker}
            height={700}
          />
        ) : (
          <div className="flex items-center justify-center h-full text-gray-600">
            {backendConnected
              ? 'Escribe un ticker y pulsa Cargar para ver el gráfico'
              : 'Esperando conexión con el backend...'}
          </div>
        )}
      </div>
    </div>
  )
}
