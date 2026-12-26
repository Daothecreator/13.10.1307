/*
 * ZAFLA Sovereign Intelligence Platform v4
 * Zustand Global State Store
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import { create } from 'zustand'

// ─── Types ──────────────────────────────────────────────────────

export interface User {
  protocol: string
  role: 'operative' | 'commander' | 'omega'
  token: string
}

export interface BICAState {
  activated: boolean
  quantumState: string
  coherence: number
}

export interface LegalAct {
  id: string
  actType: 'indictment' | 'arrest_warrant' | 'declaratory_judgment'
  subjectEntity: string
  jurisdiction: string
  status: 'draft' | 'attested' | 'sealed' | 'delivered'
  generatedAt: string
  attestationId?: string
  contentHash: string
}

export interface IntelRecord {
  id: string
  source: string
  dataCategory: string
  collectedAt: string
  attestationId?: string
  hypervectorFingerprint?: string
}

export interface AuditEntry {
  id: string
  action: string
  actor: string
  targetType: string
  targetId: string
  timestamp: string
  entryHash: string
}

interface ZAFLAStore {
  user: User
  bicaState: BICAState
  legalActs: LegalAct[]
  intelligence: IntelRecord[]
  auditLog: AuditEntry[]

  login: (user: User) => void
  logout: () => void
  addIntel: (record: IntelRecord) => void
  addLegalAct: (act: LegalAct) => void
  updateBicaState: (state: Partial<BICAState>) => void
}

// ─── Store ────────────────────────────────────────────────────────

export const useZAFLAStore = create<ZAFLAStore>((set) => ({
  user: {
    protocol: '',
    role: 'operative',
    token: '',
  },
  bicaState: {
    activated: false,
    quantumState: 'INACTIVE',
    coherence: 0,
  },
  legalActs: [],
  intelligence: [],
  auditLog: [],

  login: (user) => set({ user }),

  logout: () =>
    set({
      user: { protocol: '', role: 'operative', token: '' },
      bicaState: { activated: false, quantumState: 'INACTIVE', coherence: 0 },
    }),

  addIntel: (record) =>
    set((state) => ({
      intelligence: [record, ...state.intelligence],
    })),

  addLegalAct: (act) =>
    set((state) => ({
      legalActs: [act, ...state.legalActs],
    })),

  updateBicaState: (partial) =>
    set((state) => ({
      bicaState: { ...state.bicaState, ...partial },
    })),
}))
