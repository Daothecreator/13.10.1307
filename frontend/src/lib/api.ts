/*
 * ZAFLA Sovereign Intelligence Platform v4
 * API Client Layer
 * Classification: SOVEREIGN — FULL LIABILITY
 */

import axios, { AxiosInstance, AxiosRequestConfig, AxiosError } from 'axios'

// ─── Axios Instance ─────────────────────────────────────────────

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const api: AxiosInstance = axios.create({
  baseURL: `${API_BASE_URL}/api/v1`,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// ─── Request Interceptor ────────────────────────────────────────

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('zafla_jwt')
  const attestation = localStorage.getItem('zafla_attestation')

  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  if (attestation) {
    config.headers['ZAFLA-Attestation'] = attestation
  }

  return config
})

// ─── Response Interceptor ─────────────────────────────────────

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('zafla_jwt')
      localStorage.removeItem('zafla_attestation')
      window.location.reload()
    }
    return Promise.reject(error)
  }
)

// ─── Type-safe API Methods ──────────────────────────────────────

interface BicaLoginBody {
  bica_protocol: string
  bica_nonce: string
  proof: string
}

interface BicaLoginResponse {
  access_token: string
  refresh_token: string
  role: 'operative' | 'commander' | 'omega'
}

interface InfluenceBody {
  data: string
  data_type: 'text' | 'audio' | 'image' | 'data'
}

interface KnowledgeQueryBody {
  query: string
}

interface CollectIntelBody {
  source: string
  params: Record<string, unknown>
}

interface GenerateLegalBody {
  act_type: string
  subject: string
  evidence_ids: string[]
  jurisdiction: string
}

export const authApi = {
  bicaLogin: (body: BicaLoginBody) =>
    api.post<BicaLoginResponse>('/auth/bica-login', body),
}

export const bicaApi = {
  activate: () => api.post('/bica/activate'),
  influence: (body: InfluenceBody) => api.post('/bica/influence', body),
  queryKnowledge: (body: KnowledgeQueryBody) =>
    api.post('/bica/query-knowledge', body),
  verify: (hash: string) => api.get(`/bica/verify/${hash}`),
}

export const intelApi = {
  collect: (body: CollectIntelBody) =>
    api.post<{ job_id: string; status: string }>('/intel/collect', body),
  status: (jobId: string) =>
    api.get<{ status: string; records: number; attestation_id: string }>(
      `/intel/status/${jobId}`
    ),
  archive: (params?: Record<string, string | number>) =>
    api.get<{ items: unknown[]; total: number }>('/intel/archive', {
      params,
    }),
}

export const legalApi = {
  generate: (body: GenerateLegalBody) =>
    api.post<{
      act_id: string
      status: string
      preview_url: string
    }>('/legal/generate', body),
  attest: (actId: string) =>
    api.post<{
      status: string
      composite_signature: string
      stark_proof: string
    }>(`/legal/attest/${actId}`),
  export: (actId: string, format: 'docx' | 'pdf' = 'docx') =>
    api.get<Blob>(`/legal/export/${actId}?format=${format}`, {
      responseType: 'blob',
    }),
}

export const notifyApi = {
  lark: (message: string, priority: 'urgent' | 'normal' = 'normal') =>
    api.post('/notify/lark', { message, priority }),
  canva: (templateType: string, data: Record<string, unknown>) =>
    api.post('/notify/canva', { template_type: templateType, data }),
}

export default api
