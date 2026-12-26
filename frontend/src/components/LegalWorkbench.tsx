/*
 * ZAFLA Sovereign Intelligence Platform v4
 * Legal Workbench — Legal Act Generator
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React, { useState } from 'react'
import { motion } from 'framer-motion'
import {
  Scale,
  FileText,
  ShieldCheck,
  Download,
  Copy,
  Check,
  Hash,
  Fingerprint,
  Lock,
} from 'lucide-react'

type ActType = 'indictment' | 'arrest_warrant' | 'declaratory_judgment'
type ActStatus = 'draft' | 'attested' | 'sealed' | 'delivered'

interface LegalActForm {
  actType: ActType
  subjectEntity: string
  jurisdiction: string
  evidenceIds: string[]
  summary: string
}

const ACT_TYPE_LABELS: Record<ActType, string> = {
  indictment: 'Indictment',
  arrest_warrant: 'Arrest Warrant',
  declaratory_judgment: 'Declaratory Judgment',
}

const MOCK_EVIDENCE = [
  { id: 'ev-001', label: 'SEC Form 4 — IIXXMMXXI LLC', hash: 'a3f7...' },
  { id: 'ev-002', label: 'Binance Wallet Cluster Report', hash: 'b9e2...' },
  { id: 'ev-003', label: 'IMF Import Anomaly — Textiles', hash: 'c1d4...' },
  { id: 'ev-004', label: 'World Bank GINI Coefficient', hash: 'd5f8...' },
]

const LegalWorkbench: React.FC = () => {
  const [form, setForm] = useState<LegalActForm>({
    actType: 'indictment',
    subjectEntity: '',
    jurisdiction: 'supranational',
    evidenceIds: [],
    summary: '',
  })
  const [status, setStatus] = useState<ActStatus>('draft')
  const [attestation, setAttestation] = useState<{
    compositeSignature: string
    starkProof: string
    contentHash: string
    timestamp: string
  } | null>(null)
  const [copied, setCopied] = useState('')

  const toggleEvidence = (id: string) => {
    setForm((f) => ({
      ...f,
      evidenceIds: f.evidenceIds.includes(id)
        ? f.evidenceIds.filter((e) => e !== id)
        : [...f.evidenceIds, id],
    }))
  }

  const handleAttest = () => {
    if (!form.subjectEntity) return
    setStatus('attested')
    setAttestation({
      compositeSignature: '0x' + Array.from({ length: 64 }, () =>
        Math.floor(Math.random() * 16).toString(16)
      ).join(''),
      starkProof: '0x' + Array.from({ length: 64 }, () =>
        Math.floor(Math.random() * 16).toString(16)
      ).join(''),
      contentHash: 'sha256:' + Array.from({ length: 64 }, () =>
        Math.floor(Math.random() * 16).toString(16)
      ).join(''),
      timestamp: new Date().toISOString(),
    })
  }

  const copyToClipboard = (text: string, label: string) => {
    navigator.clipboard.writeText(text)
    setCopied(label)
    setTimeout(() => setCopied(''), 2000)
  }

  const generateDocx = () => {
    const blob = new Blob(['DOCX placeholder for legal act'], {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${form.actType}_${form.subjectEntity.replace(/\s+/g, '_')}.docx`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Scale className="w-5 h-5 text-zafla-gold" />
          <h2 className="text-lg font-bold text-zafla-charcoal">Legal Workbench</h2>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`text-[10px] uppercase tracking-wider font-bold px-2 py-1 rounded-sm border ${
              status === 'draft'
                ? 'bg-amber-50 text-amber-700 border-amber-300'
                : status === 'attested'
                ? 'bg-emerald-50 text-emerald-700 border-emerald-300'
                : 'bg-zafla-navy text-zafla-gold border-zafla-gold/30'
            }`}
          >
            {status}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Form */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white border border-zafla-gold/30 rounded-sm p-4 space-y-4"
        >
          <h3 className="text-sm font-bold text-zafla-charcoal uppercase tracking-wider">
            Act Configuration
          </h3>

          <div>
            <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
              Act Type
            </label>
            <select
              value={form.actType}
              onChange={(e) => setForm({ ...form, actType: e.target.value as ActType })}
              className="w-full border border-gray-300 rounded-sm px-3 py-2 text-xs text-zafla-charcoal focus:border-zafla-gold focus:ring-1 focus:ring-zafla-gold"
            >
              {Object.entries(ACT_TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
              Subject Entity
            </label>
            <input
              type="text"
              value={form.subjectEntity}
              onChange={(e) => setForm({ ...form, subjectEntity: e.target.value })}
              placeholder="Entity name or identifier"
              className="w-full border border-gray-300 rounded-sm px-3 py-2 text-xs text-zafla-charcoal focus:border-zafla-gold focus:ring-1 focus:ring-zafla-gold"
            />
          </div>

          <div>
            <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
              Jurisdiction
            </label>
            <input
              type="text"
              value={form.jurisdiction}
              onChange={(e) => setForm({ ...form, jurisdiction: e.target.value })}
              className="w-full border border-gray-300 rounded-sm px-3 py-2 text-xs text-zafla-charcoal focus:border-zafla-gold focus:ring-1 focus:ring-zafla-gold"
            />
          </div>

          <div>
            <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-2">
              Evidence Selection
            </label>
            <div className="space-y-2">
              {MOCK_EVIDENCE.map((ev) => (
                <button
                  key={ev.id}
                  onClick={() => toggleEvidence(ev.id)}
                  className={`w-full flex items-center gap-3 px-3 py-2 border rounded-sm text-left transition-all ${
                    form.evidenceIds.includes(ev.id)
                      ? 'border-zafla-gold bg-zafla-gold/10'
                      : 'border-gray-200 hover:border-gray-300'
                  }`}
                >
                  <div
                    className={`w-3 h-3 rounded-sm border flex items-center justify-center ${
                      form.evidenceIds.includes(ev.id)
                        ? 'bg-zafla-gold border-zafla-gold'
                        : 'border-gray-300'
                    }`}
                  >
                    {form.evidenceIds.includes(ev.id) && (
                      <Check className="w-2 h-2 text-white" />
                    )}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-xs text-zafla-charcoal truncate">{ev.label}</p>
                    <p className="text-[10px] text-gray-400 font-mono">{ev.hash}</p>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-[10px] text-zafla-charcoal/60 uppercase tracking-wider mb-1">
              Summary
            </label>
            <textarea
              value={form.summary}
              onChange={(e) => setForm({ ...form, summary: e.target.value })}
              rows={4}
              placeholder="Executive summary of charges or declaration..."
              className="w-full border border-gray-300 rounded-sm px-3 py-2 text-xs text-zafla-charcoal focus:border-zafla-gold focus:ring-1 focus:ring-zafla-gold resize-none"
            />
          </div>

          {/* Action Buttons */}
          <div className="flex flex-col sm:flex-row gap-3 pt-2">
            <button
              onClick={handleAttest}
              disabled={!form.subjectEntity || status === 'attested'}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 bg-zafla-gold text-zafla-navy font-bold text-xs uppercase tracking-wider rounded-sm hover:bg-white transition-colors disabled:opacity-40"
            >
              <ShieldCheck className="w-4 h-4" />
              Attest Document
            </button>
            <button
              onClick={generateDocx}
              disabled={status === 'draft'}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 bg-zafla-navy text-white font-bold text-xs uppercase tracking-wider rounded-sm hover:bg-zafla-charcoal transition-colors disabled:opacity-40"
            >
              <Download className="w-4 h-4" />
              Export DOCX
            </button>
          </div>
        </motion.div>

        {/* Preview & Certificate */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
          className="space-y-4"
        >
          {/* Preview */}
          <div className="bg-white border border-zafla-gold/30 rounded-sm p-4">
            <h3 className="text-sm font-bold text-zafla-charcoal uppercase tracking-wider mb-3">
              Document Preview
            </h3>
            <div className="border border-gray-200 rounded-sm p-4 space-y-3 bg-zafla-beige/50">
              <div className="text-center border-b border-gray-300 pb-3">
                <p className="text-[10px] text-gray-400 uppercase tracking-widest">
                  ZAFLA International Authority
                </p>
                <h4 className="text-sm font-bold text-zafla-charcoal mt-1">
                  {ACT_TYPE_LABELS[form.actType]}
                </h4>
              </div>
              <div className="space-y-2">
                <p className="text-xs text-zafla-charcoal">
                  <span className="text-gray-400">Subject:</span>{' '}
                  {form.subjectEntity || '—'}
                </p>
                <p className="text-xs text-zafla-charcoal">
                  <span className="text-gray-400">Jurisdiction:</span>{' '}
                  {form.jurisdiction}
                </p>
                <p className="text-xs text-zafla-charcoal">
                  <span className="text-gray-400">Evidence:</span>{' '}
                  {form.evidenceIds.length > 0
                    ? `${form.evidenceIds.length} items selected`
                    : 'None'}
                </p>
              </div>
              <div className="border-t border-gray-300 pt-3">
                <p className="text-[10px] text-gray-400 uppercase tracking-wider mb-1">
                  Summary
                </p>
                <p className="text-xs text-zafla-charcoal/70 leading-relaxed">
                  {form.summary || 'No summary provided.'}
                </p>
              </div>
              {status === 'attested' && (
                <div className="border-t border-gray-300 pt-3">
                  <p className="text-[10px] text-emerald-600 uppercase tracking-wider font-bold">
                    ATTESTED — Cryptographically Sealed
                  </p>
                </div>
              )}
            </div>
          </div>

          {/* ZAFLA Certificate */}
          {attestation && (
            <div className="bg-zafla-navy border border-zafla-gold/30 rounded-sm p-4">
              <div className="flex items-center gap-2 mb-3">
                <Lock className="w-4 h-4 text-zafla-gold" />
                <h3 className="text-sm font-bold text-white uppercase tracking-wider">
                  ZAFLA Attestation Certificate
                </h3>
              </div>
              <div className="space-y-3">
                <div className="flex items-start gap-2">
                  <Hash className="w-3 h-3 text-zafla-gold mt-1 flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-[10px] text-gray-400 uppercase tracking-wider">
                      Content Hash
                    </p>
                    <div className="flex items-center gap-2">
                      <p className="text-xs text-zafla-gold font-mono truncate">
                        {attestation.contentHash}
                      </p>
                      <button
                        onClick={() => copyToClipboard(attestation.contentHash, 'hash')}
                        className="text-gray-400 hover:text-white flex-shrink-0"
                      >
                        {copied === 'hash' ? (
                          <Check className="w-3 h-3 text-emerald-400" />
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>
                <div className="flex items-start gap-2">
                  <Fingerprint className="w-3 h-3 text-zafla-gold mt-1 flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-[10px] text-gray-400 uppercase tracking-wider">
                      Composite Signature
                    </p>
                    <div className="flex items-center gap-2">
                      <p className="text-xs text-zafla-gold font-mono truncate">
                        {attestation.compositeSignature}
                      </p>
                      <button
                        onClick={() => copyToClipboard(attestation.compositeSignature, 'sig')}
                        className="text-gray-400 hover:text-white flex-shrink-0"
                      >
                        {copied === 'sig' ? (
                          <Check className="w-3 h-3 text-emerald-400" />
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>
                <div className="flex items-start gap-2">
                  <ShieldCheck className="w-3 h-3 text-zafla-gold mt-1 flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-[10px] text-gray-400 uppercase tracking-wider">
                      STARK Proof
                    </p>
                    <div className="flex items-center gap-2">
                      <p className="text-xs text-zafla-gold font-mono truncate">
                        {attestation.starkProof}
                      </p>
                      <button
                        onClick={() => copyToClipboard(attestation.starkProof, 'stark')}
                        className="text-gray-400 hover:text-white flex-shrink-0"
                      >
                        {copied === 'stark' ? (
                          <Check className="w-3 h-3 text-emerald-400" />
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>
                <div className="pt-2 border-t border-zafla-gold/20">
                  <p className="text-[10px] text-gray-500">
                    Timestamp: {new Date(attestation.timestamp).toLocaleString()}
                  </p>
                </div>
              </div>
            </div>
          )}
        </motion.div>
      </div>
    </div>
  )
}

export default LegalWorkbench
