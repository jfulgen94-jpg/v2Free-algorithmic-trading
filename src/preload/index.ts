import { contextBridge, ipcRenderer } from 'electron'
import { electronAPI } from '@electron-toolkit/preload'

// Custom APIs for renderer
const api = {
  // Scanner
  runScan: (strategy: string) => ipcRenderer.invoke('scanner:run', strategy),
  runAllScans: () => ipcRenderer.invoke('scanner:run-all'),
  runAutoScan: (sector?: string) => ipcRenderer.invoke('scanner:run-auto', sector),
  getScannerStatus: () => ipcRenderer.invoke('scanner:status'),
  getSectorEtfs: () => ipcRenderer.invoke('market:sector-etfs'),

  // Market data
  getQuote: (ticker: string) => ipcRenderer.invoke('market:quote', ticker),
  getHistory: (ticker: string, period?: string) =>
    ipcRenderer.invoke('market:history', ticker, period || '1y'),

  // Portfolio
  getPortfolio: () => ipcRenderer.invoke('portfolio:get'),
  addPosition: (position: Record<string, unknown>) => ipcRenderer.invoke('portfolio:add', position),
  removePosition: (positionId: string) => ipcRenderer.invoke('portfolio:remove', positionId),
  sellPosition: (positionId: string, exitPrice: number) =>
    ipcRenderer.invoke('portfolio:sell', positionId, exitPrice),
  getTradeHistory: () => ipcRenderer.invoke('trade-history:get'),
  downloadTradeHistoryCsv: () => ipcRenderer.invoke('trade-history:csv'),
  calcKelly: (payload: { account_balance: number; ticker?: string; atr_pct?: number; entry_price?: number }) =>
    ipcRenderer.invoke('portfolio:kelly', payload),
  getPortfolioRisk: () => ipcRenderer.invoke('portfolio:risk'),
  checkDrawdown: (threshold?: number) => ipcRenderer.invoke('portfolio:drawdown-check', threshold),
  getMarketRegime: () => ipcRenderer.invoke('ml:market-regime'),

  // H1: Settings persistence (local file)
  loadSettings: () => ipcRenderer.invoke('settings:load'),
  saveSettings: (data: Record<string, any>) => ipcRenderer.invoke('settings:save', data),

  // Telegram
  telegramStatus: () => ipcRenderer.invoke('telegram:status'),
  telegramSaveConfig: (config: Record<string, any>) => ipcRenderer.invoke('telegram:save-config', config),
  telegramTest: () => ipcRenderer.invoke('telegram:test'),
  telegramLookupChatId: () => ipcRenderer.invoke('telegram:lookup-chat-id'),

  // App
  getVersion: () => ipcRenderer.invoke('app:version'),

  // Window controls
  minimizeWindow: () => ipcRenderer.send('window:minimize'),
  maximizeWindow: () => ipcRenderer.send('window:maximize'),
  closeWindow: () => ipcRenderer.send('window:close'),

  // Auto-update
  checkForUpdate: () => ipcRenderer.invoke('update:check'),
  downloadUpdate: () => ipcRenderer.invoke('update:download'),
  installUpdate: () => ipcRenderer.invoke('update:install'),
  onUpdateAvailable: (callback: (_: any, data: any) => void) => {
    ipcRenderer.on('update:available', callback)
    return () => ipcRenderer.removeListener('update:available', callback)
  },
  onUpdateDownloadProgress: (callback: (_: any, data: any) => void) => {
    ipcRenderer.on('update:download-progress', callback)
    return () => ipcRenderer.removeListener('update:download-progress', callback)
  },
  onUpdateDownloaded: (callback: (_: any, data: any) => void) => {
    ipcRenderer.on('update:downloaded', callback)
    return () => ipcRenderer.removeListener('update:downloaded', callback)
  },
  onUpdateError: (callback: (_: any, data: any) => void) => {
    ipcRenderer.on('update:error', callback)
    return () => ipcRenderer.removeListener('update:error', callback)
  },

  // H3: IPC cleanup — remove specific listener
  onBackendStatus: (callback: (_: any, connected: boolean) => void) => {
    ipcRenderer.on('backend:status', callback)
    return () => ipcRenderer.removeListener('backend:status', callback)
  },
}

if (process.contextIsolated) {
  try {
    contextBridge.exposeInMainWorld('electron', electronAPI)
    contextBridge.exposeInMainWorld('api', api)
  } catch (error) {
    console.error(error)
  }
} else {
  // @ts-ignore
  window.electron = electronAPI
  // @ts-ignore
  window.api = api
}
