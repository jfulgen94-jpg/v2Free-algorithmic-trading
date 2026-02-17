import {
  ScanLine,
  BarChart3,
  CandlestickChart,
  LayoutDashboard,
  Clock,
  Settings,
  Zap,
  MessageSquare,
  BookOpen,
} from 'lucide-react'
import { useCurrentPage, useSetCurrentPage, useIsScanning, PageId } from '@/store'
import { cn } from '@/lib/utils'

interface NavItem {
  id: PageId
  icon: React.ComponentType<{ size?: number; className?: string }>
  label: string
}

const NAV_ITEMS: NavItem[] = [
  { id: 'scanner', icon: ScanLine, label: 'Scanner' },
  { id: 'dashboard', icon: LayoutDashboard, label: 'Dashboard' },
  { id: 'charts', icon: CandlestickChart, label: 'Charts' },
  { id: 'portfolio', icon: BarChart3, label: 'Portfolio' },
  { id: 'scheduler', icon: Clock, label: 'Scheduler' },
  { id: 'community', icon: MessageSquare, label: 'Comunidad' },
  { id: 'formacion', icon: BookOpen, label: 'Formación' },
  { id: 'settings', icon: Settings, label: 'Settings' },
]

export function Sidebar() {
  const currentPage = useCurrentPage()
  const setCurrentPage = useSetCurrentPage()
  const isScanning = useIsScanning()

  return (
    <aside className="w-16 bg-surface-200 border-r border-border flex flex-col items-center py-3 gap-1 shrink-0">
      {/* Nav items */}
      <nav className="flex flex-col items-center gap-1 flex-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon
          const isActive = currentPage === item.id
          return (
            <button
              key={item.id}
              onClick={() => setCurrentPage(item.id)}
              title={item.label}
              className={cn(
                'w-11 h-11 rounded-lg flex items-center justify-center transition-all duration-150 relative group',
                isActive
                  ? 'bg-accent/15 text-accent'
                  : 'text-gray-500 hover:text-gray-300 hover:bg-white/5'
              )}
            >
              {isActive && (
                <div className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-5 bg-accent rounded-r" />
              )}
              <Icon size={20} />
              {/* Scanning indicator */}
              {item.id === 'scanner' && isScanning && (
                <div className="absolute top-1 right-1 w-2 h-2 rounded-full bg-bullish animate-pulse" />
              )}
              {/* Tooltip */}
              <div className="absolute left-full ml-2 px-2 py-1 bg-surface-50 text-white text-xs rounded shadow-lg opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none whitespace-nowrap z-50">
                {item.label}
              </div>
            </button>
          )
        })}
      </nav>

      {/* Bottom: Version */}
      <div className="flex flex-col items-center gap-2 pt-2 border-t border-border">
        <div className="w-8 h-8 rounded-lg bg-accent/10 flex items-center justify-center">
          <Zap size={16} className="text-accent" />
        </div>
        <span className="text-[9px] text-gray-600 font-mono">v2.0</span>
      </div>
    </aside>
  )
}
