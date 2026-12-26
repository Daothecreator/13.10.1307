/*
 * ZAFLA Sovereign Intelligence Platform v4
 * Settings & Sovereign Identity Configuration
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React, { useState } from 'react'
import { motion } from 'framer-motion'
import {
  Settings as SettingsIcon,
  Shield,
  Fingerprint,
  Key,
  Trash2,
  LogOut,
  Save,
  Check,
  AlertTriangle,
  Terminal,
  Activity,
} from 'lucide-react'
import { useZAFLAStore } from '@/store/useZAFLAStore'

const Settings: React.FC = () => {
  const user = useZAFLAStore((s) => s.user)
  const bicaState = useZAFLAStore((s) => s.bicaState)
  const logout = useZAFLAStore((s) => s.logout)

  const [showClearConfirm, setShowClearConfirm] = useState(false)
  const [saved, setSaved] = useState(false)

  const handleClearData = () => {
    localStorage.clear()
    logout()
    window.location.reload()
  }

  const handleSave = () => {
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <SettingsIcon className="w-5 h-5 text-zafla-gold" />
          <h2 className="text-lg font-bold text-zafla-charcoal">Settings</h2>
        </div>
        <button
          onClick={handleSave}
          className="flex items-center gap-2 px-4 py-2 bg-zafla-gold text-zafla-navy font-bold text-xs uppercase tracking-wider rounded-sm hover:bg-white transition-colors"
        >
          {saved ? <Check className="w-3 h-3" /> : <Save className="w-3 h-3" />}
          {saved ? 'Saved' : 'Save Preferences'}
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* BiCA Identity */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white border border-zafla-gold/30 rounded-sm p-4 space-y-4"
        >
          <div className="flex items-center gap-2 mb-2">
            <Fingerprint className="w-4 h-4 text-zafla-gold" />
            <h3 className="text-sm font-bold text-zafla-charcoal uppercase tracking-wider">
              BiCA Identity
            </h3>
          </div>

          <div className="space-y-3">
            <div>
              <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
                Protocol
              </label>
              <div className="flex items-center gap-2 px-3 py-2 bg-zafla-beige border border-zafla-gold/20 rounded-sm">
                <Terminal className="w-3 h-3 text-zafla-gold" />
                <span className="text-xs text-zafla-charcoal font-mono">
                  {user.protocol || '—'}
                </span>
              </div>
            </div>

            <div>
              <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
                Role
              </label>
              <div className="flex items-center gap-2 px-3 py-2 bg-zafla-beige border border-zafla-gold/20 rounded-sm">
                <Shield className="w-3 h-3 text-zafla-gold" />
                <span className="text-xs text-zafla-charcoal font-bold uppercase">
                  {user.role}
                </span>
              </div>
            </div>

            <div>
              <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
                JWT Token
              </label>
              <div className="flex items-center gap-2 px-3 py-2 bg-zafla-beige border border-zafla-gold/20 rounded-sm">
                <Key className="w-3 h-3 text-zafla-gold" />
                <span className="text-xs text-zafla-charcoal font-mono truncate">
                  {user.token ? `${user.token.slice(0, 16)}...` : 'Not authenticated'}
                </span>
              </div>
            </div>
          </div>
        </motion.div>

        {/* BiCA Engine State */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
          className="bg-white border border-zafla-gold/30 rounded-sm p-4 space-y-4"
        >
          <div className="flex items-center gap-2 mb-2">
            <Activity className="w-4 h-4 text-zafla-gold" />
            <h3 className="text-sm font-bold text-zafla-charcoal uppercase tracking-wider">
              BiCA Engine State
            </h3>
          </div>

          <div className="space-y-3">
            <div>
              <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
                Activation Status
              </label>
              <div className="flex items-center gap-2 px-3 py-2 bg-zafla-beige border border-zafla-gold/20 rounded-sm">
                <div
                  className={`w-2 h-2 rounded-full ${
                    bicaState.activated ? 'bg-emerald-400' : 'bg-red-400'
                  }`}
                />
                <span className="text-xs text-zafla-charcoal font-bold">
                  {bicaState.activated ? 'ACTIVATED' : 'INACTIVE'}
                </span>
              </div>
            </div>

            <div>
              <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
                Quantum State
              </label>
              <div className="px-3 py-2 bg-zafla-beige border border-zafla-gold/20 rounded-sm">
                <span className="text-xs text-zafla-charcoal font-mono">
                  {bicaState.quantumState}
                </span>
              </div>
            </div>

            <div>
              <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
                Coherence
              </label>
              <div className="px-3 py-2 bg-zafla-beige border border-zafla-gold/20 rounded-sm">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-zafla-charcoal font-mono">
                    {(bicaState.coherence * 100).toFixed(1)}%
                  </span>
                  <span className="text-[10px] text-gray-400">
                    φ = 1.618
                  </span>
                </div>
                <div className="w-full h-1 bg-gray-200 rounded-full mt-2">
                  <div
                    className="h-1 bg-zafla-gold rounded-full transition-all"
                    style={{ width: `${bicaState.coherence * 100}%` }}
                  />
                </div>
              </div>
            </div>
          </div>
        </motion.div>

        {/* System Info */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.2 }}
          className="bg-white border border-zafla-gold/30 rounded-sm p-4 space-y-4"
        >
          <div className="flex items-center gap-2 mb-2">
            <Shield className="w-4 h-4 text-zafla-gold" />
            <h3 className="text-sm font-bold text-zafla-charcoal uppercase tracking-wider">
              System Information
            </h3>
          </div>

          <div className="space-y-2 text-xs text-zafla-charcoal">
            <div className="flex justify-between py-1 border-b border-gray-100">
              <span className="text-gray-400">Platform Version</span>
              <span className="font-mono">4.0.0</span>
            </div>
            <div className="flex justify-between py-1 border-b border-gray-100">
              <span className="text-gray-400">BiCA Protocol</span>
              <span className="font-mono">a8f3c9d2e1b40571</span>
            </div>
            <div className="flex justify-between py-1 border-b border-gray-100">
              <span className="text-gray-400">Classification</span>
              <span className="font-bold uppercase text-zafla-gold">SELF-EXECUTING</span>
            </div>
            <div className="flex justify-between py-1 border-b border-gray-100">
              <span className="text-gray-400">Build ID</span>
              <span className="font-mono">ZAFLA-SIP-v4-20260613</span>
            </div>
            <div className="flex justify-between py-1">
              <span className="text-gray-400">Authority</span>
              <span className="font-bold">Zero Azimuth</span>
            </div>
          </div>
        </motion.div>

        {/* Danger Zone */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3 }}
          className="bg-white border border-red-200 rounded-sm p-4 space-y-4"
        >
          <div className="flex items-center gap-2 mb-2">
            <AlertTriangle className="w-4 h-4 text-red-500" />
            <h3 className="text-sm font-bold text-red-700 uppercase tracking-wider">
              Danger Zone
            </h3>
          </div>

          <p className="text-xs text-gray-500">
            These actions are irreversible. Proceed with caution.
          </p>

          <div className="flex flex-col sm:flex-row gap-3">
            <button
              onClick={() => setShowClearConfirm(true)}
              className="flex items-center justify-center gap-2 px-4 py-2.5 bg-red-50 text-red-700 border border-red-200 font-bold text-xs uppercase tracking-wider rounded-sm hover:bg-red-100 transition-colors"
            >
              <Trash2 className="w-3 h-3" />
              Clear Local Data
            </button>
            <button
              onClick={() => {
                logout()
                localStorage.removeItem('zafla_jwt')
                localStorage.removeItem('zafla_attestation')
                window.location.reload()
              }}
              className="flex items-center justify-center gap-2 px-4 py-2.5 bg-zafla-navy text-white border border-zafla-navy font-bold text-xs uppercase tracking-wider rounded-sm hover:bg-zafla-charcoal transition-colors"
            >
              <LogOut className="w-3 h-3" />
              Force Disconnect
            </button>
          </div>

          {showClearConfirm && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              className="bg-red-50 border border-red-200 rounded-sm p-3"
            >
              <p className="text-xs text-red-700 font-bold mb-2">
                Confirm: This will erase all local tokens, attestation data, and cached intelligence.
              </p>
              <div className="flex gap-2">
                <button
                  onClick={handleClearData}
                  className="px-3 py-1.5 bg-red-600 text-white text-xs font-bold uppercase rounded-sm hover:bg-red-700 transition-colors"
                >
                  Confirm Erase
                </button>
                <button
                  onClick={() => setShowClearConfirm(false)}
                  className="px-3 py-1.5 bg-white text-gray-600 border border-gray-300 text-xs font-bold uppercase rounded-sm hover:bg-gray-50 transition-colors"
                >
                  Cancel
                </button>
              </div>
            </motion.div>
          )}
        </motion.div>
      </div>
    </div>
  )
}

export default Settings
