import { spawn, ChildProcess, execSync } from 'child_process'
import { join } from 'path'
import { existsSync } from 'fs'
import { app } from 'electron'
import { is } from '@electron-toolkit/utils'
import { API_PORT, API_BASE } from './config'

export class PythonBridge {
  private process: ChildProcess | null = null
  private _isRunning = false
  private _stopped = false  // True when intentionally stopped (app closing)
  private _restartCount = 0  // C3: Track restart attempts
  private static readonly MAX_RESTARTS = 3  // C3: Cap auto-restarts

  private getPythonPath(): string {
    if (is.dev) {
      return join(process.cwd(), 'python')
    }
    return join(app.getPath('exe'), '..', 'resources', 'python')
  }

  private getPythonExe(): string {
    if (is.dev) {
      // Dev: use .venv
      const venvPython = join(process.cwd(), '.venv', 'Scripts', 'python.exe')
      if (process.platform === 'win32' && existsSync(venvPython)) {
        return venvPython
      }
      const venvPython3 = join(process.cwd(), '.venv', 'bin', 'python3')
      if (existsSync(venvPython3)) {
        return venvPython3
      }
    } else {
      // Production: use bundled python-embed (embedded Python distribution)
      const resourcesDir = join(app.getPath('exe'), '..', 'resources')
      // Embedded Python: python.exe is at root level (not in Scripts/)
      const bundledPython = join(resourcesDir, 'python-env', 'python.exe')
      if (existsSync(bundledPython)) {
        return bundledPython
      }
      // Fallback for Unix-like systems
      const bundledPython3 = join(resourcesDir, 'python-env', 'bin', 'python3')
      if (existsSync(bundledPython3)) {
        return bundledPython3
      }
    }
    return process.platform === 'win32' ? 'python' : 'python3'
  }

  async start(): Promise<void> {
    const pythonDir = this.getPythonPath()
    const pythonExe = this.getPythonExe()

    console.log(`[PythonBridge] pythonDir = ${pythonDir}`)
    console.log(`[PythonBridge] pythonExe = ${pythonExe}`)
    console.log(`[PythonBridge] exists = ${existsSync(pythonExe)}`)
    console.log(`[PythonBridge] cwd = ${process.cwd()}`)

    // L12: Kill any existing process on the API port (cross-platform)
    if (process.platform === 'win32') {
      try {
        execSync(
          `for /f "tokens=5" %a in ('netstat -ano ^| findstr :${API_PORT} ^| findstr LISTENING') do taskkill /PID %a /F`,
          { shell: 'cmd.exe', stdio: 'ignore', timeout: 5000 }
        )
        console.log(`[PythonBridge] Cleared port ${API_PORT}`)
      } catch {
        // No process on that port — fine
      }
    } else {
      // macOS / Linux
      try {
        execSync(`lsof -ti :${API_PORT} | xargs kill -9 2>/dev/null || true`, {
          stdio: 'ignore',
          timeout: 5000,
        })
        console.log(`[PythonBridge] Cleared port ${API_PORT}`)
      } catch {
        // No process on that port — fine
      }
    }

    return new Promise((resolve, reject) => {
      let resolved = false  // C4: Guard against double resolve

      try {
        // For embedded Python, ensure Lib/site-packages is on the path
        const pythonEnvDir = is.dev
          ? join(process.cwd(), '.venv')
          : join(app.getPath('exe'), '..', 'resources', 'python-env')
        const sitePackages = is.dev
          ? join(pythonEnvDir, 'Lib', 'site-packages')
          : join(pythonEnvDir, 'Lib', 'site-packages')

        this.process = spawn(pythonExe, ['-m', 'uvicorn', 'api:app', '--port', String(API_PORT), '--host', '0.0.0.0'], {
          cwd: pythonDir,
          stdio: ['pipe', 'pipe', 'pipe'],
          env: {
            ...process.env,
            PYTHONUNBUFFERED: '1',
            PYTHONPATH: sitePackages
          }
        })
      } catch (spawnErr) {
        console.error('[PythonBridge] spawn failed:', spawnErr)
        reject(spawnErr)
        return
      }

      const timeout = setTimeout(() => {
        if (!resolved) {
          resolved = true
          reject(new Error('Python backend startup timeout'))
        }
      }, 30000)

      const onReady = (): void => {
        if (!resolved) {
          resolved = true
          this._isRunning = true
          this._restartCount = 0  // C3: Reset counter on successful start
          clearTimeout(timeout)
          resolve()
        }
      }

      this.process.stdout?.on('data', (data) => {
        const msg = data.toString()
        console.log('[Python]', msg.trim())
        if (msg.includes('Uvicorn running') || msg.includes('Application startup complete')) {
          onReady()
        }
      })

      this.process.stderr?.on('data', (data) => {
        const msg = data.toString()
        console.error('[Python ERROR]', msg.trim())
        // uvicorn logs to stderr actually
        if (msg.includes('Uvicorn running') || msg.includes('Application startup complete')) {
          onReady()
        }
      })

      this.process.on('error', (err) => {
        if (!resolved) {
          resolved = true
          clearTimeout(timeout)
          this._isRunning = false
          reject(err)
        }
      })

      this.process.on('exit', (code) => {
        this._isRunning = false
        console.log(`[PythonBridge] Process exited with code ${code}`)
        // C3: Auto-restart with limit
        if (!this._stopped && this._restartCount < PythonBridge.MAX_RESTARTS) {
          this._restartCount++
          console.log(`[PythonBridge] Auto-restarting in 2s (attempt ${this._restartCount}/${PythonBridge.MAX_RESTARTS})...`)
          setTimeout(() => {
            if (!this._stopped) {
              this.start().then(() => {
                console.log('[PythonBridge] Auto-restart successful')
              }).catch((err) => {
                console.error('[PythonBridge] Auto-restart failed:', err)
              })
            }
          }, 2000)
        } else if (!this._stopped) {
          console.error(`[PythonBridge] Max restarts (${PythonBridge.MAX_RESTARTS}) reached — giving up`)
        }
      })
    })
  }

  // M9: Proper process termination with SIGTERM fallback + force-kill
  stop(): void {
    this._stopped = true
    if (this.process) {
      const pid = this.process.pid
      try {
        this.process.kill('SIGTERM')
      } catch {
        // Ignore — process may already be dead
      }
      // Force-kill after 3s if still alive
      if (pid) {
        setTimeout(() => {
          try {
            if (process.platform === 'win32') {
              execSync(`taskkill /PID ${pid} /T /F`, { stdio: 'ignore', timeout: 5000 })
            } else {
              process.kill(pid, 'SIGKILL')
            }
          } catch {
            /* already dead — fine */
          }
        }, 3000)
      }
      this.process = null
      this._isRunning = false
    }
  }

  isRunning(): boolean {
    return this._isRunning
  }

  // M10: Per-endpoint timeouts — scans get 10min, quotes/portfolio get shorter timeouts
  private async apiCall<T>(endpoint: string, options?: RequestInit & { timeoutMs?: number }): Promise<T> {
    const controller = new AbortController()
    const ms = options?.timeoutMs ?? 600000
    const timeout = setTimeout(() => controller.abort(), ms)

    try {
      // Strip custom key before passing to fetch
      const { timeoutMs: _, ...fetchOpts } = (options || {}) as RequestInit & { timeoutMs?: number }
      const res = await fetch(`${API_BASE}${endpoint}`, {
        ...fetchOpts,
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          ...fetchOpts?.headers
        }
      })

      if (!res.ok) {
        const text = await res.text()
        throw new Error(`API error ${res.status}: ${text}`)
      }

      return res.json()
    } finally {
      clearTimeout(timeout)
    }
  }

  async runScan(strategy: string): Promise<Record<string, unknown>> {
    return this.apiCall(`/api/scan/${strategy}`, { timeoutMs: 600000 })
  }

  async runAllScans(): Promise<Record<string, unknown>> {
    return this.apiCall('/api/scan-all', { timeoutMs: 600000 })
  }

  async runAutoScan(sector?: string): Promise<Record<string, unknown>> {
    const endpoint = sector
      ? `/api/scan/auto?sector=${encodeURIComponent(sector)}`
      : '/api/scan/auto'
    return this.apiCall(endpoint, { timeoutMs: 600000 })
  }

  async getSectorEtfs(): Promise<Record<string, string>> {
    return this.apiCall('/api/market/sector-etfs', { timeoutMs: 15000 })
  }

  async getSectorEtfStrength(period: string = '3mo', lookbackDays: number = 20): Promise<Record<string, unknown>> {
    return this.apiCall(`/api/market/sector-etf-strength?period=${encodeURIComponent(period)}&lookback_days=${encodeURIComponent(String(lookbackDays))}`, {
      timeoutMs: 600000,
    })
  }

  async getQuote(ticker: string): Promise<Record<string, unknown>> {
    return this.apiCall(`/api/market/quote/${ticker}`, { timeoutMs: 15000 })
  }

  async getHistory(ticker: string, period: string = '1y'): Promise<Record<string, unknown>> {
    return this.apiCall(`/api/market/history/${ticker}?period=${period}`, { timeoutMs: 30000 })
  }

  async getPortfolio(): Promise<Record<string, unknown>> {
    return this.apiCall('/api/portfolio', { timeoutMs: 60000 })
  }

  async addPosition(position: Record<string, unknown>): Promise<Record<string, unknown>> {
    return this.apiCall('/api/portfolio/add', {
      method: 'POST',
      body: JSON.stringify(position),
      timeoutMs: 15000,
    })
  }

  async removePosition(positionId: string): Promise<Record<string, unknown>> {
    return this.apiCall(`/api/portfolio/${positionId}`, {
      method: 'DELETE',
      timeoutMs: 15000,
    })
  }

  async sellPosition(positionId: string, exitPrice: number): Promise<Record<string, unknown>> {
    return this.apiCall(`/api/portfolio/${positionId}/sell`, {
      method: 'POST',
      body: JSON.stringify({ exitPrice }),
      timeoutMs: 15000,
    })
  }

  async getTradeHistory(): Promise<Record<string, unknown>> {
    return this.apiCall('/api/trade-history', { timeoutMs: 30000 })
  }

  async calcKelly(payload: { account_balance: number; ticker?: string; atr_pct?: number; entry_price?: number }): Promise<Record<string, unknown>> {
    return this.apiCall('/api/kelly', {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 10000,
    })
  }

  async getPortfolioRisk(): Promise<Record<string, unknown>> {
    return this.apiCall('/api/ml/portfolio-risk', { timeoutMs: 60000 })
  }

  async checkDrawdown(threshold?: number): Promise<Record<string, unknown>> {
    const qs = threshold !== undefined ? `?threshold=${threshold}` : ''
    return this.apiCall(`/api/portfolio/drawdown-check${qs}`, { timeoutMs: 10000 })
  }

  async getMarketRegime(): Promise<Record<string, unknown>> {
    return this.apiCall('/api/ml/market-regime', { timeoutMs: 30000 })
  }

  async downloadTradeHistoryCsv(): Promise<string> {
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), 30000)
    try {
      const res = await fetch(`${API_BASE}/api/trade-history/csv`, {
        signal: controller.signal
      })
      if (!res.ok) throw new Error(`CSV download failed: ${res.status}`)
      return res.text()
    } finally {
      clearTimeout(timeout)
    }
  }

  // ─── Telegram ─────────────────────────────────────────────

  async telegramStatus(): Promise<Record<string, unknown>> {
    return this.apiCall('/api/telegram/status', { timeoutMs: 10000 })
  }

  async telegramSaveConfig(config: Record<string, unknown>): Promise<Record<string, unknown>> {
    return this.apiCall('/api/telegram/config', {
      method: 'POST',
      body: JSON.stringify(config),
      timeoutMs: 10000,
    })
  }

  async telegramTest(): Promise<Record<string, unknown>> {
    return this.apiCall('/api/telegram/test', {
      method: 'POST',
      timeoutMs: 15000,
    })
  }

  async telegramLookupChatId(): Promise<Record<string, unknown>> {
    return this.apiCall('/api/telegram/lookup-chat-id', {
      method: 'POST',
      timeoutMs: 15000,
    })
  }

  async checkHealth(): Promise<{ status: string; connected: boolean }> {
    try {
      const res = await fetch(`${API_BASE}/api/health`, {
        signal: AbortSignal.timeout(5000)
      })
      if (res.ok) {
        this._isRunning = true
        return { status: 'ok', connected: true }
      }
      return { status: 'error', connected: false }
    } catch {
      return { status: 'unreachable', connected: false }
    }
  }
}
