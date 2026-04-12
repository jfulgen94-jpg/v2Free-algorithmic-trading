import { app, shell, BrowserWindow, ipcMain } from 'electron'
import { join } from 'path'
import { readFileSync, writeFileSync, existsSync, mkdirSync } from 'fs'
import { electronApp, optimizer, is } from '@electron-toolkit/utils'
import { PythonBridge } from './python-bridge'
import { AutoUpdater } from './auto-updater'
import { API_PORT } from './config'

let mainWindow: BrowserWindow | null = null
let pythonBridge: PythonBridge | null = null
let autoUpdaterInstance: AutoUpdater | null = null

// ─── H1: Settings persistence ──────────────────────────────
const SETTINGS_DIR = join(app.getPath('userData'), 'v2free')
const SETTINGS_FILE = join(SETTINGS_DIR, 'settings.json')

function loadSettings(): Record<string, unknown> {
  try {
    if (existsSync(SETTINGS_FILE)) {
      return JSON.parse(readFileSync(SETTINGS_FILE, 'utf-8'))
    }
  } catch (e) {
    console.error('[Settings] Error loading:', e)
  }
  return {}
}

function saveSettings(data: Record<string, unknown>): void {
  try {
    if (!existsSync(SETTINGS_DIR)) mkdirSync(SETTINGS_DIR, { recursive: true })
    writeFileSync(SETTINGS_FILE, JSON.stringify(data, null, 2), 'utf-8')
  } catch (e) {
    console.error('[Settings] Error saving:', e)
  }
}

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1600,
    height: 1000,
    minWidth: 1200,
    minHeight: 800,
    show: false,
    autoHideMenuBar: true,
    backgroundColor: '#0f1419',
    titleBarStyle: 'hidden',
    titleBarOverlay: {
      color: '#0f1419',
      symbolColor: '#6b7280',
      height: 36
    },
    webPreferences: {
      preload: join(__dirname, '../preload/index.js'),
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false
    }
  })

  mainWindow.on('ready-to-show', () => {
    mainWindow?.show()
  })

  mainWindow.webContents.setWindowOpenHandler((details) => {
    shell.openExternal(details.url)
    return { action: 'deny' }
  })

  // HMR for renderer in dev, file in production
  if (is.dev && process.env['ELECTRON_RENDERER_URL']) {
    mainWindow.loadURL(process.env['ELECTRON_RENDERER_URL'])
  } else {
    mainWindow.loadFile(join(__dirname, '../renderer/index.html'))
  }
}

// ─── IPC Handlers ──────────────────────────────────────────
// H3: All handlers registered once, cleaned up on window close
// L11: Whitelist of valid strategy identifiers
const VALID_STRATEGIES = new Set([
  'pbs', 'momentum', 'momentum_nasdaq', 'momentum_euro', 'volatility', 'auto',
  'pairs_sector',
  'momentum_dax', 'momentum_ftse', 'momentum_ibex', 'momentum_cac',
  'fr_pbs', 'fr_momentum', 'fr_asimetria',
  'macro_pbs', 'macro_momentum', 'macro_asimetria',
])

function setupIPC(): void {
  // Python Bridge scan — L11: validate strategy before forwarding
  ipcMain.handle('scanner:run', async (_event, strategy: string) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    if (typeof strategy !== 'string' || !VALID_STRATEGIES.has(strategy)) {
      return { error: `Invalid strategy: ${strategy}. Valid: ${Array.from(VALID_STRATEGIES).join(', ')}` }
    }
    return pythonBridge.runScan(strategy)
  })

  ipcMain.handle('scanner:run-all', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.runAllScans()
  })

  ipcMain.handle('scanner:run-auto', async (_event, sector?: string) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.runAutoScan(sector)
  })

  ipcMain.handle('market:sector-etfs', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.getSectorEtfs()
  })

  ipcMain.handle('scanner:status', async () => {
    if (!pythonBridge) return { running: false }
    const health = await pythonBridge.checkHealth()
    return { running: health.connected }
  })

  ipcMain.handle('market:quote', async (_event, ticker: string) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.getQuote(ticker)
  })

  ipcMain.handle('market:history', async (_event, ticker: string, period: string) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.getHistory(ticker, period)
  })

  ipcMain.handle('portfolio:get', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.getPortfolio()
  })

  ipcMain.handle('portfolio:add', async (_event, position: Record<string, unknown>) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.addPosition(position)
  })

  ipcMain.handle('portfolio:remove', async (_event, positionId: string) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.removePosition(positionId)
  })

  ipcMain.handle('portfolio:sell', async (_event, positionId: string, exitPrice: number) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.sellPosition(positionId, exitPrice)
  })

  ipcMain.handle('trade-history:get', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.getTradeHistory()
  })

  ipcMain.handle('trade-history:csv', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.downloadTradeHistoryCsv()
  })

  ipcMain.handle('portfolio:kelly', async (_event, payload: Record<string, unknown>) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.calcKelly(payload as { account_balance: number; ticker?: string; atr_pct?: number; entry_price?: number })
  })

  ipcMain.handle('portfolio:risk', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.getPortfolioRisk()
  })

  ipcMain.handle('portfolio:drawdown-check', async (_event, threshold?: number) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.checkDrawdown(threshold)
  })

  ipcMain.handle('ml:market-regime', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.getMarketRegime()
  })

  ipcMain.handle('app:version', () => {
    return app.getVersion()
  })

  // H1: Settings persistence (local file, not server)
  ipcMain.handle('settings:load', () => loadSettings())
  ipcMain.handle('settings:save', (_event, data: Record<string, unknown>) => {
    saveSettings(data)
    return { ok: true }
  })

  // Telegram
  ipcMain.handle('telegram:status', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.telegramStatus()
  })
  ipcMain.handle('telegram:save-config', async (_event, config: Record<string, unknown>) => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.telegramSaveConfig(config)
  })
  ipcMain.handle('telegram:test', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.telegramTest()
  })
  ipcMain.handle('telegram:lookup-chat-id', async () => {
    if (!pythonBridge) return { error: 'Python bridge not ready' }
    return pythonBridge.telegramLookupChatId()
  })

  // Tunnel URL — for desktop UI to show connection info
  ipcMain.handle('tunnel:status', async () => {
    if (!pythonBridge) return { active: false, tunnel_url: null }
    try {
      const res = await fetch(`http://127.0.0.1:${API_PORT}/api/tunnel-url`, {
        signal: AbortSignal.timeout(5000)
      })
      if (res.ok) return res.json()
      return { active: false, tunnel_url: null }
    } catch {
      return { active: false, tunnel_url: null }
    }
  })

  // Window controls
  ipcMain.on('window:minimize', () => mainWindow?.minimize())
  ipcMain.on('window:maximize', () => {
    if (mainWindow?.isMaximized()) {
      mainWindow.unmaximize()
    } else {
      mainWindow?.maximize()
    }
  })
  ipcMain.on('window:close', () => mainWindow?.close())
}

// H3: Remove all IPC handlers to prevent memory leaks
function cleanupIPC(): void {
  const channels = [
    'scanner:run', 'scanner:run-all', 'scanner:status',
    'market:quote', 'market:history',
    'portfolio:get', 'portfolio:add', 'portfolio:remove', 'portfolio:sell',
    'trade-history:get', 'trade-history:csv',
    'app:version', 'settings:load', 'settings:save',
    'telegram:status', 'telegram:save-config', 'telegram:test', 'telegram:lookup-chat-id',
    'tunnel:status'
  ]
  channels.forEach((ch) => ipcMain.removeHandler(ch))
  ipcMain.removeAllListeners('window:minimize')
  ipcMain.removeAllListeners('window:maximize')
  ipcMain.removeAllListeners('window:close')
}

// ─── Single instance lock ──────────────────────────────────
const gotLock = app.requestSingleInstanceLock()

if (!gotLock) {
  app.quit()
} else {
  app.on('second-instance', () => {
    // Someone tried to open a second instance — focus the existing window
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore()
      mainWindow.focus()
    }
  })

  app.whenReady().then(async () => {
    electronApp.setAppUserModelId('com.v2free.trading')
    app.on('browser-window-created', (_, window) => {
      optimizer.watchWindowShortcuts(window)
    })

    setupIPC()

    // 1. Show window FIRST so user sees the app immediately
    createWindow()

    // 2. Initialize auto-updater after window is created
    if (mainWindow) {
      autoUpdaterInstance = new AutoUpdater(mainWindow)
    }

    // 3. Start Python backend in background (don't block window)
    pythonBridge = new PythonBridge()
    const startBackend = async (attempt = 1): Promise<void> => {
      try {
        await pythonBridge!.start()
        console.log(`✅ Python backend started on port ${API_PORT}`)
        // Notify renderer that backend is ready
        mainWindow?.webContents.send('backend:status', true)
      } catch (err) {
        console.error(`⚠️ Python backend failed (attempt ${attempt}):`, err)
        if (attempt < 3) {
          console.log(`Retrying backend start in 3 seconds (attempt ${attempt + 1})...`)
          await new Promise((r) => setTimeout(r, 3000))
          return startBackend(attempt + 1)
        }
        console.error('⚠️ Python backend failed after 3 attempts — app will run without backend')
        mainWindow?.webContents.send('backend:status', false)
      }
    }
    startBackend()

    // Notify renderer of backend status after window loads
    if (mainWindow) {
      mainWindow.webContents.on('did-finish-load', async () => {
        if (pythonBridge) {
          const health = await pythonBridge.checkHealth()
          mainWindow?.webContents.send('backend:status', health.connected)
        }
      })
    }

    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) createWindow()
    })
  })
}

// M11: Always quit on all platforms (this app needs the Python backend —
//       keeping it "docked" without a window on macOS serves no purpose)
app.on('window-all-closed', () => {
  cleanupIPC()  // H3: Clean up IPC listeners
  autoUpdaterInstance?.cleanup()
  pythonBridge?.stop()
  app.quit()
})
