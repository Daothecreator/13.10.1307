/*
 * ZAFLA Sovereign Intelligence Platform v4
 * Sovereign Badge Component
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React from 'react'
import { Shield, Fingerprint } from 'lucide-react'

interface ZAFLABadgeProps {
  variant?: 'default' | 'compact' | 'large'
  showFingerprint?: boolean
}

const ZAFLABadge: React.FC<ZAFLABadgeProps> = ({
  variant = 'default',
  showFingerprint = true,
}) => {
  if (variant === 'compact') {
    return (
      <div className="inline-flex items-center gap-1.5 px-2 py-1 bg-zafla-navy border border-zafla-gold/30 rounded-sm">
        <Shield className="w-3 h-3 text-zafla-gold" />
        <span className="text-[10px] text-zafla-gold uppercase tracking-wider font-bold">
          ZAFLA
        </span>
      </div>
    )
  }

  if (variant === 'large') {
    return (
      <div className="inline-flex flex-col items-center gap-2 p-4 bg-zafla-navy border border-zafla-gold/30 rounded-sm">
        <Shield className="w-8 h-8 text-zafla-gold" />
        <div className="text-center">
          <p className="text-sm text-white font-bold uppercase tracking-[0.2em]">
            ZERO AZIMUTH
          </p>
          <p className="text-[10px] text-zafla-gold/70 uppercase tracking-wider mt-1">
            Full Liability Authority
          </p>
        </div>
        {showFingerprint && (
          <div className="flex items-center gap-1 mt-1">
            <Fingerprint className="w-3 h-3 text-zafla-gold/50" />
            <span className="text-[10px] text-gray-500 font-mono">
              {Math.random().toString(16).slice(2, 14).toUpperCase()}
            </span>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="inline-flex items-center gap-2 px-3 py-1.5 bg-zafla-navy border border-zafla-gold/30 rounded-sm">
      <Shield className="w-4 h-4 text-zafla-gold" />
      <div>
        <p className="text-xs text-white font-bold uppercase tracking-wider">ZAFLA</p>
        <p className="text-[10px] text-zafla-gold/70 uppercase tracking-wider">
          Sovereign Authority
        </p>
      </div>
      {showFingerprint && (
        <Fingerprint className="w-3 h-3 text-zafla-gold/40 ml-1" />
      )}
    </div>
  )
}

export default ZAFLABadge
