import { useEffect, useRef } from 'react'
import { createChart, IChartApi, ISeriesApi, LineData } from 'lightweight-charts'

interface PairsSpreadChartProps {
  data?: LineData[]
  pairLabel?: string
  entryZ?: number
  exitZ?: number
  height?: number
}

export function PairsSpreadChart({ data, pairLabel, entryZ = 2.0, exitZ = 0.5, height = 170 }: PairsSpreadChartProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const seriesRef = useRef<ISeriesApi<'Line'> | null>(null)

  useEffect(() => {
    if (!containerRef.current) return

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height,
      layout: {
        background: { color: '#0f1419' },
        textColor: '#6b7280',
        fontSize: 10,
        fontFamily: 'JetBrains Mono, monospace',
      },
      grid: {
        vertLines: { color: 'rgba(255, 255, 255, 0.03)' },
        horzLines: { color: 'rgba(255, 255, 255, 0.05)' },
      },
      crosshair: {
        mode: 0,
      },
      rightPriceScale: {
        borderColor: 'rgba(255, 255, 255, 0.08)',
      },
      timeScale: {
        borderColor: 'rgba(255, 255, 255, 0.08)',
        timeVisible: true,
        secondsVisible: false,
      },
    })

    const series = chart.addLineSeries({
      color: '#22d3ee',
      lineWidth: 2,
      crosshairMarkerVisible: true,
      priceLineVisible: false,
      lastValueVisible: true,
    })

    series.createPriceLine({
      price: 0,
      color: 'rgba(156, 163, 175, 0.6)',
      lineWidth: 1,
      lineStyle: 2,
      axisLabelVisible: true,
      title: 'Z 0',
    })

    series.createPriceLine({
      price: entryZ,
      color: 'rgba(239, 68, 68, 0.8)',
      lineWidth: 1,
      lineStyle: 1,
      axisLabelVisible: true,
      title: `+${entryZ.toFixed(1)}`,
    })

    series.createPriceLine({
      price: -entryZ,
      color: 'rgba(34, 197, 94, 0.8)',
      lineWidth: 1,
      lineStyle: 1,
      axisLabelVisible: true,
      title: `-${entryZ.toFixed(1)}`,
    })

    series.createPriceLine({
      price: exitZ,
      color: 'rgba(250, 204, 21, 0.7)',
      lineWidth: 1,
      lineStyle: 3,
      axisLabelVisible: false,
      title: '',
    })

    series.createPriceLine({
      price: -exitZ,
      color: 'rgba(250, 204, 21, 0.7)',
      lineWidth: 1,
      lineStyle: 3,
      axisLabelVisible: false,
      title: '',
    })

    chartRef.current = chart
    seriesRef.current = series

    const resizeObserver = new ResizeObserver((entries) => {
      const { width } = entries[0].contentRect
      chart.applyOptions({ width })
    })
    resizeObserver.observe(containerRef.current)

    return () => {
      resizeObserver.disconnect()
      chart.remove()
    }
  }, [height, entryZ, exitZ])

  useEffect(() => {
    if (data && seriesRef.current) {
      seriesRef.current.setData(data)
      chartRef.current?.timeScale().fitContent()
    }
  }, [data])

  return (
    <div className="relative w-full">
      <div className="absolute top-2 left-3 z-10 flex items-center gap-2">
        <span className="text-[11px] font-semibold text-cyan-300">Spread Z-Score</span>
        {pairLabel && <span className="text-[10px] text-gray-500">{pairLabel}</span>}
      </div>
      <div ref={containerRef} className="w-full" />
    </div>
  )
}
