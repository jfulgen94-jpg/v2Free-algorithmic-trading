import { create } from 'zustand'

// ======================== TYPES ========================

export interface Signal {
  ticker: string
  company: string
  strategy: string
  action: 'BUY' | 'SELL' | 'HOLD'
  price: number
  target: number
  stopLoss: number
  confidence: number
  sector: string
  rsi: number
  volume: string
  change: number
  timestamp: string
  // Datos extra reales del scanner
  patterns?: string
  pullback_actual?: number
  sma50?: number
  sma200?: number
  adx?: number
  roc_252?: number
  roc_126?: number
  asimetria?: number
  asymmetry?: number
  up_freq?: number
  confianza?: string
  tipo?: string
  trailing_stop_pct?: number
  ratio_rr?: string | number
  // Fuerza Relativa
  fr_strategy?: string
  fr_indices?: string
  // Macro
  macro_sector?: string
  macro_score?: number
  // Pairs Trading
  pair_ticker?: string
  pair_leg2?: string
  zscore?: number | null
  spread?: number | null
  hedge_ratio?: number | null
  coint_pvalue?: number | null
  adf_pvalue?: number | null
  // YTD
  ytd_pct?: number | null
  // Fundamentales (Yahoo Finance)
  tech_confidence?: number
  fundamental_score?: number | null
  revenue_growth?: number | null      // % p.ej. 22.5
  earnings_growth?: number | null     // %
  gross_margins?: number | null       // %
  operating_margins?: number | null   // %
  return_on_equity?: number | null    // %
  forward_pe?: number | null
}

export interface PortfolioPosition {
  id: string
  ticker: string
  company: string
  entryPrice: number
  currentPrice: number
  amount: number       // Dinero invertido en USD
  shares: number
  pnl: number
  pnlPct: number
  strategy: string
  target: number
  stopLoss: number
  confidence: number
  entryDate: string
}

export interface ScanMeta {
  universe_size?: number
  filtered_count?: number
  duration?: number
  // Macro context
  macro_signals?: Record<string, string>
  top_sectors?: Array<{ sector: string; score: number; reasons: string[] }>
  // FR context
  fr_etf?: string
  fr_sector?: string
  // Pairs context
  pairs_entry_z?: number
  pairs_exit_z?: number
  pairs_statsmodels_enabled?: boolean
  pairs_sectors?: number
  pairs_universe_tickers?: number
  pairs_tested?: number
  pairs_candidates?: number
  pairs_selected?: number
  pairs_best_pair?: string | null
  pairs_best_zscore?: number | null
  pairs_top_sectors?: Array<{ sector: string; count: number }>
}

export interface ScanResult {
  strategy: string
  signals: Signal[]
  timestamp: string
  duration: number
  meta?: ScanMeta
}

export type PageId = 'scanner' | 'portfolio' | 'charts' | 'dashboard' | 'scheduler' | 'settings' | 'community' | 'formacion'

// Trade history record (closed positions with P&L)
export interface TradeRecord {
  id: string
  ticker: string
  company: string
  strategy: string
  entryPrice: number
  exitPrice: number
  amount: number
  shares: number
  profit: number
  profitPct: number
  entryDate: string
  exitDate: string
  holdDays: number
  result: 'WIN' | 'LOSS' | 'EVEN'
}

export interface TradeStats {
  totalTrades: number
  wins: number
  losses: number
  winRate: number
  totalProfit: number
  profitFactor: number
  avgWin: number
  avgLoss: number
  avgHoldDays: number
  bestTrade: number
  worstTrade: number
}

export interface EquityCurvePoint {
  date: string
  equity: number
  trade: string
}

// L4: Forum post types (persisted in store to survive navigation)
export interface ForumReply {
  id: string
  author: string
  content: string
  likes: number
  timestamp: string
}

export type ForumCategory = 'general' | 'mejoras' | 'capital'

export interface ForumPost {
  id: string
  author: string
  avatar?: string
  title: string
  content: string
  category: ForumCategory
  replies: ForumReply[]
  likes: number
  pinned: boolean
  timestamp: string
}

// ======================== STORE ========================

interface AppState {
  // Navigation
  currentPage: PageId
  setCurrentPage: (page: PageId) => void

  // Scanner
  signals: Signal[]
  scanResults: ScanResult[]
  isScanning: boolean
  scanProgress: string
  selectedTicker: string | null
  selectedSignal: Signal | null

  setSignals: (signals: Signal[]) => void
  addScanResult: (result: ScanResult) => void
  clearSignals: () => void
  setIsScanning: (scanning: boolean) => void
  setScanProgress: (progress: string) => void
  setSelectedTicker: (ticker: string | null) => void
  setSelectedSignal: (signal: Signal | null) => void

  // Portfolio
  positions: PortfolioPosition[]
  setPositions: (positions: PortfolioPosition[]) => void
  addPosition: (position: PortfolioPosition) => void
  removePosition: (id: string) => void

  // Python backend status
  backendConnected: boolean
  setBackendConnected: (connected: boolean) => void

  // L4: Community posts (persisted across navigation)
  communityPosts: ForumPost[]
  setCommunityPosts: (posts: ForumPost[]) => void
  addCommunityPost: (post: ForumPost) => void
  updateCommunityPost: (post: ForumPost) => void

  // Trade history (closed positions)
  tradeHistory: TradeRecord[]
  tradeStats: TradeStats | null
  equityCurve: EquityCurvePoint[]
  setTradeHistory: (trades: TradeRecord[]) => void
  setTradeStats: (stats: TradeStats) => void
  setEquityCurve: (curve: EquityCurvePoint[]) => void
  addTradeRecord: (trade: TradeRecord) => void
}

export const useAppStore = create<AppState>((set) => ({
  // Navigation
  currentPage: 'scanner',
  setCurrentPage: (page) => set({ currentPage: page }),

  // Scanner
  signals: [],
  scanResults: [],
  isScanning: false,
  scanProgress: '',
  selectedTicker: null,
  selectedSignal: null,

  setSignals: (signals) => set({ signals }),
  addScanResult: (result) =>
    set((state) => {
      const otherSignals = state.signals.filter(
        (s) => s.strategy !== result.strategy
      )
      return {
        scanResults: [result, ...state.scanResults].slice(0, 50),
        signals: [...result.signals, ...otherSignals],
      }
    }),
  clearSignals: () => set({ signals: [], scanResults: [] }),
  setIsScanning: (isScanning) => set({ isScanning }),
  setScanProgress: (scanProgress) => set({ scanProgress }),
  setSelectedTicker: (selectedTicker) => set({ selectedTicker }),
  setSelectedSignal: (selectedSignal) => set({ selectedSignal }),

  // Portfolio
  positions: [],
  setPositions: (positions) => set({ positions }),
  addPosition: (position) =>
    set((state) => ({ positions: [...state.positions, position] })),
  removePosition: (id) =>
    set((state) => ({ positions: state.positions.filter((p) => p.id !== id) })),

  // Backend
  backendConnected: false,
  setBackendConnected: (backendConnected) => set({ backendConnected }),

  // L4: Community
  communityPosts: [],
  setCommunityPosts: (communityPosts) => set({ communityPosts }),
  addCommunityPost: (post) =>
    set((state) => ({ communityPosts: [post, ...state.communityPosts] })),
  updateCommunityPost: (post) =>
    set((state) => ({
      communityPosts: state.communityPosts.map((p) => (p.id === post.id ? post : p)),
    })),

  // Trade history
  tradeHistory: [],
  tradeStats: null,
  equityCurve: [],
  setTradeHistory: (tradeHistory) => set({ tradeHistory }),
  setTradeStats: (tradeStats) => set({ tradeStats }),
  setEquityCurve: (equityCurve) => set({ equityCurve }),
  addTradeRecord: (trade) =>
    set((state) => ({ tradeHistory: [trade, ...state.tradeHistory] })),
}))

// ─── L10: Memoized selectors ─────────────────────────────────
// Pre-built selectors to avoid inline arrow functions causing unnecessary re-renders
export const useSignals = () => useAppStore((s) => s.signals)
export const useScanResults = () => useAppStore((s) => s.scanResults)
export const useIsScanning = () => useAppStore((s) => s.isScanning)
export const useScanProgress = () => useAppStore((s) => s.scanProgress)
export const useSelectedTicker = () => useAppStore((s) => s.selectedTicker)
export const useSelectedSignal = () => useAppStore((s) => s.selectedSignal)
export const usePositions = () => useAppStore((s) => s.positions)
export const useBackendConnected = () => useAppStore((s) => s.backendConnected)
export const useCurrentPage = () => useAppStore((s) => s.currentPage)
export const useCommunityPosts = () => useAppStore((s) => s.communityPosts)

// Action selectors (stable references — Zustand guarantees these don't change)
export const useSetCurrentPage = () => useAppStore((s) => s.setCurrentPage)
export const useSetSelectedTicker = () => useAppStore((s) => s.setSelectedTicker)
export const useSetSelectedSignal = () => useAppStore((s) => s.setSelectedSignal)
export const useSetBackendConnected = () => useAppStore((s) => s.setBackendConnected)
export const useSetIsScanning = () => useAppStore((s) => s.setIsScanning)
export const useSetScanProgress = () => useAppStore((s) => s.setScanProgress)
export const useAddScanResult = () => useAppStore((s) => s.addScanResult)
export const useClearSignals = () => useAppStore((s) => s.clearSignals)
export const useSetPositions = () => useAppStore((s) => s.setPositions)
export const useAddPosition = () => useAppStore((s) => s.addPosition)
export const useRemovePosition = () => useAppStore((s) => s.removePosition)
export const useAddCommunityPost = () => useAppStore((s) => s.addCommunityPost)
export const useUpdateCommunityPost = () => useAppStore((s) => s.updateCommunityPost)
export const useTradeHistory = () => useAppStore((s) => s.tradeHistory)
export const useTradeStats = () => useAppStore((s) => s.tradeStats)
export const useEquityCurve = () => useAppStore((s) => s.equityCurve)
export const useSetTradeHistory = () => useAppStore((s) => s.setTradeHistory)
export const useSetTradeStats = () => useAppStore((s) => s.setTradeStats)
export const useSetEquityCurve = () => useAppStore((s) => s.setEquityCurve)
export const useAddTradeRecord = () => useAppStore((s) => s.addTradeRecord)
