import React, { useState, useMemo, useEffect } from 'react'
import { useQuery, useMutation } from '@tanstack/react-query'
import { 
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
  AreaChart, Area, BarChart, Bar, Cell, LabelList
} from 'recharts'
import { 
  TrendingUp, ShieldCheck, Calculator, AlertCircle, 
  ChevronRight, BarChart3, Globe, Zap, Database
} from 'lucide-react'
import { fetchCompanyKPIs, auditCompanyFramework } from '../api/client'
import { useFISStore } from '../store/useStore'
import clsx from 'clsx'

export default function FinancialDashboard() {
  const { companies } = useFISStore()
  const [selectedCompanyId, setSelectedCompanyId] = useState<string>('')
  const [auditYear, setAuditYear] = useState<number>(2023)

  // ── Data Fetching
  const { 
    data: kpiData, 
    isFetching: isLoadingKPIs, 
    refetch: triggerKPIFetch,
    isError
  } = useQuery({
    queryKey: ['kpis', selectedCompanyId],
    queryFn: () => fetchCompanyKPIs(selectedCompanyId),
    enabled: !!selectedCompanyId,
  })

  const {
    data: auditData,
    isPending: isLoadingAudit,
    mutate: runAudit
  } = useMutation({
    mutationFn: (args: { cid: string; year: number }) => auditCompanyFramework(args.cid, args.year),
  })

  // ── Chart Formatting
  // 1. Deduplicate companies list to prevent duplicate-key warnings
    const uniqueCompanies = useMemo(() => {
        if (!companies) return [];
        const map = new Map();
        companies.forEach(c => {
            if (c.company_id) {
                const normalizedId = c.company_id.trim().toLowerCase();
                if (!map.has(normalizedId)) {
                    map.set(normalizedId, { ...c, company_id: normalizedId });
                }
            }
        });
        return Array.from(map.values()).sort((a: any, b: any) => a.company_name.localeCompare(b.company_name));
    }, [companies]);

  const chartData = useMemo(() => {
      if (!kpiData?.kpis) return [];
      
      const dataByYear: any = {};
      kpiData.kpis.forEach((k: any) => {
          const yearNum = parseInt(k.year);
          if (!yearNum || isNaN(yearNum)) return; // Skip invalid entries
          
          if (!dataByYear[yearNum]) {
              dataByYear[yearNum] = { year: yearNum };
          }
          // Ensure value is a float
          const val = parseFloat(k.value);
          const key = k.key || k.metric.toLowerCase().replace(/ /g, '_').replace(/-/g, '_')
          dataByYear[yearNum][key] = isNaN(val) ? 0 : val;
      });
      
      return Object.values(dataByYear).sort((a: any, b: any) => a.year - b.year);
  }, [kpiData]);

  const selectedCompany = companies.find(c => c.company_id === selectedCompanyId)

  return (
    <div className="h-full flex flex-col bg-surface-950 text-slate-200 overflow-hidden">
      {/* ── Header */}
      <header className="px-8 py-6 border-b border-white/5 bg-surface-900/40 backdrop-blur-md shrink-0">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-2xl bg-brand-500/20 flex items-center justify-center text-brand-400 border border-brand-500/20">
              <BarChart3 size={24} />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-white uppercase tracking-tight">Automated Auditor</h1>
              <p className="text-xs text-slate-500 font-medium">L1 Financial Intelligence & Multi-Year Extraction</p>
            </div>
          </div>

          <div className="flex items-center gap-4">
                <select 
                    id="company-selector"
                    className="bg-slate-800 border border-slate-700 text-white text-sm rounded-lg focus:ring-blue-500 focus:border-blue-500 block w-64 p-2.5 mr-4"
                    value={selectedCompanyId}
                    onChange={(e) => setSelectedCompanyId(e.target.value)}
                >
                    <option value="">Select a company</option>
                    {uniqueCompanies.map((c: any) => (
                        <option key={c.company_id} value={c.company_id}>
                            {c.company_name}
                        </option>
                    ))}
                </select>
            
            <button
              onClick={() => triggerKPIFetch()}
              disabled={!selectedCompanyId || isLoadingKPIs}
              className="flex items-center gap-2 bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white px-5 py-2 rounded-xl text-sm font-medium transition-all shadow-lg shadow-brand-500/20"
            >
              <TrendingUp size={16} />
              {isLoadingKPIs ? 'Analyzing...' : 'Refresh Health Data'}
            </button>
          </div>
        </div>
      </header>

      {/* ── Dashboard Grid */}
      <div className="flex-1 overflow-y-auto p-8 space-y-8 custom-scrollbar pb-24">
        {!selectedCompanyId && (
          <div className="h-full flex flex-col items-center justify-center text-center opacity-50">
            <Database size={48} className="text-slate-700 mb-4" />
            <h2 className="text-xl font-medium">Select a company to generate the health dashboard</h2>
            <p className="max-w-md text-sm mt-2">The system will gather 10-year trends, calculate ratios, and map ESG disclosures across all indexed reports.</p>
          </div>
        )}

        {isLoadingKPIs && (
          <div className="space-y-6">
            <div className="h-64 animate-pulse bg-surface-800 rounded-3xl border border-white/5" />
            <div className="grid grid-cols-2 gap-6">
              <div className="h-48 animate-pulse bg-surface-800 rounded-3xl border border-white/5" />
              <div className="h-48 animate-pulse bg-surface-800 rounded-3xl border border-white/5" />
            </div>
          </div>
        )}

        {isError && (
          <div className="p-12 text-center bg-red-500/5 border border-red-500/20 rounded-3xl">
            <AlertCircle size={32} className="mx-auto text-red-400 mb-4" />
            <h3 className="text-lg font-bold text-white">Extraction Failed</h3>
            <p className="text-sm text-slate-400 mt-1">Check your API keys or ensure the financial tables are indexed correctly.</p>
          </div>
        )}

        {kpiData && !isLoadingKPIs && (
          <div className="space-y-8 animate-in fade-in slide-in-from-bottom-4 duration-700">
            {/* ── Main Growth Plot */}
            <div className="bg-surface-900/50 border border-white/5 p-6 rounded-3xl shadow-xl">
              <div className="flex items-start justify-between mb-8">
                <div>
                  <h3 className="text-lg font-bold text-white flex items-center gap-2">
                    <Zap size={18} className="text-yellow-400" />
                    Revenue & Net Income Growth
                  </h3>
                  <p className="text-xs text-slate-500 uppercase tracking-wider mt-1">Multi-year trend analysis (Millions USD)</p>
                </div>
              </div>
              
              <div className="h-[300px] w-full mt-4">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData}>
                    <defs>
                      <linearGradient id="colorRev" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3}/>
                        <stop offset="95%" stopColor="#3b82f6" stopOpacity={0}/>
                      </linearGradient>
                      <linearGradient id="colorInc" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#10b981" stopOpacity={0.3}/>
                        <stop offset="95%" stopColor="#10b981" stopOpacity={0}/>
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#ffffff05" vertical={false} />
                    <XAxis dataKey="year" axisLine={false} tickLine={false} tick={{fill: '#64748b', fontSize: 12}} dy={10} />
                    <YAxis axisLine={false} tickLine={false} tick={{fill: '#64748b', fontSize: 12}} />
                    <Tooltip 
                      contentStyle={{backgroundColor: '#0f172a', border: '1px solid #ffffff10', borderRadius: '12px'}}
                      itemStyle={{fontSize: '12px'}}
                    />
                    <Legend verticalAlign="top" align="right" iconType="circle" wrapperStyle={{paddingBottom: '20px', fontSize: '12px'}} />
                    <Area type="monotone" dataKey="total_revenue" name="Total Revenue" stroke="#3b82f6" strokeWidth={3} fillOpacity={1} fill="url(#colorRev)" />
                    <Area type="monotone" dataKey="net_income" name="Net Income" stroke="#10b981" strokeWidth={3} fillOpacity={1} fill="url(#colorInc)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
              {/* ── Debt to Equity */}
              <div className="bg-surface-900/50 border border-white/5 p-6 rounded-3xl shadow-xl">
                <h3 className="text-lg font-bold text-white flex items-center gap-2 mb-6">
                  <Calculator size={18} className="text-purple-400" />
                  Debt-to-Equity Ratio
                </h3>
                <div className="h-[240px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#ffffff05" vertical={false} />
                      <XAxis dataKey="year" axisLine={false} tickLine={false} tick={{fill: '#64748b', fontSize: 12}} dy={10} />
                      <YAxis axisLine={false} tickLine={false} tick={{fill: '#64748b', fontSize: 12}} />
                      <Tooltip 
                        contentStyle={{backgroundColor: '#0f172a', border: '1px solid #ffffff10', borderRadius: '12px'}}
                      />
                      <Line connectNulls={true} type="monotone" dataKey="debt_to_equity" name="D/E Ratio" stroke="#a855f7" strokeWidth={3} dot={{r: 4, fill: '#a855f7'}} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* ── ESG Auditor Section */}
              <div className="bg-brand-500/5 border border-brand-500/20 p-6 rounded-3xl shadow-xl">
                <div className="flex items-center justify-between mb-6">
                  <h3 className="text-lg font-bold text-white flex items-center gap-2">
                    <ShieldCheck size={18} className="text-brand-400" />
                    ESG Disclosure Auditor
                  </h3>
                  <div className="flex items-center gap-2">
                    <select 
                      value={auditYear}
                      onChange={(e) => setAuditYear(Number(e.target.value))}
                      className="bg-surface-800 border-white/5 rounded-lg px-2 py-1 text-xs outline-none"
                    >
                      {kpiData?.years_analyzed?.sort((a: any, b: any) => b - a).map((y: number) => (
                        <option key={y} value={y}>{y}</option>
                      ))}
                    </select>
                    <button
                      onClick={() => runAudit({ cid: selectedCompanyId, year: auditYear })}
                      className="text-xs bg-brand-500 text-white px-3 py-1.5 rounded-lg hover:bg-brand-600 disabled:opacity-50"
                      disabled={isLoadingAudit}
                    >
                      {isLoadingAudit ? 'Auditing...' : 'Run Mapping'}
                    </button>
                  </div>
                </div>

                <div className="space-y-3 max-h-[240px] overflow-y-auto pr-2 custom-scrollbar">
                  {auditData?.mappings?.map((m: any, idx: number) => (
                    <div key={idx} className="p-3 rounded-xl bg-surface-800/50 border border-white/5 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] font-bold text-brand-400 px-1.5 py-0.5 bg-brand-400/10 rounded tracking-wider">{m.standard_id}</span>
                        <span className="text-[10px] text-slate-500 uppercase tracking-tighter">{m.topic}</span>
                      </div>
                      <p className="text-xs text-slate-300 line-clamp-2 leading-relaxed">{m.disclosure}</p>
                      {m.data_point && <span className="inline-block text-[10px] text-emerald-400 font-bold mt-1 bg-emerald-400/10 px-1.5 rounded">Extracted: {m.data_point}</span>}
                    </div>
                  ))}
                  
                  {!auditData && !isLoadingAudit && (
                    <div className="text-center py-12 opacity-30">
                      <Globe size={32} className="mx-auto mb-2" />
                      <p className="text-xs italic tracking-wide">No audit data loaded for fiscal year {auditYear}</p>
                    </div>
                  )}

                  {isLoadingAudit && (
                    <div className="space-y-2">
                      <div className="h-14 animate-pulse bg-surface-800 rounded-xl" />
                      <div className="h-14 animate-pulse bg-surface-800 rounded-xl" />
                      <div className="h-14 animate-pulse bg-surface-800 rounded-xl" />
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* ── KPI Visual Charts Grid */}
            <div className="space-y-4">
              <div className="flex items-center gap-3">
                <div className="w-1 h-6 bg-brand-500 rounded-full" />
                <h3 className="text-sm font-bold text-white uppercase tracking-widest">Financial Metrics at a Glance</h3>
                <span className="text-xs text-slate-500">Each bar represents a fiscal year — hover for exact values</span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
                {[
                  { key: 'total_revenue',    label: 'Total Revenue',       color: '#3b82f6', unit: 'M USD' },
                  { key: 'net_income',       label: 'Net Income',          color: '#10b981', unit: 'M USD' },
                  { key: 'total_assets',     label: 'Total Assets',        color: '#f59e0b', unit: 'M USD' },
                  { key: 'total_liabilities',label: 'Total Liabilities',   color: '#ef4444', unit: 'M USD' },
                  { key: 'total_debt',       label: 'Total Debt',          color: '#f97316', unit: 'M USD' },
                  { key: 'total_equity',     label: 'Total Equity',        color: '#8b5cf6', unit: 'M USD' },
                ].map(({ key, label, color, unit }) => {
                  const metricData = chartData
                    .filter((d: any) => d[key] != null && d[key] !== 0)
                    .map((d: any) => ({ year: d.year, value: d[key] }));

                  if (metricData.length === 0) return null;

                  const maxVal = Math.max(...metricData.map((d: any) => d.value));

                  return (
                    <div key={key} className="bg-surface-900/50 border border-white/5 rounded-2xl p-5 hover:border-white/10 transition-all">
                      <div className="flex items-center gap-2 mb-4">
                        <div className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
                        <span className="text-sm font-semibold text-white">{label}</span>
                        <span className="text-[10px] text-slate-500 ml-auto uppercase">{unit}</span>
                      </div>
                      <div className="h-[180px]">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={metricData} margin={{ top: 24, right: 4, left: 4, bottom: 0 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff05" vertical={false} />
                            <XAxis dataKey="year" axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 11 }} />
                            <YAxis hide />
                            <Tooltip
                              contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #ffffff10', borderRadius: '10px', fontSize: '12px', color: '#f8fafc' }}
                              itemStyle={{ color: '#e2e8f0' }}
                              formatter={(val: any) => [`${Number(val).toLocaleString()} M`, label]}
                              labelFormatter={(l) => `Year: ${l}`}
                            />
                            <Bar dataKey="value" radius={[6, 6, 0, 0]} maxBarSize={40}>
                              {metricData.map((_: any, i: number) => (
                                <Cell key={i} fill={color} fillOpacity={0.7 + (i / metricData.length) * 0.3} />
                              ))}
                              <LabelList
                                dataKey="value"
                                position="top"
                                formatter={(val: any) => {
                                  if (val >= 1000) return `${(val / 1000).toFixed(1)}B`;
                                  return `${Math.round(val)}M`;
                                }}
                                style={{ fill: '#94a3b8', fontSize: '10px', fontWeight: 600 }}
                              />
                            </Bar>
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

          </div>
        )}
      </div>
    </div>
  )
}
