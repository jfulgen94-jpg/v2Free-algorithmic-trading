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
  confianza?: string
  tipo?: string
  trailing_stop_pct?: number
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

export interface ScanResult {
  strategy: string
  signals: Signal[]
  timestamp: string
  duration: number
}

export type PageId = 'scanner' | 'portfolio' | 'charts' | 'dashboard' | 'scheduler' | 'settings' | 'community' | 'formacion'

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
