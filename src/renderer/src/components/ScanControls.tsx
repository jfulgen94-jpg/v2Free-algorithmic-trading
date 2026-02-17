import { cn } from '@/lib/utils'
import { Loader2 } from 'lucide-react'

interface ScanButtonProps {
  strategy: string
  label: string
  description: string
  maxSignals: number
  isScanning: boolean
  activeStrategy: string | null
  onScan: (strategy: string) => void
  color: 'blue' | 'green' | 'orange' | 'purple'
}

const colorMap = {
  blue: { bg: 'bg-info/10 hover:bg-info/20', text: 'text-info', border: 'border-info/20' },
  green: { bg: 'bg-bullish/10 hover:bg-bullish/20', text: 'text-bullish', border: 'border-bullish/20' },
  orange: { bg: 'bg-warning/10 hover:bg-warning/20', text: 'text-warning', border: 'border-warning/20' },
  purple: { bg: 'bg-accent/10 hover:bg-accent/20', text: 'text-accent', border: 'border-accent/20' },
}

function ScanButton({ strategy, label, description, maxSignals, isScanning, activeStrategy, onScan, color }: ScanButtonProps) {
  const c = colorMap[color]
  const isActive = activeStrategy === strategy

  return (
    <button
      onClick={() => onScan(strategy)}
      disabled={isScanning}
      className={cn(
        'flex flex-col items-start px-3 py-2.5 rounded-lg border transition-all duration-150',
        'disabled:opacity-50 disabled:cursor-not-allowed',
        isActive && 'ring-1 ring-current',
        c.bg, c.border
      )}
    >
      <div className="flex items-center gap-2 w-full">
        <span className={cn('font-semibold text-xs', c.text)}>{label}</span>
        <span className="text-[10px] text-gray-600 font-mono ml-auto">max {maxSignals}</span>
        {isActive && (
          <Loader2 size={12} className={cn('animate-spin', c.text)} />
        )}
      </div>
      <span className="text-[10px] text-gray-500 mt-0.5">{description}</span>
    </button>
  )
}

interface ScanControlsProps {
  isScanning: boolean
  activeStrategy: string | null
  onScan: (strategy: string) => void
  onScanAll: () => void
}

export function ScanControls({ isScanning, activeStrategy, onScan, onScanAll }: ScanControlsProps) {
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-3 gap-2">
        {/* PBS-BKS: 3 señales max */}
        <ScanButton
          strategy="pbs"
          label="PBS-BKS"
          description="Pullback Buy System — SP500 + NASDAQ"
          maxSignals={3}
          isScanning={isScanning}
          activeStrategy={activeStrategy}
          onScan={onScan}
          color="blue"
        />
        {/* Momentum SP500: 3 señales */}
        <ScanButton
          strategy="momentum"
          label="Momentum SP500"
          description="ROC + RSI + ADX — S&P 500"
          maxSignals={3}
          isScanning={isScanning}
          activeStrategy={activeStrategy}
          onScan={onScan}
          color="green"
        />
        {/* Momentum NASDAQ: 3 señales */}
        <ScanButton
          strategy="momentum_nasdaq"
          label="Momentum NASDAQ"
          description="ROC + RSI + ADX — NASDAQ 100"
          maxSignals={3}
          isScanning={isScanning}
          activeStrategy={activeStrategy}
          onScan={onScan}
          color="green"
        />
        {/* Momentum EUROSTOXX: 3 señales */}
        <ScanButton
          strategy="momentum_euro"
          label="Momentum EURO"
          description="ROC + RSI + ADX — EUROSTOXX 50"
          maxSignals={3}
          isScanning={isScanning}
          activeStrategy={activeStrategy}
          onScan={onScan}
          color="green"
        />
        {/* Volatilidad: 1 señal */}
        <ScanButton
          strategy="volatility"
          label="Volatilidad"
          description="Asimetría + Hot Stocks — NASDAQ"
          maxSignals={1}
          isScanning={isScanning}
          activeStrategy={activeStrategy}
          onScan={onScan}
          color="orange"
        />
        {/* Run All */}
        <button
          onClick={onScanAll}
          disabled={isScanning}
          className={cn(
            'flex flex-col items-start px-3 py-2.5 rounded-lg border transition-all duration-150',
            'bg-accent/10 hover:bg-accent/20 border-accent/20',
            'disabled:opacity-50 disabled:cursor-not-allowed',
            activeStrategy === 'all' && 'ring-1 ring-accent'
          )}
        >
          <div className="flex items-center gap-2 w-full">
            <span className="font-semibold text-xs text-accent">Escanear Todo</span>
            <span className="text-[10px] text-gray-600 font-mono ml-auto">max 7</span>
            {activeStrategy === 'all' && (
              <Loader2 size={12} className="animate-spin text-accent" />
            )}
          </div>
          <span className="text-[10px] text-gray-500 mt-0.5">PBS + 3×Momentum + Volatilidad</span>
        </button>
      </div>
    </div>
  )
}
