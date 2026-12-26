/*
 * ZAFLA Sovereign Intelligence Platform v4
 * BiCA Authentication Screen
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React, { useState } from 'react'
import { motion } from 'framer-motion'
import { Shield, Diamond, Lock } from 'lucide-react'
import { authApi } from '@/lib/api'
import { useZAFLAStore } from '@/store/useZAFLAStore'

const AuthScreen: React.FC = () => {
  const [protocol, setProtocol] = useState('')
  const [nonce, setNonce] = useState('')
  const [proof, setProof] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const login = useZAFLAStore((s) => s.login)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      const res = await authApi.bicaLogin({
        bica_protocol: protocol,
        bica_nonce: nonce,
        proof: proof,
      })

      const { access_token, role } = res.data
      localStorage.setItem('zafla_jwt', access_token)
      login({ protocol, role: role as 'operative' | 'commander' | 'omega', token: access_token })
    } catch (err) {
      setError('BiCA attestation failed. Verify your protocol, nonce, and proof.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#0a0f18] flex items-center justify-center p-4">
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6 }}
        className="w-full max-w-md"
      >
        {/* Frame */}
        <div className="relative border-2 border-zafla-gold p-8">
          {/* Inner border */}
          <div className="absolute inset-2 border border-zafla-gold/50 pointer-events-none" />

          {/* Diamond ornament */}
          <div className="flex justify-center mb-6">
            <Diamond className="w-6 h-6 text-zafla-gold" />
          </div>

          {/* Title */}
          <div className="text-center mb-8">
            <h1 className="text-white text-3xl font-bold tracking-[0.15em] uppercase font-serif">
              ZERO AZIMUTH
            </h1>
            <p className="text-zafla-gold text-xs tracking-[0.3em] uppercase mt-2">
              FULL LIABILITY AUTHORITY
            </p>
          </div>

          {/* Form */}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-[10px] text-zafla-gold/70 uppercase tracking-wider mb-1">
                BiCA Protocol
              </label>
              <input
                type="text"
                value={protocol}
                onChange={(e) => setProtocol(e.target.value)}
                placeholder="a8f3c9d2e1b40571"
                className="w-full zafla-input text-sm font-mono"
                required
              />
            </div>
            <div>
              <label className="block text-[10px] text-zafla-gold/70 uppercase tracking-wider mb-1">
                BiCA Nonce
              </label>
              <input
                type="password"
                value={nonce}
                onChange={(e) => setNonce(e.target.value)}
                placeholder="••••••••••••••••"
                className="w-full zafla-input text-sm font-mono"
                required
              />
            </div>
            <div>
              <label className="block text-[10px] text-zafla-gold/70 uppercase tracking-wider mb-1">
                Proof
              </label>
              <input
                type="password"
                value={proof}
                onChange={(e) => setProof(e.target.value)}
                placeholder="STARK proof signature"
                className="w-full zafla-input text-sm font-mono"
                required
              />
            </div>

            {error && (
              <motion.p
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="text-red-400 text-xs text-center"
              >
                {error}
              </motion.p>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full zafla-btn-primary py-3 text-sm mt-2 disabled:opacity-50"
            >
              {loading ? (
                <span className="flex items-center justify-center gap-2">
                  <Lock className="w-3 h-3 animate-pulse" />
                  Attesting...
                </span>
              ) : (
                'Attest Sovereign Identity'
              )}
            </button>
          </form>

          {/* Footer */}
          <div className="mt-6 text-center">
            <p className="text-gray-500 text-[10px] italic">
              Justice returns to its true meridian.
            </p>
          </div>
        </div>

        {/* Bottom badge */}
        <div className="flex items-center justify-center gap-2 mt-4">
          <Shield className="w-3 h-3 text-zafla-gold/50" />
          <span className="text-[10px] text-gray-600 uppercase tracking-wider">
            ZAFLA International Authority
          </span>
        </div>
      </motion.div>
    </div>
  )
}

export default AuthScreen
