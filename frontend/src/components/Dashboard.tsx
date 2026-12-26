/*
 * ZAFLA Sovereign Intelligence Platform v4
 * Intelligence Dashboard
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React, { useState } from 'react'
import { motion } from 'framer-motion'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  LineChart,
  Line,
  ResponsiveContainer,
} from 'recharts'
import {
  Database,
  FileText,
  Link2,
  Radio,
  ShieldCheck,
  Search,
  Zap,
  Gavel,
  FileSignature,
} from 'lucide-react'
import StatsCard from './StatsCard'

// Mock data
const sourceData = [
  { source: 'IMF', count: 142 },
  { source: 'SEC', count: 89 },
  { source: 'Binance', count: 234 },
  { source: 'Yahoo', count: 178 },
  { source: 'World Bank', count: 67 },
]

const timelineData = [
  { date: 'Jun 1', intel: 12 },
  { date: 'Jun 3', intel: 19 },
  { date: 'Jun 5', intel: 25 },
  { date: 'Jun 7', intel: 18 },
  { date: 'Jun 9', intel: 32 },
  { date: 'Jun 11', intel: 28 },
  { date: 'Jun 13', intel: 41 },
]

const feedItems = [
  {
    id: '1',
    source: 'SEC EDGAR',
    category: 'Insider Trades',
    summary: 'Entity IIXXMMXXI LLC filed Form 4 reporting 12,000,000 shares disposition',
    timestamp: '2026-06-13T14:22:00Z',
    status: 'attested',
  },
  {
    id: '2',
    source: 'Binance',
    category: 'Wallet Clustering',
    summary: 'Anomalous flow detected: 4,500 BTC through 23 addresses linked to known entity',
    timestamp: '2026-06-13T13:15:00Z',
    status: 'attested',
  },
  {
    id: '3',
    source: 'IMF',
    category: 'Macro Indicator',
    summary: 'China textile import data spike: 340% YoY increase through LA/LB ports',
    timestamp: '2026-06-13T11:45:00Z',
    status: 'attested',
  },
  {
    id: '4',
    source: 'World Bank',
    category: 'Development',
    summary: 'Inequality coefficient GINI exceeded 0.45 threshold in 4 target jurisdictions',
    timestamp: '2026-06-13T09:30:00Z',
    status: 'pending',
  },
]

const Dashboard: React.FC = () => {
  const [feed] = useState(feedItems)

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-zafla-charcoal">
            Intelligence Dashboard
          </h2>
          <p className="text-sm text-zafla-charcoal/60 mt-1">
            Real-time overview of sovereign intelligence operations
          </p>
        </div>
        <div className="flex items-center gap-2 px-3 py-1.5 bg-zafla-navy/10 border border-zafla-gold/40 rounded-sm">
          <Radio className="w-3 h-3 text-emerald-600 animate-pulse" />
          <span className="text-[10px] text-zafla-charcoal/70 uppercase tracking-wider font-bold">
            Live Feed
          </span>
        </div>
      </div>

      {/* Stats Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatsCard
          title="Total Intelligence Records"
          value="1,710"
          icon={Database}
          trend="+12% this week"
          color="navy"
        />
        <StatsCard
          title="Legal Acts Generated"
          value="47"
          icon={Gavel}
          trend="+3 pending attestation"
          color="gold"
        />
        <StatsCard
          title="Attestation Chain Length"
          value="8,392"
          icon={Link2}
          trend="SHA-3 composite verified"
          color="navy"
        />
        <StatsCard
          title="Active Data Sources"
          value="5"
          icon={Radio}
          trend="All operational"
          color="gold"
        />
      </div>

      {/* Charts & Feed Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Source Chart */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="lg:col-span-2 bg-white border border-zafla-gold/30 rounded-sm p-4"
        >
          <h3 className="text-sm font-bold text-zafla-charcoal uppercase tracking-wider mb-4">
            Intelligence by Source
          </h3>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={sourceData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e0d8" />
              <XAxis dataKey="source" tick={{ fontSize: 11, fill: '#1a1a1a' }} />
              <YAxis tick={{ fontSize: 11, fill: '#1a1a1a' }} />
              <Tooltip
                contentStyle={{
                  background: '#1a2332',
                  border: '1px solid #c9a84c',
                  color: '#fff',
                  fontSize: 12,
                }}
              />
              <Bar dataKey="count" fill="#c9a84c" radius={[2, 2, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </motion.div>

        {/* Timeline Chart */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
          className="bg-white border border-zafla-gold/30 rounded-sm p-4"
        >
          <h3 className="text-sm font-bold text-zafla-charcoal uppercase tracking-wider mb-4">
            Collection Timeline
          </h3>
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={timelineData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e0d8" />
              <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#1a1a1a' }} />
              <YAxis tick={{ fontSize: 10, fill: '#1a1a1a' }} />
              <Tooltip
                contentStyle={{
                  background: '#1a2332',
                  border: '1px solid #c9a84c',
                  color: '#fff',
                  fontSize: 12,
                }}
              />
              <Line
                type="monotone"
                dataKey="intel"
                stroke="#c9a84c"
                strokeWidth={2}
                dot={{ fill: '#1a2332', stroke: '#c9a84c', strokeWidth: 2, r: 3 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </motion.div>
      </div>

      {/* Feed & Quick Actions */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Real-time Feed */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.2 }}
          className="lg:col-span-2 bg-white border border-zafla-gold/30 rounded-sm p-4"
        >
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-bold text-zafla-charcoal uppercase tracking-wider">
              Latest Intelligence Feed
            </h3>
            <div className="flex items-center gap-1">
              <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              <span className="text-[10px] text-gray-500 uppercase tracking-wider">
                Real-time
              </span>
            </div>
          </div>

          <div className="space-y-3">
            {feed.map((item) => (
              <div
                key={item.id}
                className="flex items-start gap-3 p-3 border border-gray-200 rounded-sm hover:border-zafla-gold/40 transition-colors"
              >
                <div className="mt-0.5">
                  {item.status === 'attested' ? (
                    <ShieldCheck className="w-4 h-4 text-emerald-600" />
                  ) : (
                    <Search className="w-4 h-4 text-amber-500" />
                  )}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-[10px] text-zafla-gold font-bold uppercase tracking-wider">
                      {item.source}
                    </span>
                    <span className="text-[10px] text-gray-400">
                      {item.category}
                    </span>
                  </div>
                  <p className="text-xs text-zafla-charcoal/80 leading-relaxed truncate">
                    {item.summary}
                  </p>
                  <p className="text-[10px] text-gray-400 mt-1">
                    {new Date(item.timestamp).toLocaleString()}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Quick Actions */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3 }}
          className="bg-zafla-navy border border-zafla-gold/30 rounded-sm p-4"
        >
          <h3 className="text-sm font-bold text-white uppercase tracking-wider mb-4">
            Quick Actions
          </h3>
          <div className="space-y-3">
            <button className="w-full flex items-center gap-3 px-4 py-3 bg-zafla-gold/10 border border-zafla-gold/30 rounded-sm text-left hover:bg-zafla-gold/20 transition-colors group">
              <Zap className="w-4 h-4 text-zafla-gold group-hover:scale-110 transition-transform" />
              <div>
                <p className="text-xs text-white font-bold">Collect Intel</p>
                <p className="text-[10px] text-gray-400">Trigger data agent collection</p>
              </div>
            </button>
            <button className="w-full flex items-center gap-3 px-4 py-3 bg-zafla-gold/10 border border-zafla-gold/30 rounded-sm text-left hover:bg-zafla-gold/20 transition-colors group">
              <Gavel className="w-4 h-4 text-zafla-gold group-hover:scale-110 transition-transform" />
              <div>
                <p className="text-xs text-white font-bold">Generate Legal Act</p>
                <p className="text-[10px] text-gray-400">Draft indictment or warrant</p>
              </div>
            </button>
            <button className="w-full flex items-center gap-3 px-4 py-3 bg-zafla-gold/10 border border-zafla-gold/30 rounded-sm text-left hover:bg-zafla-gold/20 transition-colors group">
              <FileSignature className="w-4 h-4 text-zafla-gold group-hover:scale-110 transition-transform" />
              <div>
                <p className="text-xs text-white font-bold">Attest Document</p>
                <p className="text-[10px] text-gray-400">SHA-256 + STARK proof</p>
              </div>
            </button>
          </div>

          <div className="mt-4 pt-4 border-t border-zafla-gold/20">
            <p className="text-[10px] text-gray-500 uppercase tracking-wider">
              System Status
            </p>
            <div className="flex items-center gap-2 mt-2">
              <div className="w-2 h-2 rounded-full bg-emerald-400" />
              <span className="text-[10px] text-emerald-400">All modules operational</span>
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  )
}

export default Dashboard
