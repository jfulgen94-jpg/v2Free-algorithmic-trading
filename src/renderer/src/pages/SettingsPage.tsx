import { useState, useEffect, useCallback, useRef } from 'react'
import { toast } from 'sonner'
import { useBackendConnected } from '@/store'
import { Settings, Bell, Monitor, Palette, Database, Shield, Globe, Save, Send, Link2, CheckCircle2, AlertCircle, Loader2 } from 'lucide-react'
import { cn } from '@/lib/utils'

// ─── H1: All settings persisted to local file via IPC ───────

interface SettingSection {
  id: string
  icon: React.ComponentType<{ size?: number; className?: string }>
  label: string
}

const SECTIONS: SettingSection[] = [
  { id: 'general', icon: Settings, label: 'General' },
  { id: 'notifications', icon: Bell, label: 'Notifications' },
  { id: 'display', icon: Monitor, label: 'Display' },
  { id: 'theme', icon: Palette, label: 'Theme' },
  { id: 'data', icon: Database, label: 'Data Sources' },
  { id: 'security', icon: Shield, label: 'Security' },
  { id: 'api', icon: Globe, label: 'API Config' },
]

// Default settings values
const DEFAULTS: Record<string, any> = {
  defaultUniverse: 'S&P 500',
  maxSignals: 15,
  autoScan: false,
  riskPerTrade: '2%',
  defaultStopLoss: '10%',
  defaultTakeProfit: '20%',
  telegramEnabled: true,
  telegramPhone: '',
  alertPBS: true,
  alertMomentum: true,
  alertVolatility: true,
  alertDailySummary: false,
  fontSize: 'Medium',
  chartStyle: 'Candlestick',
  apiPort: 8888,
  pythonPath: '',
}

export function SettingsPage() {
  const [activeSection, setActiveSection] = useState('general')
  const backendConnected = useBackendConnected()
  const [settings, setSettings] = useState<Record<string, any>>(DEFAULTS)
  const [loaded, setLoaded] = useState(false)
  const [dirty, setDirty] = useState(false)
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // Load settings from disk on mount
  useEffect(() => {
    window.api.loadSettings().then((saved: Record<string, any>) => {
      if (saved && typeof saved === 'object') {
        setSettings({ ...DEFAULTS, ...saved })
      }
      setLoaded(true)
    }).catch(() => setLoaded(true))
  }, [])

  // Auto-save debounced (500ms after last change)
  const persistSettings = useCallback((updated: Record<string, any>) => {
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current)
    saveTimerRef.current = setTimeout(() => {
      window.api.saveSettings(updated).then(() => {
        setDirty(false)
      }).catch(() => {
        toast.error('Error guardando configuración')
      })
    }, 500)
  }, [])

  const updateSetting = useCallback((key: string, value: any) => {
    setSettings((prev) => {
      const updated = { ...prev, [key]: value }
      setDirty(true)
      persistSettings(updated)
      return updated
    })
  }, [persistSettings])

  const handleManualSave = useCallback(() => {
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current)
    window.api.saveSettings(settings).then(() => {
      setDirty(false)
      toast.success('Configuración guardada')
    }).catch(() => toast.error('Error guardando'))
  }, [settings])

  if (!loaded) {
    return (
      <div className="h-full flex items-center justify-center text-gray-500 text-sm">
        Cargando configuración...
      </div>
    )
  }

  return (
    <div className="h-full flex p-3 gap-3">
      {/* Settings nav */}
      <div className="w-52 shrink-0 panel">
        <div className="panel-header">
          <span>Settings</span>
          {dirty && (
            <button onClick={handleManualSave} className="text-accent hover:text-white transition-colors" title="Guardar">
              <Save size={14} />
            </button>
          )}
        </div>
        <div className="p-2 space-y-0.5">
          {SECTIONS.map((section) => {
            const Icon = section.icon
            return (
              <button
                key={section.id}
                onClick={() => setActiveSection(section.id)}
                className={cn(
                  'w-full flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors',
                  activeSection === section.id
                    ? 'bg-accent/15 text-accent'
                    : 'text-gray-400 hover:bg-white/5 hover:text-gray-300'
                )}
              >
                <Icon size={16} />
                {section.label}
              </button>
            )
          })}
        </div>
      </div>

      {/* Settings content */}
      <div className="flex-1 panel overflow-auto">
        <div className="panel-header">
          {SECTIONS.find((s) => s.id === activeSection)?.label || 'Settings'}
          {dirty && <span className="text-[10px] text-accent ml-2">● sin guardar</span>}
        </div>
        <div className="p-6 space-y-6 max-w-2xl">
          {activeSection === 'general' && (
            <>
              <SettingGroup title="Scanner Configuration">
                <SettingRow label="Default Universe" description="Stock universe for scanning">
                  <select
                    className="input w-48"
                    value={settings.defaultUniverse}
                    onChange={(e) => updateSetting('defaultUniverse', e.target.value)}
                  >
                    <option>S&amp;P 500</option>
                    <option>NASDAQ 100</option>
                    <option>EUROSTOXX 50</option>
                    <option>All Markets</option>
                  </select>
                </SettingRow>
                <SettingRow label="Max Signals" description="Maximum signals per strategy">
                  <input
                    type="number"
                    className="input w-24"
                    value={settings.maxSignals}
                    onChange={(e) => updateSetting('maxSignals', parseInt(e.target.value) || 15)}
                  />
                </SettingRow>
                <SettingRow label="Auto-scan" description="Run scanner automatically at market open">
                  <ToggleSwitch
                    checked={settings.autoScan}
                    onChange={(v) => updateSetting('autoScan', v)}
                  />
                </SettingRow>
              </SettingGroup>

              <SettingGroup title="Trading Parameters">
                <SettingRow label="Risk per Trade" description="Max % of portfolio per trade">
                  <input
                    type="text"
                    className="input w-24"
                    value={settings.riskPerTrade}
                    onChange={(e) => updateSetting('riskPerTrade', e.target.value)}
                  />
                </SettingRow>
                <SettingRow label="Stop Loss" description="Default stop loss percentage">
                  <input
                    type="text"
                    className="input w-24"
                    value={settings.defaultStopLoss}
                    onChange={(e) => updateSetting('defaultStopLoss', e.target.value)}
                  />
                </SettingRow>
                <SettingRow label="Take Profit" description="Default take profit percentage">
                  <input
                    type="text"
                    className="input w-24"
                    value={settings.defaultTakeProfit}
                    onChange={(e) => updateSetting('defaultTakeProfit', e.target.value)}
                  />
                </SettingRow>
              </SettingGroup>
            </>
          )}

          {activeSection === 'notifications' && (
            <TelegramSection settings={settings} updateSetting={updateSetting} />
          )}

          {activeSection === 'api' && (
            <SettingGroup title="Python Backend">
              <SettingRow label="Status" description="Connection to Python scanner engine">
                <div className="flex items-center gap-2">
                  <div className={cn('w-2 h-2 rounded-full', backendConnected ? 'bg-bullish' : 'bg-warning')} />
                  <span className={cn('text-sm', backendConnected ? 'text-bullish' : 'text-warning')}>
                    {backendConnected ? 'Conectado — Real' : 'Desconectado'}
                  </span>
                </div>
              </SettingRow>
              <SettingRow label="API Port" description="Local FastAPI server port">
                <input
                  type="number"
                  className="input w-24"
                  value={settings.apiPort}
                  onChange={(e) => updateSetting('apiPort', parseInt(e.target.value) || 8888)}
                />
              </SettingRow>
              <SettingRow label="Python Path" description="Path to Python executable">
                <input
                  type="text"
                  className="input w-64"
                  placeholder="python"
                  value={settings.pythonPath}
                  onChange={(e) => updateSetting('pythonPath', e.target.value)}
                />
              </SettingRow>
            </SettingGroup>
          )}

          {activeSection === 'display' && (
            <SettingGroup title="Appearance">
              <SettingRow label="Font Size" description="UI font size">
                <select
                  className="input w-32"
                  value={settings.fontSize}
                  onChange={(e) => updateSetting('fontSize', e.target.value)}
                >
                  <option>Small</option>
                  <option>Medium</option>
                  <option>Large</option>
                </select>
              </SettingRow>
              <SettingRow label="Chart Style" description="Default chart type">
                <select
                  className="input w-32"
                  value={settings.chartStyle}
                  onChange={(e) => updateSetting('chartStyle', e.target.value)}
                >
                  <option>Candlestick</option>
                  <option>Line</option>
                  <option>Bar</option>
                </select>
              </SettingRow>
            </SettingGroup>
          )}

          {!['general', 'notifications', 'api', 'display'].includes(activeSection) && (
            <div className="text-center py-12 text-gray-500">
              <p className="text-sm">Coming soon...</p>
              <p className="text-xs text-gray-600 mt-1">This section will be available in a future update</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function SettingGroup({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <h3 className="text-sm font-semibold text-white mb-4">{title}</h3>
      <div className="space-y-4">{children}</div>
    </div>
  )
}

function SettingRow({
  label,
  description,
  children,
}: {
  label: string
  description: string
  children: React.ReactNode
}) {
  return (
    <div className="flex items-center justify-between py-2">
      <div>
        <p className="text-sm text-gray-300">{label}</p>
        <p className="text-xs text-gray-500">{description}</p>
      </div>
      {children}
    </div>
  )
}

function ToggleSwitch({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      onClick={() => onChange(!checked)}
      className={cn(
        'w-10 h-5 rounded-full transition-colors duration-200 relative',
        checked ? 'bg-accent' : 'bg-gray-600'
      )}
    >
      <div
        className={cn(
          'w-4 h-4 rounded-full bg-white absolute top-0.5 transition-transform duration-200',
          checked ? 'translate-x-5' : 'translate-x-0.5'
        )}
      />
    </button>
  )
}

// ─── Telegram Section ───────────────────────────────────────

type TelegramStatus = 'loading' | 'not_configured' | 'pending' | 'linked' | 'error'

function TelegramSection({
  settings,
  updateSetting,
}: {
  settings: Record<string, any>
  updateSetting: (key: string, value: any) => void
}) {
  const [tgStatus, setTgStatus] = useState<TelegramStatus>('loading')
  const [chatId, setChatId] = useState(settings.telegramChatId || '')
  const [phone, setPhone] = useState(settings.telegramPhone || '')
  const [linking, setLinking] = useState(false)
  const [testing, setTesting] = useState(false)
  const [saving, setSaving] = useState(false)
  const [lookupResult, setLookupResult] = useState<string | null>(null)

  // Load current status from backend on mount
  useEffect(() => {
    window.api.telegramStatus().then((res) => {
      if (res.error || !res.available) {
        setTgStatus('error')
        return
      }
      setChatId(res.telegram_chat_id || '')
      setPhone(res.telegram_phone || '')
      setTgStatus(res.status as TelegramStatus)
      // Sync local settings state
      if (res.telegram_chat_id) updateSetting('telegramChatId', res.telegram_chat_id)
      if (res.telegram_phone) updateSetting('telegramPhone', res.telegram_phone)
      updateSetting('telegramEnabled', res.telegram_enabled)
    }).catch(() => setTgStatus('error'))
  }, [])

  const handleSave = useCallback(async () => {
    setSaving(true)
    try {
      const res = await window.api.telegramSaveConfig({
        telegram_enabled: settings.telegramEnabled ?? true,
        telegram_chat_id: chatId.trim(),
        telegram_phone: phone.trim(),
      })
      if (res.ok) {
        toast.success('Configuración Telegram guardada')
        setTgStatus(res.linked ? 'linked' : 'pending')
        updateSetting('telegramChatId', chatId.trim())
        updateSetting('telegramPhone', phone.trim())
      } else {
        toast.error(res.error || 'Error guardando')
      }
    } catch {
      toast.error('Error de conexión con el backend')
    } finally {
      setSaving(false)
    }
  }, [chatId, phone, settings.telegramEnabled, updateSetting])

  const handleLookup = useCallback(async () => {
    setLinking(true)
    setLookupResult(null)
    try {
      const res = await window.api.telegramLookupChatId()
      if (res.ok && res.chat_id) {
        setChatId(res.chat_id)
        setLookupResult(`Encontrado: ${res.first_name || res.username || ''} (${res.chat_id})`)
        toast.success(`Chat ID encontrado: ${res.chat_id}`)
      } else {
        setLookupResult(res.error || 'No se encontró ningún /start reciente')
        toast.error(res.error || 'No encontrado')
      }
    } catch {
      toast.error('Error de conexión')
    } finally {
      setLinking(false)
    }
  }, [])

  const handleTest = useCallback(async () => {
    setTesting(true)
    try {
      const res = await window.api.telegramTest()
      if (res.ok) {
        toast.success('Mensaje de prueba enviado — revisa tu Telegram')
      } else {
        toast.error(res.error || 'Error enviando test')
      }
    } catch {
      toast.error('Error de conexión')
    } finally {
      setTesting(false)
    }
  }, [])

  const statusIndicator = () => {
    switch (tgStatus) {
      case 'loading':
        return (
          <div className="flex items-center gap-2">
            <Loader2 size={14} className="animate-spin text-gray-400" />
            <span className="text-xs text-gray-400">Cargando...</span>
          </div>
        )
      case 'linked':
        return (
          <div className="flex items-center gap-2">
            <CheckCircle2 size={14} className="text-green-400" />
            <span className="text-xs text-green-400">Vinculado y activo</span>
          </div>
        )
      case 'pending':
        return (
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-yellow-400 animate-pulse" />
            <span className="text-xs text-yellow-400">Pendiente — falta Chat ID</span>
          </div>
        )
      case 'error':
        return (
          <div className="flex items-center gap-2">
            <AlertCircle size={14} className="text-red-400" />
            <span className="text-xs text-red-400">Backend no disponible</span>
          </div>
        )
      default:
        return (
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-gray-500" />
            <span className="text-xs text-gray-500">No configurado</span>
          </div>
        )
    }
  }

  return (
    <>
      <SettingGroup title="Telegram Notifications">
        <SettingRow label="Activar Telegram" description="Recibir alertas de señales por Telegram">
          <ToggleSwitch
            checked={settings.telegramEnabled ?? true}
            onChange={(v) => updateSetting('telegramEnabled', v)}
          />
        </SettingRow>
        <SettingRow label="Estado" description="Conexión con el bot @v2FreeBot">
          {statusIndicator()}
        </SettingRow>
      </SettingGroup>

      <SettingGroup title="Vincular cuenta de Telegram">
        <SettingRow label="Chat ID" description="Tu ID numérico de Telegram (obligatorio)">
          <input
            type="text"
            className="input w-56"
            placeholder="123456789"
            value={chatId}
            onChange={(e) => setChatId(e.target.value)}
          />
        </SettingRow>
        <SettingRow label="Teléfono (opcional)" description="Tu número con prefijo (ej: +34612345678)">
          <input
            type="tel"
            className="input w-56"
            placeholder="+34 6XX XXX XXX"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
          />
        </SettingRow>

        {/* Action buttons */}
        <div className="flex items-center gap-3 pt-2">
          <button
            onClick={handleLookup}
            disabled={linking || tgStatus === 'error'}
            className={cn(
              'flex items-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition-colors',
              'bg-blue-600/20 text-blue-400 hover:bg-blue-600/30 border border-blue-500/30',
              (linking || tgStatus === 'error') && 'opacity-50 cursor-not-allowed'
            )}
          >
            {linking ? <Loader2 size={14} className="animate-spin" /> : <Link2 size={14} />}
            {linking ? 'Buscando...' : 'Buscar Chat ID'}
          </button>

          <button
            onClick={handleSave}
            disabled={saving || !chatId.trim()}
            className={cn(
              'flex items-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition-colors',
              'bg-accent/20 text-accent hover:bg-accent/30 border border-accent/30',
              (saving || !chatId.trim()) && 'opacity-50 cursor-not-allowed'
            )}
          >
            {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
            Guardar
          </button>

          <button
            onClick={handleTest}
            disabled={testing || !chatId.trim() || tgStatus === 'error'}
            className={cn(
              'flex items-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition-colors',
              'bg-green-600/20 text-green-400 hover:bg-green-600/30 border border-green-500/30',
              (testing || !chatId.trim() || tgStatus === 'error') && 'opacity-50 cursor-not-allowed'
            )}
          >
            {testing ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
            Enviar Test
          </button>
        </div>

        {lookupResult && (
          <p className="text-xs text-blue-300 mt-2">{lookupResult}</p>
        )}
      </SettingGroup>

      <div className="p-4 rounded-lg bg-blue-500/5 border border-blue-500/20 text-xs text-gray-400 space-y-2">
        <p className="text-blue-400 font-medium text-sm">¿Cómo funciona?</p>
        <ol className="list-decimal list-inside space-y-1">
          <li>Abre Telegram y busca <span className="text-white font-mono">@v2FreeBot</span></li>
          <li>Envía <span className="text-white font-mono">/start</span> al bot</li>
          <li>Vuelve aquí y pulsa <span className="text-blue-300 font-medium">Buscar Chat ID</span> — se autodetectará</li>
          <li>Pulsa <span className="text-accent font-medium">Guardar</span> para vincular tu cuenta</li>
          <li>Pulsa <span className="text-green-300 font-medium">Enviar Test</span> para verificar que funciona</li>
        </ol>
        <p className="text-gray-500 mt-2">
          También puedes obtener tu Chat ID manualmente enviando <span className="text-white font-mono">/start</span> a
          {' '}<span className="text-white font-mono">@userinfobot</span> en Telegram y copiando el número.
        </p>
      </div>

      <SettingGroup title="Preferencias de Alertas">
        <SettingRow label="Señales PBS-BKS" description="Recibir alertas de Pullback Buy System">
          <ToggleSwitch
            checked={settings.alertPBS}
            onChange={(v) => updateSetting('alertPBS', v)}
          />
        </SettingRow>
        <SettingRow label="Señales Momentum" description="Recibir alertas de Momentum">
          <ToggleSwitch
            checked={settings.alertMomentum}
            onChange={(v) => updateSetting('alertMomentum', v)}
          />
        </SettingRow>
        <SettingRow label="Señales Volatilidad" description="Recibir alertas de Asimetría Volatilidad">
          <ToggleSwitch
            checked={settings.alertVolatility}
            onChange={(v) => updateSetting('alertVolatility', v)}
          />
        </SettingRow>
        <SettingRow label="Resumen diario" description="Recibir un resumen al cierre de mercado">
          <ToggleSwitch
            checked={settings.alertDailySummary}
            onChange={(v) => updateSetting('alertDailySummary', v)}
          />
        </SettingRow>
      </SettingGroup>
    </>
  )
}
