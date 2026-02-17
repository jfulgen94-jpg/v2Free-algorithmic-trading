/**
 * M12: Shared hook for chart data loading.
 * Deduplicates the identical chart-fetch logic that was
 * copy-pasted in ScannerPage, DashboardPage and ChartsPage.
 */
import { useState, useEffect } from 'react'

export interface ChartCandle {
  time: number
  open: number
  high: number
  low: number
  close: number
}

export interface ChartVolume {
  time: number
  value: number
  color: string
}

export function useChartData(
  ticker: string | null | undefined,
  period: string,
  enabled: boolean
) {
  const [chartData, setChartData] = useState<ChartCandle[] | null>(null)
  const [volumeData, setVolumeData] = useState<ChartVolume[] | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!ticker || !enabled) {
      setChartData(null)
      setVolumeData(null)
      return
    }

    let cancelled = false
    setLoading(true)

    window.api
      .getHistory(ticker, period)
      .then((res: any) => {
        if (cancelled) return
        if (res?.candles) {
          setChartData(
            res.candles.map((c: any) => ({
              time: c.time,
              open: c.open,
              high: c.high,
              low: c.low,
              close: c.close,
            }))
          )
          setVolumeData(
            res.candles.map((c: any) => ({
              time: c.time,
              value: c.volume,
              color:
                c.close >= c.open
                  ? 'rgba(0, 255, 65, 0.3)'
                  : 'rgba(255, 59, 48, 0.3)',
            }))
          )
        }
      })
      .catch(() => {
        /* silent */
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [ticker, period, enabled])

  return { chartData, volumeData, loading }
}
