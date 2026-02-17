import { autoUpdater, UpdateInfo } from 'electron-updater'
import { BrowserWindow, ipcMain } from 'electron'
import { is } from '@electron-toolkit/utils'

/**
 * Auto-updater module for v2Free 2.0
 *
 * Uses electron-updater with GitHub Releases as the update source.
 * In dev mode, auto-update is disabled.
 *
 * Update flow:
 * 1. App starts → checks for updates silently
 * 2. If update found → notifies renderer via IPC
 * 3. User can trigger download via IPC
 * 4. Download progress sent to renderer
 * 5. When ready → user prompted to restart
 */

export class AutoUpdater {
  private mainWindow: BrowserWindow | null = null

  constructor(window: BrowserWindow) {
    this.mainWindow = window

    // Don't check for updates in dev mode
    if (is.dev) {
      console.log('[AutoUpdater] Skipped — dev mode')
      return
    }

    // Configure
    autoUpdater.autoDownload = false // Let user decide when to download
    autoUpdater.autoInstallOnAppQuit = true // Install on quit if downloaded
    autoUpdater.logger = {
      info: (msg: string) => console.log('[AutoUpdater]', msg),
      warn: (msg: string) => console.warn('[AutoUpdater]', msg),
      error: (msg: string) => console.error('[AutoUpdater]', msg),
      debug: (msg: string) => console.log('[AutoUpdater:debug]', msg),
    }

    this.setupEvents()
    this.setupIPC()

    // Check for updates after a short delay (let the app fully load first)
    setTimeout(() => {
      this.checkForUpdates()
    }, 10000)
  }

  private setupEvents(): void {
    autoUpdater.on('checking-for-update', () => {
      console.log('[AutoUpdater] Checking for updates...')
      this.sendToRenderer('update:checking')
    })

    autoUpdater.on('update-available', (info: UpdateInfo) => {
      console.log(`[AutoUpdater] Update available: v${info.version}`)
      this.sendToRenderer('update:available', {
        version: info.version,
        releaseDate: info.releaseDate,
        releaseNotes: info.releaseNotes,
      })
    })

    autoUpdater.on('update-not-available', (_info: UpdateInfo) => {
      console.log('[AutoUpdater] App is up to date')
      this.sendToRenderer('update:not-available')
    })

    autoUpdater.on('download-progress', (progress) => {
      console.log(
        `[AutoUpdater] Download: ${progress.percent.toFixed(1)}% (${(progress.transferred / 1048576).toFixed(1)}/${(progress.total / 1048576).toFixed(1)} MB)`
      )
      this.sendToRenderer('update:download-progress', {
        percent: progress.percent,
        transferred: progress.transferred,
        total: progress.total,
        bytesPerSecond: progress.bytesPerSecond,
      })
    })

    autoUpdater.on('update-downloaded', (info: UpdateInfo) => {
      console.log(`[AutoUpdater] Update downloaded: v${info.version}`)
      this.sendToRenderer('update:downloaded', {
        version: info.version,
      })
    })

    autoUpdater.on('error', (err: Error) => {
      console.error('[AutoUpdater] Error:', err.message)
      this.sendToRenderer('update:error', { message: err.message })
    })
  }

  private setupIPC(): void {
    // Renderer can request checking for updates
    ipcMain.handle('update:check', async () => {
      return this.checkForUpdates()
    })

    // Renderer can trigger download
    ipcMain.handle('update:download', async () => {
      try {
        await autoUpdater.downloadUpdate()
        return { ok: true }
      } catch (err) {
        return { ok: false, error: (err as Error).message }
      }
    })

    // Renderer can trigger install & restart
    ipcMain.handle('update:install', () => {
      autoUpdater.quitAndInstall(false, true)
    })
  }

  private async checkForUpdates(): Promise<{ available: boolean; version?: string }> {
    try {
      const result = await autoUpdater.checkForUpdates()
      if (result?.updateInfo) {
        return {
          available: result.updateInfo.version !== autoUpdater.currentVersion.version,
          version: result.updateInfo.version,
        }
      }
      return { available: false }
    } catch (err) {
      console.error('[AutoUpdater] Check failed:', (err as Error).message)
      return { available: false }
    }
  }

  private sendToRenderer(channel: string, data?: Record<string, unknown>): void {
    if (this.mainWindow && !this.mainWindow.isDestroyed()) {
      this.mainWindow.webContents.send(channel, data)
    }
  }

  /** Clean up IPC handlers */
  cleanup(): void {
    ipcMain.removeHandler('update:check')
    ipcMain.removeHandler('update:download')
    ipcMain.removeHandler('update:install')
  }
}
