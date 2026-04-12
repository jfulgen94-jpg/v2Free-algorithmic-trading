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
  asymmetry?: number
  up_freq?: number
  confianza?: string
  tipo?: string
  trailing_stop_pct?: number
  ratio_rr?: string | number
  // FR / Macro extra
  fr_strategy?: string
  fr_indices?: string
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
  // Fundamentales
  tech_confidence?: number
  fundamental_score?: number | null
  revenue_growth?: number | null
  earnings_growth?: number | null
  gross_margins?: number | null
  operating_margins?: number | null
  return_on_equity?: number | null
  forward_pe?: number | null
}

export interface ScanMeta {
  universe_size?: number
  filtered_count?: number
  duration?: number
  macro_signals?: Record<string, string>
  top_sectors?: Array<{ sector: string; score: number; reasons: string[] }>
  fr_etf?: string
  fr_sector?: string
}

export interface ScanResponse {
  strategy: string
  signals: ScanSignal[]
  timestamp: string
  duration: number
  count?: number
  selected_sector?: string
  sector_strength?: Record<string, unknown>
  strategy_executed?: string
  meta?: ScanMeta
  from_weekly_cache?: boolean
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

export interface TradeRecordData {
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

export interface TradeStatsData {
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

export interface TradeHistoryResponse {
  trades: TradeRecordData[]
  stats: TradeStatsData
  equityCurve: { date: string; equity: number; trade: string }[]
  monthly: Record<string, number>
  error?: string
}

export interface SellResponse {
  id: string
  ticker: string
  profit: number
  profitPct: number
  result: string
  error?: string
}

// ─── V2Free API interface ───────────────────────────────────

interface V2FreeAPI {
  // Scanner
  runScan: (strategy: string) => Promise<ScanResponse>
  runAllScans: () => Promise<ScanAllResponse>
  runAutoScan: (sector?: string) => Promise<ScanResponse>
  getScannerStatus: () => Promise<{ running: boolean }>
  getSectorEtfs: () => Promise<Record<string, string>>

  // Market data
  getQuote: (ticker: string) => Promise<QuoteResponse>
  getHistory: (ticker: string, period?: string) => Promise<HistoryResponse>

  // Portfolio
  getPortfolio: () => Promise<PortfolioResponse>
  addPosition: (position: AddPositionInput) => Promise<PortfolioPositionData & MutationResponse>
  removePosition: (positionId: string) => Promise<MutationResponse>
  sellPosition: (positionId: string, exitPrice: number) => Promise<SellResponse>
  getTradeHistory: () => Promise<TradeHistoryResponse>
  downloadTradeHistoryCsv: () => Promise<string>
  calcKelly: (payload: {
    account_balance: number
    ticker?: string
    atr_pct?: number
    entry_price?: number
  }) => Promise<{
    ok: boolean
    based_on_trades: number
    kelly: {
      kelly_fraction: number
      half_kelly_fraction: number
      recommended_risk_pct: number
      win_rate: number
      profit_factor: number
    }
    sizing: {
      account_balance: number
      recommended_risk_pct: number
      max_risk_usd: number
      invest_simple_usd: number
      invest_atr_usd: number
      shares_atr: number
      atr_pct_used: number
    }
    error?: string
  }>
  getPortfolioRisk: () => Promise<{
    ok?: boolean
    error?: string
    total_value?: number
    n_positions?: number
    tickers?: string[]
    var?: {
      confidence: number
      horizon_days: number
      var_pct: number
      var_amount: number
      cvar_pct: number
      cvar_amount: number
    }
    metrics?: {
      annualized_return_pct: number
      annualized_volatility_pct: number
      sharpe_ratio: number
      sortino_ratio: number
      expected_max_drawdown_pct: number
      avg_correlation: number
    }
    simulation?: {
      n_simulations: number
      best_case_pct: number
      median_case_pct: number
      worst_case_pct: number
    }
    diversification?: {
      correlation_matrix: Record<string, Record<string, number>>
      diversification_score: number
    }
  }>
  checkDrawdown: (threshold?: number) => Promise<{
    shutdown: boolean
    drawdown_pct: number
    peak: number
    current: number
    threshold: number
    based_on_trades: number
    message: string
    error?: string
  }>
  getMarketRegime: () => Promise<{
    regime?: string
    description?: string
    recommended_strategies?: string[]
    metrics?: {
      trend_score: number
      current_volatility_annual: number
      historical_volatility_annual: number
      volatility_ratio: number
      month_return_pct: number
      quarter_return_pct: number
      above_sma50: boolean
      above_sma200: boolean
      golden_cross: boolean
    }
    fear_greed?: {
      score: number
      label: string
      components: Record<string, number>
    }
    risk_adjustment?: {
      position_size_multiplier: number
      max_positions: number
      stop_loss_tighter: boolean
    }
    timestamp?: string
    error?: string
  }>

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
