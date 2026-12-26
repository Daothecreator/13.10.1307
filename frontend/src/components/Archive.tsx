/*
 * ZAFLA Sovereign Intelligence Platform v4
 * Document Archive
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React, { useState } from 'react'
import { motion } from 'framer-motion'
import {
  Archive,
  Search,
  Download,
  ShieldCheck,
  Link2,
  Filter,
  FileText,
  Radio,
  Cpu,
  ChevronDown,
} from 'lucide-react'

type DocType = 'intelligence' | 'legal_act' | 'system_event'
type DocStatus = 'attested' | 'pending' | 'sealed'

interface DocumentRecord {
  id: string
  title: string
  type: DocType
  source: string
  date: string
  status: DocStatus
  hash: string
  size: string
}

const MOCK_DOCUMENTS: DocumentRecord[] = [
  {
    id: 'doc-001',
    title: 'SEC Insider Trade Analysis — IIXXMMXXI LLC',
    type: 'intelligence',
    source: 'SEC EDGAR',
    date: '2026-06-13',
    status: 'attested',
    hash: 'sha256:a3f7e2b1...',
    size: '142 KB',
  },
  {
    id: 'doc-002',
    title: 'Binance Wallet Cluster Anomaly Report',
    type: 'intelligence',
    source: 'Binance',
    date: '2026-06-13',
    status: 'attested',
    hash: 'sha256:b9e2c4d8...',
    size: '256 KB',
  },
  {
    id: 'doc-003',
    title: 'Indictment — IIXXMMXXI LLC',
    type: 'legal_act',
    source: 'Legal Workbench',
    date: '2026-06-12',
    status: 'sealed',
    hash: 'sha256:c1d5e8f2...',
    size: '1.2 MB',
  },
  {
    id: 'doc-004',
    title: 'IMF Macro Indicator — China Textile Import Spike',
    type: 'intelligence',
    source: 'IMF',
    date: '2026-06-11',
    status: 'attested',
    hash: 'sha256:d4f8a3b7...',
    size: '89 KB',
  },
  {
    id: 'doc-005',
    title: 'System Audit — Attestation Chain Verification',
    type: 'system_event',
    source: 'ZAFLA System',
    date: '2026-06-10',
    status: 'attested',
    hash: 'sha256:e5g9h2i6...',
    size: '12 KB',
  },
  {
    id: 'doc-006',
    title: 'World Bank GINI Coefficient Report Q2 2026',
    type: 'intelligence',
    source: 'World Bank',
    date: '2026-06-09',
    status: 'pending',
    hash: 'sha256:f7h3j9k1...',
    size: '340 KB',
  },
  {
    id: 'doc-007',
    title: 'Arrest Warrant — Subject Entity XYZ',
    type: 'legal_act',
    source: 'Legal Workbench',
    date: '2026-06-08',
    status: 'sealed',
    hash: 'sha256:g8i4l0m2...',
    size: '890 KB',
  },
]

const TYPE_ICONS: Record<DocType, React.ReactNode> = {
  intelligence: <Radio className="w-4 h-4 text-emerald-600" />,
  legal_act: <FileText className="w-4 h-4 text-zafla-gold" />,
  system_event: <Cpu className="w-4 h-4 text-blue-500" />,
}

const TYPE_LABELS: Record<DocType, string> = {
  intelligence: 'Intelligence',
  legal_act: 'Legal Act',
  system_event: 'System Event',
}

const ArchiveComponent: React.FC = () => {
  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState<DocType | 'all'>('all')
  const [showAttestation, setShowAttestation] = useState<string | null>(null)

  const filtered = MOCK_DOCUMENTS.filter((doc) => {
    const matchesSearch =
      doc.title.toLowerCase().includes(search.toLowerCase()) ||
      doc.hash.toLowerCase().includes(search.toLowerCase())
    const matchesType = typeFilter === 'all' || doc.type === typeFilter
    return matchesSearch && matchesType
  })

  const downloadFile = (doc: DocumentRecord) => {
    const blob = new Blob([`Encrypted content for ${doc.id}`], {
      type: 'application/octet-stream',
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${doc.id}.enc`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Archive className="w-5 h-5 text-zafla-gold" />
          <h2 className="text-lg font-bold text-zafla-charcoal">Document Archive</h2>
        </div>
        <p className="text-xs text-zafla-charcoal/60">
          {filtered.length} of {MOCK_DOCUMENTS.length} records
        </p>
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3 h-3 text-gray-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by title, source, or hash..."
            className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-sm text-xs text-zafla-charcoal focus:border-zafla-gold focus:ring-1 focus:ring-zafla-gold"
          />
        </div>
        <div className="relative">
          <Filter className="absolute left-3 top-1/2 -translate-y-1/2 w-3 h-3 text-gray-400" />
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value as DocType | 'all')}
            className="pl-9 pr-8 py-2 border border-gray-300 rounded-sm text-xs text-zafla-charcoal focus:border-zafla-gold focus:ring-1 focus:ring-zafla-gold appearance-none bg-white"
          >
            <option value="all">All Types</option>
            <option value="intelligence">Intelligence</option>
            <option value="legal_act">Legal Act</option>
            <option value="system_event">System Event</option>
          </select>
          <ChevronDown className="absolute right-3 top-1/2 -translate-y-1/2 w-3 h-3 text-gray-400 pointer-events-none" />
        </div>
      </div>

      {/* Table */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="bg-white border border-zafla-gold/30 rounded-sm overflow-hidden"
      >
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-zafla-navy text-white">
                <th className="px-4 py-3 text-left text-[10px] uppercase tracking-wider font-bold">
                  Type
                </th>
                <th className="px-4 py-3 text-left text-[10px] uppercase tracking-wider font-bold">
                  Title
                </th>
                <th className="px-4 py-3 text-left text-[10px] uppercase tracking-wider font-bold hidden md:table-cell">
                  Source
                </th>
                <th className="px-4 py-3 text-left text-[10px] uppercase tracking-wider font-bold hidden sm:table-cell">
                  Date
                </th>
                <th className="px-4 py-3 text-left text-[10px] uppercase tracking-wider font-bold">
                  Status
                </th>
                <th className="px-4 py-3 text-left text-[10px] uppercase tracking-wider font-bold hidden lg:table-cell">
                  Hash
                </th>
                <th className="px-4 py-3 text-right text-[10px] uppercase tracking-wider font-bold">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {filtered.map((doc) => (
                <React.Fragment key={doc.id}>
                  <tr className="hover:bg-zafla-beige/50 transition-colors">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        {TYPE_ICONS[doc.type]}
                        <span className="text-[10px] text-gray-500 hidden sm:inline">
                          {TYPE_LABELS[doc.type]}
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <p className="text-zafla-charcoal font-medium truncate max-w-[200px] sm:max-w-xs">
                        {doc.title}
                      </p>
                      <p className="text-[10px] text-gray-400 sm:hidden">{doc.source}</p>
                    </td>
                    <td className="px-4 py-3 text-gray-500 hidden md:table-cell">
                      {doc.source}
                    </td>
                    <td className="px-4 py-3 text-gray-500 hidden sm:table-cell">{doc.date}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-sm text-[10px] uppercase font-bold tracking-wider ${
                          doc.status === 'attested'
                            ? 'bg-emerald-50 text-emerald-700'
                            : doc.status === 'sealed'
                            ? 'bg-zafla-navy text-zafla-gold'
                            : 'bg-amber-50 text-amber-700'
                        }`}
                      >
                        {doc.status === 'attested' && (
                          <ShieldCheck className="w-2.5 h-2.5" />
                        )}
                        {doc.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-gray-400 font-mono hidden lg:table-cell">
                      {doc.hash}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() =>
                            setShowAttestation(
                              showAttestation === doc.id ? null : doc.id
                            )
                          }
                          className="p-1.5 text-gray-400 hover:text-zafla-gold transition-colors"
                          title="View attestation chain"
                        >
                          <Link2 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => downloadFile(doc)}
                          className="p-1.5 text-gray-400 hover:text-zafla-gold transition-colors"
                          title="Download encrypted file"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                  {/* Attestation Chain Detail */}
                  {showAttestation === doc.id && (
                    <motion.tr
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      className="bg-zafla-navy/5"
                    >
                      <td colSpan={7} className="px-4 py-3">
                        <div className="space-y-2">
                          <p className="text-[10px] text-zafla-charcoal/60 uppercase tracking-wider font-bold">
                            Attestation Chain
                          </p>
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                            <div className="bg-white border border-zafla-gold/20 rounded-sm p-2">
                              <p className="text-[10px] text-gray-400">Classical Hash</p>
                              <p className="text-xs text-zafla-charcoal font-mono truncate">
                                sha256:{doc.hash.split(':')[1]}
                              </p>
                            </div>
                            <div className="bg-white border border-zafla-gold/20 rounded-sm p-2">
                              <p className="text-[10px] text-gray-400">Composite Signature</p>
                              <p className="text-xs text-zafla-charcoal font-mono truncate">
                                0x{Math.random().toString(16).slice(2, 18)}...
                              </p>
                            </div>
                            <div className="bg-white border border-zafla-gold/20 rounded-sm p-2">
                              <p className="text-[10px] text-gray-400">STARK Proof</p>
                              <p className="text-xs text-zafla-charcoal font-mono truncate">
                                0x{Math.random().toString(16).slice(2, 18)}...
                              </p>
                            </div>
                          </div>
                        </div>
                      </td>
                    </motion.tr>
                  )}
                </React.Fragment>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-gray-400">
                    No documents match your search criteria.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </motion.div>
    </div>
  )
}

export default ArchiveComponent
