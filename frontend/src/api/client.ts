import axios from 'axios'

const BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export const api = axios.create({ baseURL: BASE })

// ── Companies
export const fetchCompanies = () =>
  api.get('/api/companies').then(r => r.data)

export const fetchCompanyYears = (companyId: string) =>
  api.get(`/api/companies/${companyId}/years`).then(r => r.data)

// ── Sessions
export const createSession = (userId = 'default', title?: string) =>
  api.post('/api/sessions', { user_id: userId, title }).then(r => r.data)

export const fetchSessions = (userId = 'default') =>
  api.get('/api/sessions', { params: { user_id: userId } }).then(r => r.data)

export const fetchSessionHistory = (sessionId: string) =>
  api.get(`/api/sessions/${sessionId}`).then(r => r.data)

// ── Ingest
export const ingestPDF = (formData: FormData) =>
  api.post('/api/ingest', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }).then(r => r.data)

export const fetchIngestStatus = (docId: string) =>
  api.get(`/api/ingest/status/${docId}`).then(r => r.data)

// ── Health
export const fetchHealth = () =>
  api.get('/health').then(r => r.data)

// ── Analytics
export const fetchCompanyKPIs = (companyId: string) =>
  api.get(`/api/companies/${companyId}/kpis`).then(r => r.data)

export const auditCompanyFramework = (companyId: string, year: number) =>
  api.get(`/api/companies/${companyId}/audit/${year}`).then(r => r.data)

// ── SSE streaming query helper
export function buildQuerySSEUrl(params: {
  question:        string
  company_id:      string
  peer_company_id?: string
  year_start?:     number
  year_end?:       number
  session_id?:     string
}): string {
  const url = new URL(`${BASE}/api/query/stream`)
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null) url.searchParams.set(k, String(v))
  })
  return url.toString()
}
