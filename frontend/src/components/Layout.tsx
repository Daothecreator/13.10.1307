/*
 * ZAFLA Sovereign Intelligence Platform v4
 * Main Application Layout
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import {
  LayoutDashboard,
  Terminal as TerminalIcon,
  Scale,
  Archive,
  Settings,
  Shield,
  Menu,
  X,
  LogOut,
  User,
  Activity,
} from 'lucide-react'
import { useZAFLAStore } from '@/store/useZAFLAStore'

interface LayoutProps {
  children: React.ReactNode
  mobileSidebarOpen: boolean
  setMobileSidebarOpen: (open: boolean) => void
}

const NAV_ITEMS = [
  { path: '/', label: 'Dashboard', icon: LayoutDashboard },
  { path: '/terminal', label: 'Terminal', icon: TerminalIcon },
  { path: '/legal', label: 'Legal Workbench', icon: Scale },
  { path: '/archive', label: 'Archive', icon: Archive },
  { path: '/settings', label: 'Settings', icon: Settings },
]

const Layout: React.FC<LayoutProps> = ({
  children,
  mobileSidebarOpen,
  setMobileSidebarOpen,
}) => {
  const navigate = useNavigate()
  const location = useLocation()
  const user = useZAFLAStore((s) => s.user)
  const bicaState = useZAFLAStore((s) => s.bicaState)
  const logout = useZAFLAStore((s) => s.logout)

  const currentTime = new Date().toLocaleString('en-GB', {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    timeZoneName: 'short',
  })

  const handleNav = (path: string) => {
    navigate(path)
    setMobileSidebarOpen(false)
  }

  const handleLogout = () => {
    logout()
    localStorage.removeItem('zafla_jwt')
    localStorage.removeItem('zafla_attestation')
    window.location.reload()
  }

  return (
    <div className="flex min-h-screen bg-[#0a0f18]">
      {/* Mobile Sidebar Overlay */}
      <AnimatePresence>
        {mobileSidebarOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-40 bg-black/60 md:hidden"
            onClick={() => setMobileSidebarOpen(false)}
          />
        )}
      </AnimatePresence>

      {/* Sidebar */}
      <aside
        className={`
          fixed inset-y-0 left-0 z-50 w-64 bg-zafla-navy border-r border-zafla-gold/30
          flex flex-col
          transition-transform duration-300 ease-in-out
          md:relative md:translate-x-0
          ${mobileSidebarOpen ? 'translate-x-0' : '-translate-x-full'}
        `}
      >
        {/* Sidebar Header */}
        <div className="p-6 border-b border-zafla-gold/30">
          <div className="flex items-center gap-2">
            <Shield className="w-6 h-6 text-zafla-gold" />
            <div>
              <h1 className="text-white font-bold text-sm tracking-[0.2em] uppercase">
                ZERO AZIMUTH
              </h1>
              <p className="text-zafla-gold/70 text-[10px] tracking-wider uppercase">
                Sovereign Intelligence
              </p>
            </div>
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-3 py-4 space-y-1">
          {NAV_ITEMS.map((item) => {
            const isActive = location.pathname === item.path
            return (
              <button
                key={item.path}
                onClick={() => handleNav(item.path)}
                className={`
                  w-full flex items-center gap-3 px-3 py-2.5 rounded-sm text-sm transition-all
                  ${
                    isActive
                      ? 'bg-zafla-gold/20 text-zafla-gold border-l-2 border-zafla-gold'
                      : 'text-gray-300 hover:bg-white/5 hover:text-white'
                  }
                `}
              >
                <item.icon className="w-4 h-4" />
                <span>{item.label}</span>
              </button>
            )
          })}
        </nav>

        {/* User Section */}
        <div className="p-4 border-t border-zafla-gold/30">
          <div className="flex items-center gap-3 mb-3">
            <div className="w-8 h-8 rounded-full bg-zafla-gold/20 flex items-center justify-center">
              <User className="w-4 h-4 text-zafla-gold" />
            </div>
            <div className="overflow-hidden">
              <p className="text-white text-xs font-medium truncate">
                {user.protocol || 'Unknown Protocol'}
              </p>
              <p className="text-zafla-gold/70 text-[10px] uppercase tracking-wider">
                {user.role}
              </p>
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="w-full flex items-center gap-2 px-3 py-2 text-xs text-gray-400 hover:text-red-400 transition-colors"
          >
            <LogOut className="w-3 h-3" />
            <span>Disconnect</span>
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="h-14 bg-zafla-navy border-b border-zafla-gold/30 flex items-center justify-between px-4 md:px-6">
          <div className="flex items-center gap-4">
            <button
              onClick={() => setMobileSidebarOpen(true)}
              className="md:hidden text-gray-300 hover:text-white"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="hidden md:flex items-center gap-2">
              <span className="text-[10px] text-gray-400 uppercase tracking-wider">
                Protocol
              </span>
              <span className="text-xs text-white font-mono">
                {user.protocol || '—'}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-4 md:gap-6">
            {/* BiCA Attestation Status */}
            <div className="flex items-center gap-2">
              <div className="relative">
                <div className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                <div className="absolute inset-0 w-2 h-2 rounded-full bg-emerald-400 animate-ping opacity-30" />
              </div>
              <span className="text-[10px] text-emerald-400 uppercase tracking-wider hidden md:inline">
                BiCA Attested
              </span>
            </div>

            {/* Role Badge */}
            <div className="flex items-center gap-2 px-2.5 py-1 bg-zafla-gold/10 border border-zafla-gold/30 rounded-sm">
              <Shield className="w-3 h-3 text-zafla-gold" />
              <span className="text-[10px] text-zafla-gold uppercase tracking-wider font-bold">
                {user.role}
              </span>
            </div>

            {/* Timestamp */}
            <div className="hidden md:flex items-center gap-2">
              <Activity className="w-3 h-3 text-zafla-gold/70" />
              <span className="text-[10px] text-gray-400 font-mono">
                {currentTime}
              </span>
            </div>
          </div>
        </header>

        {/* Content */}
        <main className="flex-1 p-4 md:p-6 overflow-y-auto">
          <div className="bg-zafla-beige border border-zafla-gold/30 rounded-sm min-h-[calc(100vh-8rem)] p-4 md:p-6 text-zafla-charcoal">
            {children}
          </div>
        </main>

        {/* Footer */}
        <footer className="h-8 bg-zafla-navy border-t border-zafla-gold/30 flex items-center justify-center px-4">
          <p className="text-[10px] text-gray-500 uppercase tracking-wider">
            ZAFLA International Authority | Cryptographically Secured
          </p>
        </footer>
      </div>
    </div>
  )
}

export default Layout
