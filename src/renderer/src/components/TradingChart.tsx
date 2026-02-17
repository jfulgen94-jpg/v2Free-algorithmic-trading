import { useEffect, useRef } from 'react'
import { createChart, IChartApi, ISeriesApi, CandlestickData, HistogramData } from 'lightweight-charts'

interface TradingChartProps {
  candlestickData?: CandlestickData[]
  volumeData?: HistogramData[]
  ticker?: string
  height?: number
}

export function TradingChart({ candlestickData, volumeData, ticker, height = 400 }: TradingChartProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const candlestickSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null)
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null)

  useEffect(() => {
    if (!containerRef.current) return

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height,
      layout: {
        background: { color: '#0f1419' },
        textColor: '#6b7280',
        fontSize: 11,
        fontFamily: 'JetBrains Mono, monospace',
      },
      grid: {
        vertLines: { color: 'rgba(255, 255, 255, 0.04)' },
        horzLines: { color: 'rgba(255, 255, 255, 0.04)' },
      },
      crosshair: {
        mode: 0,
        vertLine: {
          color: 'rgba(99, 102, 241, 0.4)',
          width: 1,
          style: 2,
          labelBackgroundColor: '#6366f1',
        },
        horzLine: {
          color: 'rgba(99, 102, 241, 0.4)',
          width: 1,
          style: 2,
          labelBackgroundColor: '#6366f1',
        },
      },
      rightPriceScale: {
        borderColor: 'rgba(255, 255, 255, 0.08)',
        scaleMargins: { top: 0.1, bottom: 0.25 },
      },
      timeScale: {
        borderColor: 'rgba(255, 255, 255, 0.08)',
        timeVisible: true,
        secondsVisible: false,
      },
    })

    const candlestickSeries = chart.addCandlestickSeries({
      upColor: '#00ff41',
      downColor: '#ff3b30',
      borderDownColor: '#ff3b30',
      borderUpColor: '#00ff41',
      wickDownColor: '#ff3b30',
      wickUpColor: '#00ff41',
    })

    const volumeSeries = chart.addHistogramSeries({
      priceFormat: { type: 'volume' },
      priceScaleId: 'volume',
    })

    chart.priceScale('volume').applyOptions({
      scaleMargins: { top: 0.8, bottom: 0 },
    })

    chartRef.current = chart
    candlestickSeriesRef.current = candlestickSeries
    volumeSeriesRef.current = volumeSeries

    // Resize observer
    const resizeObserver = new ResizeObserver((entries) => {
      const { width } = entries[0].contentRect
      chart.applyOptions({ width })
    })
    resizeObserver.observe(containerRef.current)

    return () => {
      resizeObserver.disconnect()
      chart.remove()
    }
  }, [height, ticker])

  // Update data
  useEffect(() => {
    if (candlestickData && candlestickSeriesRef.current) {
      candlestickSeriesRef.current.setData(candlestickData as any)
      chartRef.current?.timeScale().fitContent()
    }
  }, [candlestickData])

  useEffect(() => {
    if (volumeData && volumeSeriesRef.current) {
      volumeSeriesRef.current.setData(volumeData as any)
    }
  }, [volumeData])

  return (
    <div className="relative w-full">
      {ticker && (
        <div className="absolute top-3 left-4 z-10 flex items-center gap-2">
          <span className="text-lg font-bold text-white">{ticker}</span>
          <span className="text-xs text-gray-500">1D</span>
        </div>
      )}
      <div ref={containerRef} className="w-full" />
    </div>
  )
}
