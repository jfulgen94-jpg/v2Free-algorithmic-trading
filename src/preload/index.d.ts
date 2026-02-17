import { ElectronAPI } from '@electron-toolkit/preload'

// ─── L1: Typed API response interfaces ─────────────────────

export interface ScanSignal {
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

export interface ScanResponse {
  strategy: string
  signals: ScanSignal[]
  timestamp: string
  duration: number
  count?: number
  error?: string
}

export interface ScanAllResponse {
  results?: ScanResponse[]
  signals?: ScanSignal[]
  count?: number
  duration?: number
  from_weekly_cache?: boolean
  error?: string
}

export interface QuoteResponse {
  ticker: string
  price: number
  change: number
  changePct: number
  high: number
  low: number
  open: number
  volume: number
  marketCap?: number
  pe?: number
  sector?: string
  name?: string
  timestamp: string
  error?: string
}

export interface CandleData {
  time: number
  open: number
  high: number
  low: number
  close: number
  volume: number
}

export interface HistoryResponse {
  ticker: string
  period: string
  candles: CandleData[]
  error?: string
}

export interface PortfolioPositionData {
  id: string
  ticker: string
  company: string
  entryPrice: number
  currentPrice: number
  amount: number
  shares: number
  pnl: number
  pnlPct: number
  strategy: string
  target: number
  stopLoss: number
  confidence: number
  entryDate: string
}

export interface PortfolioResponse {
  positions: PortfolioPositionData[]
  error?: string
}

export interface AddPositionInput {
  ticker: string
  company: string
  entryPrice: number
  amount: number
  strategy: string
  target: number
  stopLoss: number
  confidence: number
}

export interface MutationResponse {
  id?: string
  error?: string
  [key: string]: unknown
}

// ─── V2Free API interface ───────────────────────────────────

interface V2FreeAPI {
  // Scanner
  runScan: (strategy: string) => Promise<ScanResponse>
  runAllScans: () => Promise<ScanAllResponse>
  getScannerStatus: () => Promise<{ running: boolean }>

  // Market data
  getQuote: (ticker: string) => Promise<QuoteResponse>
  getHistory: (ticker: string, period?: string) => Promise<HistoryResponse>

  // Portfolio
  getPortfolio: () => Promise<PortfolioResponse>
  addPosition: (position: AddPositionInput) => Promise<PortfolioPositionData & MutationResponse>
  removePosition: (positionId: string) => Promise<MutationResponse>

  // Settings (H1: local file persistence)
  loadSettings: () => Promise<Record<string, unknown>>
  saveSettings: (data: Record<string, unknown>) => Promise<{ ok: boolean }>

  // Telegram
  telegramStatus: () => Promise<{
    available: boolean
    telegram_enabled: boolean
    telegram_chat_id: string
    telegram_phone: string
    linked: boolean
    status: 'linked' | 'pending' | 'not_configured'
    error?: string
  }>
  telegramSaveConfig: (config: {
    telegram_enabled: boolean
    telegram_chat_id: string
    telegram_phone: string
  }) => Promise<{ ok: boolean; linked: boolean; status: string; error?: string }>
  telegramTest: () => Promise<{ ok: boolean; error?: string }>
  telegramLookupChatId: () => Promise<{
    ok: boolean
    chat_id?: string
    first_name?: string
    username?: string
    error?: string
  }>

  // App
  getVersion: () => Promise<string>

  // Window controls
  minimizeWindow: () => void
  maximizeWindow: () => void
  closeWindow: () => void

  // Auto-update
  checkForUpdate: () => Promise<{ available: boolean; version?: string }>
  downloadUpdate: () => Promise<{ ok: boolean; error?: string }>
  installUpdate: () => Promise<void>
  onUpdateAvailable: (callback: (_: unknown, data: { version: string; releaseDate: string; releaseNotes: unknown }) => void) => () => void
  onUpdateDownloadProgress: (callback: (_: unknown, data: { percent: number; transferred: number; total: number; bytesPerSecond: number }) => void) => () => void
  onUpdateDownloaded: (callback: (_: unknown, data: { version: string }) => void) => () => void
  onUpdateError: (callback: (_: unknown, data: { message: string }) => void) => () => void

  // H3: IPC cleanup
  onBackendStatus: (callback: (_: unknown, connected: boolean) => void) => () => void
}

declare global {
  interface Window {
    electron: ElectronAPI
    api: V2FreeAPI
  }
}
