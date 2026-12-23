import { create } from 'zustand'

export interface Company {
  company_id:   string
  company_name: string
  year_min:     number
  year_max:     number
  doc_count:    number
}

export interface Source {
  index:       number
  company:     string
  company_id:  string
  year:        number
  section:     string
  page:        number | null
  bbox:        number[] | null
  chunk_id:    string
  score:       number
  text_preview: string
}

export interface QueryResult {
  question:    string
  answer:      string
  sources:     Source[]
  intent:      Record<string, unknown>
  latency_ms:  number
}

interface FISStore {
  // Company selection
  companies:       Company[]
  selectedCompany: Company | null
  peerCompany:     Company | null
  setCompanies:    (c: Company[]) => void
  setSelectedCompany: (c: Company | null) => void
  setPeerCompany:  (c: Company | null) => void

  // Year range
  yearRange: [number, number]
  setYearRange: (r: [number, number]) => void

  // Session
  sessionId: string | null
  setSessionId: (id: string | null) => void

  // Query history
  history: QueryResult[]
  addToHistory: (q: QueryResult) => void

  // Active query state
  isStreaming: boolean
  setIsStreaming: (v: boolean) => void

  // Sidebar
  sidebarOpen: boolean
  setSidebarOpen: (v: boolean) => void
}

export const useFISStore = create<FISStore>((set) => ({
  companies:          [],
  selectedCompany:    null,
  peerCompany:        null,
  setCompanies:       (companies) => set({ companies }),
  setSelectedCompany: (selectedCompany) => set({ selectedCompany }),
  setPeerCompany:     (peerCompany) => set({ peerCompany }),

  yearRange:    [2018, 2024],
  setYearRange: (yearRange) => set({ yearRange }),

  sessionId:    null,
  setSessionId: (sessionId) => set({ sessionId }),

  history:      [],
  addToHistory: (q) => set((s) => ({ history: [q, ...s.history].slice(0, 50) })),

  isStreaming:    false,
  setIsStreaming: (isStreaming) => set({ isStreaming }),

  sidebarOpen:    true,
  setSidebarOpen: (sidebarOpen) => set({ sidebarOpen }),
}))
