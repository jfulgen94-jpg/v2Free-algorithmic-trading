import { Minus, Square, X } from 'lucide-react'
import { useBackendConnected } from '@/store'
import { cn } from '@/lib/utils'

export function TitleBar() {
  const backendConnected = useBackendConnected()

  return (
    <div className="h-9 bg-surface-200 flex items-center justify-between border-b border-border drag-region select-none shrink-0">
      {/* Left: App title */}
      <div className="flex items-center gap-2 px-4 no-drag">
        <div className="w-3 h-3 rounded-full bg-accent animate-pulse" />
        <span className="text-xs font-semibold text-gray-300 tracking-wider">
          v2Free 2.0
        </span>
        <span className="text-[10px] text-gray-600 font-mono">TRADING SCANNER</span>
      </div>

      {/* Center: Status */}
      <div className="flex items-center gap-2 text-xs">
        <div
          className={cn(
            'w-1.5 h-1.5 rounded-full',
            backendConnected ? 'bg-bullish' : 'bg-bearish animate-pulse'
          )}
        />
        <span className="text-gray-500">
          {backendConnected ? 'Real — Yahoo Finance' : 'Sin conexión al backend'}
        </span>
      </div>

      {/* Right: Window controls */}
      <div className="flex items-center no-drag">
        <button
          onClick={() => window.api?.minimizeWindow()}
          className="w-12 h-9 flex items-center justify-center hover:bg-white/5 transition-colors"
        >
          <Minus size={14} className="text-gray-400" />
        </button>
        <button
          onClick={() => window.api?.maximizeWindow()}
          className="w-12 h-9 flex items-center justify-center hover:bg-white/5 transition-colors"
        >
          <Square size={11} className="text-gray-400" />
        </button>
        <button
          onClick={() => window.api?.closeWindow()}
          className="w-12 h-9 flex items-center justify-center hover:bg-red-500/80 transition-colors group"
        >
          <X size={14} className="text-gray-400 group-hover:text-white" />
        </button>
      </div>
    </div>
  )
}
