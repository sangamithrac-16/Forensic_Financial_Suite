import { useState, useRef, useCallback, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Send, StopCircle, Zap, Clock, Database, BarChart2 } from 'lucide-react'
import { useFISStore, type Source } from '../store/useStore'
import { buildQuerySSEUrl } from '../api/client'
import CompanySelector from '../components/CompanySelector'
import YearRangeSlider from '../components/YearRangeSlider'
import CitationDrawer from '../components/CitationDrawer'
import clsx from 'clsx'
import {
  ResponsiveContainer, LineChart, Line, BarChart, Bar, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend
} from 'recharts'

const EXAMPLE_QUERIES = [
  'Trace the evolution of operating margins from 2019 to 2024',
  'Explain narrative shifts in R&D spending during the 2020 pandemic',
  'Identify the year the company shifted its primary business focus',
  'Compare revenue growth against industry benchmarks over 5 years',
]

const INTENT_BADGE: Record<string, string> = {
  temporal:         'badge-temporal',
  cross_entity:     'badge-peer',
  pivot_detection:  'badge-pivot',
  metric_extraction:'badge-general',
  general:          'badge-general',
}

// ---------------------------------------------------------------------------
// Fuzzy company resolver — maps natural language names → company_id
// ---------------------------------------------------------------------------
const COMPANY_ALIASES: Record<string, string> = {
  // Apple
  'apple': 'apple', 'apple inc': 'apple', 'apple inc.': 'apple', 'apple computer': 'apple',
  // Amazon
  'amazon': 'amazon', 'amazon.com': 'amazon', 'aws': 'amazon',
  // Microsoft
  'microsoft': 'microsoft', 'msft': 'microsoft',
  // Google / Alphabet treated as general fallback
  // Johnson
  'johnson': 'johnson', 'johnson & johnson': 'johnson', 'j&j': 'johnson', 'jnj': 'johnson',
  // Nike
  'nike': 'nike', 'nike inc': 'nike', 'nike inc.': 'nike',
  // Intel
  'intel': 'intel', 'intel corp': 'intel', 'intel corporation': 'intel',
  // 3M
  '3m': '3m', 'mmm': '3m', '3m company': '3m',
  // Pfizer
  'pfizer': 'pfizer', 'pfizer inc': 'pfizer',
  // Walmart
  'walmart': 'walmart', 'wal-mart': 'walmart', 'walmart inc': 'walmart',
  // Coca-Cola
  'coca-cola': 'cocacola', 'cocacola': 'cocacola', 'coke': 'cocacola', 'the coca-cola company': 'cocacola',
  // Pepsi
  'pepsi': 'pepsico', 'pepsico': 'pepsico', 'pepsi co': 'pepsico',
  // Adobe
  'adobe': 'adobe', 'adobe inc': 'adobe', 'adobe systems': 'adobe',
  // Oracle
  'oracle': 'oracle', 'oracle corp': 'oracle', 'oracle corporation': 'oracle',
  // Netflix
  'netflix': 'netflix', 'nflx': 'netflix',
  // Boeing
  'boeing': 'boeing', 'the boeing company': 'boeing',
  // Salesforce
  'salesforce': 'salesforce', 'salesforce.com': 'salesforce', 'crm': 'salesforce',
  // Lockheed Martin
  'lockheed martin': 'lockheedmartin', 'lockheedmartin': 'lockheedmartin', 'lmt': 'lockheedmartin',
  // Verizon
  'verizon': 'verizon', 'verizon communications': 'verizon',
  // CVS
  'cvs': 'cvshealth', 'cvs health': 'cvshealth', 'cvshealth': 'cvshealth',
  // Costco
  'costco': 'costco', 'costco wholesale': 'costco',
  // Procter & Gamble
  'p&g': 'pg', 'pg': 'pg', 'procter & gamble': 'pg', 'procter and gamble': 'pg',
  // eBay
  'ebay': 'ebay', 'ebay inc': 'ebay',
  // Others
  'paypal': 'paypal', 'activision': 'activisionblizzard', 'activision blizzard': 'activisionblizzard',
  'mgm': 'mgmresorts', 'mgm resorts': 'mgmresorts', 'best buy': 'bestbuy', 'bestbuy': 'bestbuy',
  'amd': 'amd', 'advanced micro devices': 'amd',
  'samsung': 'samsung', 'samsung electronics': 'samsung',
  'jpmorgan': 'jpmorgan', 'jp morgan': 'jpmorgan', 'jpmorgan chase': 'jpmorgan',
}

function resolveCompanyFromQuery(query: string, companies: { company_id: string; company_name: string }[]): string | null {
  const lower = query.toLowerCase()
  
  // 1. Check known aliases first (longest match wins)
  const aliasKeys = Object.keys(COMPANY_ALIASES).sort((a, b) => b.length - a.length)
  for (const alias of aliasKeys) {
    if (lower.includes(alias)) return COMPANY_ALIASES[alias]
  }
  
  // 2. Fuzzy-match against live company list from DB
  for (const c of companies) {
    const name = c.company_name.toLowerCase()
    const id = c.company_id.toLowerCase()
    if (lower.includes(name) || lower.includes(id)) return c.company_id
  }
  
  return null
}

export default function QueryEngine() {
  const {
    selectedCompany, peerCompany, yearRange, sessionId,
    companies, isStreaming, setIsStreaming, addToHistory,
  } = useFISStore()

  const [question, setQuestion]   = useState('')
  const [answer,   setAnswer]     = useState('')
  const [sources,  setSources]    = useState<Source[]>([])
  const [intent,   setIntent]     = useState<Record<string, unknown> | null>(null)
  const [latencyMs, setLatency]   = useState<number | null>(null)
  const [error,     setError]     = useState<string | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [activeSrc, setActiveSrc] = useState<Source | null>(null)
  const [detectedCompany, setDetectedCompany] = useState<string | null>(null)
  const [chartData, setChartData]             = useState<any | null>(null)


  const esRef    = useRef<EventSource | null>(null)
  const startRef = useRef<number>(0)
  const answerRef = useRef('')

  const stopStream = useCallback(() => {
    esRef.current?.close()
    setIsStreaming(false)
  }, [setIsStreaming])

  const handleQuery = useCallback(() => {
    if (!question.trim() || isStreaming) return

    // Auto-detect company from query text if none selected
    let companyId = selectedCompany?.company_id ?? null
    if (!companyId) {
      companyId = resolveCompanyFromQuery(question, companies)
      if (companyId) setDetectedCompany(companyId)
      else {
        setError('Could not detect a company name in your query. Please select one from the dropdown or mention a company name.')
        return
      }
    } else {
      setDetectedCompany(null)
    }

    // Reset state
    setAnswer('')
    answerRef.current = ''
    setSources([])
    setIntent(null)
    setLatency(null)
    setError(null)
    setChartData(null)
    setIsStreaming(true)
    startRef.current = Date.now()

    const url = buildQuerySSEUrl({
      question,
      company_id:      companyId,
      peer_company_id: peerCompany?.company_id,
      year_start:      yearRange[0],
      year_end:        yearRange[1],
      session_id:      sessionId ?? undefined,
    })

    const es = new EventSource(url)
    esRef.current = es

    es.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data)
        if (data.type === 'intent')   setIntent(data.intent)
        if (data.type === 'sources')  setSources(data.sources)
        if (data.type === 'chart_data') setChartData(data.chart)
        if (data.type === 'token') {
          answerRef.current += data.text
          setAnswer(answerRef.current)
        }
        if (data.type === 'done')  {
          es.close()
          setIsStreaming(false)
          const ms = Date.now() - startRef.current
          setLatency(ms)
          addToHistory({
            question, answer: answerRef.current,
            sources: [], intent: intent ?? {}, latency_ms: ms,
          })
        }
        if (data.type === 'error') {
          setError(data.message)
          es.close()
          setIsStreaming(false)
        }
      } catch (err) {
        console.error("Parse error:", err)
      }
    }

    es.onerror = (e) => {
      setError("The API connection was lost or failed to start. Check your internet or API keys.")
      es.close()
      setIsStreaming(false)
    }
  }, [question, selectedCompany, peerCompany, yearRange, sessionId, isStreaming, setIsStreaming, addToHistory, intent, companies])

  // Recursively extract plain text from React children (fixes [object Object])
  const extractText = (children: React.ReactNode): string => {
    if (typeof children === 'string') return children
    if (typeof children === 'number') return String(children)
    if (Array.isArray(children)) return children.map(extractText).join('')
    if (children && typeof children === 'object' && 'props' in (children as any))
      return extractText((children as any).props.children)
    return ''
  }

  // Clickable [Source N] citations in answer text
  const renderWithCitations = (text: string) => {
    const parts = text.split(/(\[Source \d+\])/g)
    return parts.map((part, i) => {
      const m = part.match(/\[Source (\d+)\]/)
      if (m) {
        const src = sources[parseInt(m[1]) - 1]
        return (
          <span
            key={i}
            className="citation-chip"
            onClick={() => { setActiveSrc(src); setDrawerOpen(true) }}
            title={src ? `${src.company} ${src.year} — Page ${src.page}` : ''}
          >
            {part}
          </span>
        )
      }
      return <span key={i}>{part}</span>
    })
  }

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* ── Header */}
      <div className="px-6 py-4 border-b border-white/5 bg-surface-800/30 backdrop-blur-sm flex items-center justify-between shrink-0">
        <div>
          <h2 className="text-base font-semibold text-white">Query Engine</h2>
          <p className="text-xs text-slate-500">Ask anything across 10 years of annual reports</p>
        </div>
        {latencyMs && (
          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <Clock size={12} />
            <span>{(latencyMs / 1000).toFixed(1)}s</span>
          </div>
        )}
      </div>

      <div className="flex flex-1 overflow-hidden">
        {/* ── Left panel: controls + answer */}
        <div className="flex-1 flex flex-col overflow-hidden">
          {/* Controls */}
          <div className="p-5 border-b border-white/5 space-y-4 shrink-0">
            <div className="grid grid-cols-2 gap-3">
              <CompanySelector label="Primary Company" isPeer={false} />
              <CompanySelector label="Peer Company (optional)" isPeer={true} />
            </div>
            <YearRangeSlider />

            {/* Query input */}
            <div className="flex gap-2">
              <input
                id="query-input"
                className="input-dark flex-1 text-sm"
                placeholder="e.g. Trace operating margins from 2019 to 2024..."
                value={question}
                onChange={e => setQuestion(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && !e.shiftKey && handleQuery()}
                disabled={isStreaming}
              />
              <button
                id="query-submit-btn"
                className={clsx('btn-primary flex items-center gap-2 shrink-0',
                  isStreaming && 'bg-red-600 hover:bg-red-700 shadow-red-600/20')}
                onClick={isStreaming ? stopStream : handleQuery}
                disabled={!question.trim() && !isStreaming}
              >
                {isStreaming
                  ? <><StopCircle size={15} />Stop</>
                  : <><Send size={15} />Analyze</>}
              </button>
            </div>

            {/* Example queries */}
            {!answer && (
              <div className="flex flex-wrap gap-2">
                {EXAMPLE_QUERIES.map(q => (
                  <button
                    key={q}
                    className="text-xs text-slate-500 hover:text-brand-300 border border-white/5 hover:border-brand-500/30 px-2.5 py-1 rounded-lg transition-all duration-150 bg-surface-700/30 hover:bg-brand-500/10"
                    onClick={() => setQuestion(q)}
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Answer area */}
          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {/* Error Alert */}
            {error && (
              <div className="bg-red-500/10 border border-red-500/20 rounded-xl p-4 flex items-start gap-3 animate-shake">
                <StopCircle size={18} className="text-red-500 shrink-0 mt-0.5" />
                <div className="flex-1">
                  <p className="text-sm font-semibold text-red-200">AI Synthesis Failed</p>
                  <p className="text-xs text-red-400/80 mt-1 leading-relaxed">
                    {error.includes('429') 
                      ? "You've exceeded your Gemini API quota. Please check your plan limits at ai.google.dev." 
                      : error}
                  </p>
                </div>
                <button 
                  className="text-red-400 hover:text-red-200 transition-colors"
                  onClick={() => setError(null)}
                >
                  <Send size={14} className="rotate-45" />
                </button>
              </div>
            )}

            {/* Intent badges */}
            {intent && (
              <div className="flex flex-wrap gap-2 animate-fade-in">
                <span className={INTENT_BADGE[intent.intent_type as string] ?? 'badge-general'}>
                  <Zap size={10} className="inline mr-1" />
                  {String(intent.intent_type).replace('_', ' ')}
                </span>
                {(intent.year_range as number[] | null) && (
                  <span className="badge-general">
                    {(intent.year_range as number[])[0]}–{(intent.year_range as number[])[1]}
                  </span>
                )}
                {(intent.metrics as string[] | undefined)?.map(m => (
                  <span key={m} className="badge-general">{m}</span>
                ))}
              </div>
            )}

            {/* Streaming answer */}
            {answer && (
              <div className="glass p-5 animate-slide-up space-y-5">
                <div className="answer-prose">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      p: ({ children }) => (
                        <p className="mb-3">{renderWithCitations(extractText(children))}</p>
                      ),
                      strong: ({ children }) => (
                        <strong className="text-white font-semibold">{children}</strong>
                      ),
                      li: ({ children }) => (
                        <li className="mb-1">{renderWithCitations(extractText(children))}</li>
                      ),
                    }}
                  >
                    {answer}
                  </ReactMarkdown>
                  {isStreaming && (
                    <span className="inline-block w-0.5 h-4 bg-brand-400 cursor-blink ml-0.5 align-middle rounded-full" />
                  )}
                </div>

                {/* ── Conditional Chart — only rendered when AI detects quantitative data */}
                {chartData && !isStreaming && (
                  <div className="border-t border-white/5 pt-5">
                    <div className="flex items-center gap-2 mb-3">
                      <BarChart2 size={14} className="text-brand-400" />
                      <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">{chartData.title}</span>
                      <span className="text-[10px] text-slate-600 ml-auto">{chartData.y_label}</span>
                    </div>
                    <div className="h-[220px]">
                      <ResponsiveContainer width="100%" height="100%">
                        {chartData.chart_type === 'line' ? (
                          <LineChart margin={{ top: 5, right: 10, left: 0, bottom: 5 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" vertical={false} />
                            <XAxis dataKey="x" type="category" allowDuplicatedCategory={false}
                              tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                            <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false}
                              tickFormatter={(v) => v >= 1000 ? `${(v/1000).toFixed(0)}K` : v} />
                            <Tooltip
                              contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #ffffff15', borderRadius: '10px', fontSize: '12px', color: '#f1f5f9' }}
                              itemStyle={{ color: '#e2e8f0' }}
                            />
                            <Legend wrapperStyle={{ fontSize: '11px', color: '#94a3b8' }} />
                            {chartData.series.map((s: any, i: number) => {
                              const COLORS = ['#3b82f6','#10b981','#f59e0b','#ef4444','#a855f7']
                              return (
                                <Line key={s.name} data={s.data} type="monotone"
                                  dataKey="y" name={s.name}
                                  stroke={COLORS[i % COLORS.length]} strokeWidth={2.5}
                                  dot={{ r: 3 }} connectNulls />
                              )
                            })}
                          </LineChart>
                        ) : (
                          <BarChart
                            data={chartData.series[0]?.data || []}
                            margin={{ top: 5, right: 10, left: 0, bottom: 5 }}
                          >
                            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" vertical={false} />
                            <XAxis dataKey="x" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                            <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                            <Tooltip
                              contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #ffffff15', borderRadius: '10px', fontSize: '12px', color: '#f1f5f9' }}
                              itemStyle={{ color: '#e2e8f0' }}
                            />
                            <Legend wrapperStyle={{ fontSize: '11px', color: '#94a3b8' }} />
                            {chartData.series.map((s: any, i: number) => {
                              const COLORS = ['#3b82f6','#10b981','#f59e0b','#ef4444','#a855f7']
                              return (
                                <Bar key={s.name} data={s.data} dataKey="y" name={s.name}
                                  fill={COLORS[i % COLORS.length]} radius={[4,4,0,0]} maxBarSize={40} />
                              )
                            })}
                          </BarChart>
                        )}
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Empty state */}
            {!answer && !isStreaming && (
              <div className="flex flex-col items-center justify-center h-full text-center py-20 animate-fade-in">
                <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-brand-500/20 to-purple-500/20 border border-white/5 flex items-center justify-center mb-4">
                  <Database size={28} className="text-brand-400" />
                </div>
                <p className="text-slate-400 text-sm font-medium">Ask a question about any company</p>
                <p className="text-slate-600 text-xs mt-1">Mention "Apple", "Johnson & Johnson", "Nike" etc. — or select from the dropdown</p>
                {detectedCompany && (
                  <p className="text-brand-400 text-xs mt-2 bg-brand-500/10 px-3 py-1 rounded-full">🔍 Auto-detected: {detectedCompany}</p>
                )}
              </div>
            )}
          </div>
        </div>

        {/* ── Right panel: sources */}
        {sources.length > 0 && (
          <div className="w-72 shrink-0 border-l border-white/5 overflow-y-auto p-4 space-y-2 animate-fade-in">
            <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3 flex items-center gap-2">
              <Database size={12} />
              Sources ({sources.length})
            </div>
            {sources.map(src => (
              <button
                key={src.index}
                className="w-full text-left glass p-3 hover:bg-surface-700/60 transition-all duration-150 group"
                onClick={() => { setActiveSrc(src); setDrawerOpen(true) }}
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="text-xs font-mono text-brand-400">[{src.index}]</span>
                  <span className="text-[10px] text-slate-500 ml-auto">{(src.score * 100).toFixed(0)}%</span>
                </div>
                <p className="text-xs font-medium text-slate-300 mt-1 truncate">{src.company}</p>
                <div className="flex items-center gap-1.5 mt-1">
                  <span className="text-[10px] text-slate-500">{src.year}</span>
                  <span className="text-slate-700">·</span>
                  <span className="text-[10px] text-slate-500 capitalize">{src.section?.replace('_', ' ')}</span>
                  {src.page && <>
                    <span className="text-slate-700">·</span>
                    <span className="text-[10px] text-slate-500">p.{src.page}</span>
                  </>}
                </div>
                <p className="text-[10px] text-slate-600 mt-1.5 line-clamp-2 leading-relaxed">
                  {src.text_preview}
                </p>
              </button>
            ))}
          </div>
        )}
      </div>

      <CitationDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        sources={sources}
        activeCitation={activeSrc}
        onSelectCitation={setActiveSrc}
      />
    </div>
  )
}
