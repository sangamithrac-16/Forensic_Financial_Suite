import React, { useEffect } from 'react'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { LayoutDashboard, Upload, BookOpen, Cpu, BarChart3, ShieldAlert } from 'lucide-react'
import { fetchCompanies } from './api/client'
import { useFISStore } from './store/useStore'
import QueryEngine from './pages/QueryEngine'
import UploadPage from './pages/Upload'
import FinancialDashboard from './pages/FinancialDashboard'
import ForensicAuditor from './pages/ForensicAuditor'
import clsx from 'clsx'

export default function App() {
  const { setCompanies } = useFISStore()

  const { data: companies } = useQuery({
    queryKey: ['companies'],
    queryFn: fetchCompanies,
    refetchInterval: 15_000,
  })

  useEffect(() => {
    if (companies) setCompanies(companies)
  }, [companies, setCompanies])

  return (
    <BrowserRouter>
      <div className="flex h-screen overflow-hidden text-slate-200">
        {/* ── Sidebar */}
        <aside className="w-64 shrink-0 flex flex-col border-r border-white/5 bg-surface-900 shadow-2xl z-50">
          {/* Logo */}
          <div className="px-5 py-6 flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-brand-400 to-indigo-600 flex items-center justify-center shadow-lg shadow-brand-500/20">
              <Cpu size={18} className="text-white" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-white tracking-tight">FIS ENGINE 1</h1>
              <p className="text-[10px] text-slate-500 font-medium uppercase tracking-widest">Digital Auditor</p>
            </div>
          </div>

          {/* Nav */}
          <nav className="flex-1 px-3 py-4 space-y-1.5">
            <NavItem to="/"           icon={<LayoutDashboard size={17} />} label="Query Engine" />
            <NavItem to="/dashboard"   icon={<BarChart3 size={17} />}       label="Automated Auditor" />
            <NavItem to="/forensic"    icon={<ShieldAlert size={17} />}     label="Forensic Auditor" />
            <NavItem to="/upload"      icon={<Upload size={17} />}          label="Upload Reports" />
          </nav>

          {/* Status */}
          <div className="p-5 border-t border-white/5 bg-surface-950/50">
            <div className="flex items-center gap-2.5 text-xs text-slate-400">
              <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.5)] animate-pulse" />
              <span className="font-medium tracking-wide">{companies?.length ?? 0} Companies indexed</span>
            </div>
          </div>
        </aside>

        {/* ── Main content */}
        <main className="flex-1 overflow-hidden relative">
          <Routes>
            <Route path="/"           element={<QueryEngine />} />
            <Route path="/dashboard"   element={<FinancialDashboard />} />
            <Route path="/forensic"    element={<ForensicAuditor />} />
            <Route path="/upload"      element={<UploadPage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}

function NavItem({ to, icon, label }: { to: string; icon: React.ReactNode; label: string }) {
  return (
    <NavLink
      to={to}
      end
      className={({ isActive }) =>
        clsx(
          'flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm transition-all duration-150',
          isActive
            ? 'bg-brand-500/20 text-brand-300 font-medium'
            : 'text-slate-400 hover:text-slate-100 hover:bg-surface-700',
        )
      }
    >
      {icon}
      {label}
    </NavLink>
  )
}
