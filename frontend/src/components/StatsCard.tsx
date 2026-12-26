/*
 * ZAFLA Sovereign Intelligence Platform v4
 * Reusable Stats Card Component
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React from 'react'
import { LucideIcon, TrendingUp, TrendingDown } from 'lucide-react'

interface StatsCardProps {
  title: string
  value: string
  icon: LucideIcon
  trend?: string
  color: 'navy' | 'gold'
}

const StatsCard: React.FC<StatsCardProps> = ({ title, value, icon: Icon, trend, color }) => {
  const isPositive = !trend?.includes('pending')

  return (
    <div
      className={`
        border rounded-sm p-4 transition-all hover:shadow-md
        ${
          color === 'navy'
            ? 'bg-zafla-navy border-zafla-gold/20'
            : 'bg-white border-zafla-gold/30'
        }
      `}
    >
      <div className="flex items-start justify-between">
        <div>
          <p
            className={`text-[10px] uppercase tracking-wider font-bold ${
              color === 'navy' ? 'text-gray-400' : 'text-zafla-charcoal/50'
            }`}
          >
            {title}
          </p>
          <p
            className={`text-2xl font-bold mt-1 ${
              color === 'navy' ? 'text-white' : 'text-zafla-charcoal'
            }`}
          >
            {value}
          </p>
        </div>
        <div
          className={`
            p-2 rounded-sm
            ${color === 'navy' ? 'bg-zafla-gold/10' : 'bg-zafla-gold/10'}
          `}
        >
          <Icon
            className={`w-4 h-4 ${
              color === 'navy' ? 'text-zafla-gold' : 'text-zafla-gold'
            }`}
          />
        </div>
      </div>
      {trend && (
        <div className="flex items-center gap-1 mt-3">
          {isPositive ? (
            <TrendingUp className="w-3 h-3 text-emerald-500" />
          ) : (
            <TrendingDown className="w-3 h-3 text-amber-500" />
          )}
          <span
            className={`text-[10px] ${
              isPositive ? 'text-emerald-600' : 'text-amber-600'
            }`}
          >
            {trend}
          </span>
        </div>
      )}
    </div>
  )
}

export default StatsCard
