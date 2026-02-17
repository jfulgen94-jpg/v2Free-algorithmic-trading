import { useEffect } from 'react'
import { Toaster } from 'sonner'
import { useCurrentPage, useSetBackendConnected } from '@/store'
import { Sidebar } from '@/components/Sidebar'
import { TitleBar } from '@/components/TitleBar'
import { ScannerPage } from '@/pages/ScannerPage'
import { PortfolioPage } from '@/pages/PortfolioPage'
import { ChartsPage } from '@/pages/ChartsPage'
import { DashboardPage } from '@/pages/DashboardPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { CommunityPage } from '@/pages/CommunityPage'
import { FormacionPage } from '@/pages/FormacionPage'

import { SchedulerPage } from '@/pages/SchedulerPage'

export default function App() {
  const currentPage = useCurrentPage()
  const setBackendConnected = useSetBackendConnected()

  // Check backend health on mount and periodically
  useEffect(() => {
    const checkBackend = async () => {
      try {
        const status = await window.api.getScannerStatus()
        setBackendConnected(status?.running === true)
      } catch {
        setBackendConnected(false)
      }
    }

    // H3: Use cleanup-capable listener instead of raw ipcRenderer.on
    const removeListener = window.api.onBackendStatus((_: unknown, connected: boolean) => {
      setBackendConnected(connected)
    })

    setTimeout(checkBackend, 2000)
    const interval = setInterval(checkBackend, 5000)
    return () => {
      clearInterval(interval)
      removeListener()  // H3: Properly remove IPC listener
    }
  }, [setBackendConnected])

  const renderPage = () => {
    switch (currentPage) {
      case 'scanner':
        return <ScannerPage />
      case 'portfolio':
        return <PortfolioPage />
      case 'charts':
        return <ChartsPage />
      case 'dashboard':
        return <DashboardPage />
      case 'scheduler':
        return <SchedulerPage />
      case 'settings':
        return <SettingsPage />
      case 'community':
        return <CommunityPage />
      case 'formacion':
        return <FormacionPage />
      default:
        return <ScannerPage />
    }
  }

  return (
    <div className="h-screen w-screen flex flex-col overflow-hidden bg-surface">
      <TitleBar />

      <div className="flex flex-1 overflow-hidden">
        <Sidebar />

        <main className="flex-1 overflow-hidden animate-fade-in">
          {renderPage()}
        </main>
      </div>

      <Toaster
        position="bottom-right"
        theme="dark"
        toastOptions={{
          style: {
            background: '#1a2332',
            border: '1px solid rgba(255,255,255,0.08)',
            color: '#fff',
          },
        }}
      />
    </div>
  )
}
