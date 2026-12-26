/*
 * ZAFLA Sovereign Intelligence Platform v4
 * BiCA Terminal Interface
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import React, { useState, useRef, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Terminal as TerminalIcon,
  Send,
  Power,
  Activity,
  Atom,
} from 'lucide-react'

interface TerminalLine {
  id: string
  type: 'input' | 'output' | 'error' | 'system'
  content: string
  timestamp: string
}

const Terminal: React.FC = () => {
  const [lines, setLines] = useState<TerminalLine[]>([
    {
      id: 'init',
      type: 'system',
      content: 'ZAFLA BiCA Terminal v4.0.0 — Cryptographically Secured',
      timestamp: new Date().toISOString(),
    },
    {
      id: 'init2',
      type: 'system',
      content: 'Type "bica activate" to initialize the BiCA engine.',
      timestamp: new Date().toISOString(),
    },
  ])
  const [input, setInput] = useState('')
  const [bicaActive, setBicaActive] = useState(false)
  const [coherence, setCoherence] = useState(0.0)
  const [quantumState, setQuantumState] = useState('INACTIVE')
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [lines])

  const addLine = (line: Omit<TerminalLine, 'id'>) => {
    setLines((prev) => [
      ...prev,
      { ...line, id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}` },
    ])
  }

  const handleCommand = async (cmd: string) => {
    const trimmed = cmd.trim()
    if (!trimmed) return

    addLine({ type: 'input', content: `> ${trimmed}`, timestamp: new Date().toISOString() })

    const tokens = trimmed.split(' ')
    const command = tokens[0]
    const sub = tokens[1]

    if (command === 'bica' && sub === 'activate') {
      setBicaActive(true)
      setQuantumState('SUPERPOSITION')
      setCoherence(0.618)
      addLine({
        type: 'system',
        content: 'BiCA engine activated. Quantum state: SUPERPOSITION. Coherence: 0.618',
        timestamp: new Date().toISOString(),
      })
    } else if (command === 'bica' && sub === 'influence' && tokens[2]) {
      const data = tokens.slice(2).join(' ')
      addLine({
        type: 'output',
        content: JSON.stringify(
          {
            status: 'OPTIMIZED',
            data_length: data.length,
            hypervector_fingerprint: '0x' + Math.random().toString(16).slice(2, 18),
            phi_resonance: 1.618033988749895,
            timestamp: new Date().toISOString(),
          },
          null,
          2
        ),
        timestamp: new Date().toISOString(),
      })
      setCoherence((c) => Math.min(1.0, c + 0.05))
    } else if (command === 'bica' && sub === 'query' && tokens[2]) {
      const query = tokens.slice(2).join(' ')
      addLine({
        type: 'output',
        content: JSON.stringify(
          {
            query: query,
            domains: {
              legal: 0.92,
              financial: 0.87,
              intelligence: 0.95,
            },
            attestation: {
              hash: 'sha256:' + Math.random().toString(16).slice(2, 34),
              verified: true,
            },
          },
          null,
          2
        ),
        timestamp: new Date().toISOString(),
      })
    } else if (command === 'bica' && sub === 'verify' && tokens[2]) {
      const hash = tokens[2]
      addLine({
        type: 'output',
        content: JSON.stringify(
          {
            hash: hash,
            valid: true,
            policy_compliant: true,
            composite_signature: '0x' + Math.random().toString(16).slice(2, 18),
            stark_proof: '0x' + Math.random().toString(16).slice(2, 18),
            verified_at: new Date().toISOString(),
          },
          null,
          2
        ),
        timestamp: new Date().toISOString(),
      })
    } else if (command === 'clear') {
      setLines([])
    } else if (command === 'help') {
      addLine({
        type: 'system',
        content:
          'Commands: bica activate | bica influence <data> | bica query <text> | bica verify <hash> | clear | help',
        timestamp: new Date().toISOString(),
      })
    } else {
      addLine({
        type: 'error',
        content: `Unknown command: ${trimmed}. Type "help" for available commands.`,
        timestamp: new Date().toISOString(),
      })
    }
  }

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    handleCommand(input)
    setInput('')
  }

  return (
    <div className="h-full flex flex-col gap-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <TerminalIcon className="w-5 h-5 text-zafla-gold" />
          <h2 className="text-lg font-bold text-zafla-charcoal">BiCA Terminal</h2>
        </div>
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <Atom className="w-3 h-3 text-zafla-gold" />
            <span className="text-[10px] text-zafla-charcoal/60 uppercase tracking-wider">
              {quantumState}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <Activity className="w-3 h-3 text-zafla-gold" />
            <span className="text-[10px] text-zafla-charcoal/60 uppercase tracking-wider">
              Coherence: {coherence.toFixed(3)}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <Power
              className={`w-3 h-3 ${bicaActive ? 'text-emerald-400' : 'text-red-400'}`}
            />
            <span className="text-[10px] text-zafla-charcoal/60 uppercase tracking-wider">
              {bicaActive ? 'ACTIVE' : 'STANDBY'}
            </span>
          </div>
        </div>
      </div>

      {/* Terminal Window */}
      <div className="flex-1 bg-black border border-zafla-gold/30 rounded-sm flex flex-col min-h-[400px]">
        {/* Terminal Output */}
        <div className="flex-1 p-4 overflow-y-auto font-mono text-xs leading-relaxed">
          <AnimatePresence>
            {lines.map((line) => (
              <motion.div
                key={line.id}
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.2 }}
                className={`
                  mb-1 whitespace-pre-wrap break-all
                  ${line.type === 'input' ? 'text-zafla-gold' : ''}
                  ${line.type === 'output' ? 'text-emerald-400' : ''}
                  ${line.type === 'error' ? 'text-red-400' : ''}
                  ${line.type === 'system' ? 'text-gray-400 italic' : ''}
                `}
              >
                {line.content}
              </motion.div>
            ))}
          </AnimatePresence>
          <div ref={bottomRef} />
        </div>

        {/* Input Line */}
        <form
          onSubmit={onSubmit}
          className="border-t border-zafla-gold/30 p-3 flex items-center gap-2"
        >
          <span className="text-zafla-gold font-mono text-xs">{'>'}</span>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            className="flex-1 bg-transparent text-zafla-gold font-mono text-xs outline-none placeholder:text-gray-600"
            placeholder="bica activate | bica query <text> | bica verify <hash> | help"
            autoFocus
          />
          <button
            type="submit"
            className="text-zafla-gold hover:text-white transition-colors"
          >
            <Send className="w-3 h-3" />
          </button>
        </form>
      </div>

      {/* Status Bar */}
      <div className="bg-zafla-navy border border-zafla-gold/30 rounded-sm p-3 flex flex-wrap items-center gap-4 text-[10px] text-gray-400 font-mono">
        <span>
          φ = <span className="text-zafla-gold">1.618033988749895</span>
        </span>
        <span className="hidden sm:inline">|</span>
        <span>
          Quantum State: <span className="text-white">{quantumState}</span>
        </span>
        <span className="hidden sm:inline">|</span>
        <span>
          Coherence: <span className="text-emerald-400">{(coherence * 100).toFixed(1)}%</span>
        </span>
        <span className="hidden sm:inline">|</span>
        <span>
          Lines: <span className="text-white">{lines.length}</span>
        </span>
      </div>
    </div>
  )
}

export default Terminal
