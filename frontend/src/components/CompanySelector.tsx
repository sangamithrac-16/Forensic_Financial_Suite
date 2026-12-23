import { useFISStore, type Company } from '../store/useStore'
import { ChevronDown, Building2 } from 'lucide-react'
import { useState, useRef, useEffect } from 'react'
import clsx from 'clsx'

interface Props {
  label: string
  isPeer: boolean
}

export default function CompanySelector({ label, isPeer }: Props) {
  const { companies, selectedCompany, peerCompany, setSelectedCompany, setPeerCompany, setYearRange } = useFISStore()
  const selected = isPeer ? peerCompany : selectedCompany
  const setSelected = isPeer ? setPeerCompany : setSelectedCompany

  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const filtered = companies.filter(c =>
    c.company_name.toLowerCase().includes(search.toLowerCase()) ||
    c.company_id.toLowerCase().includes(search.toLowerCase())
  )

  return (
    <div className="relative" ref={ref}>
      <label className="text-[11px] text-slate-500 font-medium mb-1 block">{label}</label>
      <button
        id={isPeer ? 'peer-company-selector' : 'primary-company-selector'}
        className={clsx(
          'w-full flex items-center gap-2 px-3 py-2.5 rounded-xl text-sm transition-all duration-150 border',
          open
            ? 'border-brand-500/50 bg-surface-600'
            : 'border-white/10 bg-surface-700 hover:border-white/20',
        )}
        onClick={() => setOpen(o => !o)}
      >
        <Building2 size={14} className="text-slate-500 shrink-0" />
        <span className={clsx('flex-1 text-left truncate', selected ? 'text-slate-200' : 'text-slate-500')}>
          {selected ? selected.company_name : (isPeer ? 'None (single company)' : 'Auto-detect from query')}
        </span>
        <ChevronDown size={14} className={clsx('text-slate-500 transition-transform', open && 'rotate-180')} />
      </button>

      {open && (
        <div className="absolute top-full mt-1 left-0 right-0 z-50 glass border border-white/10 rounded-xl overflow-hidden shadow-2xl">
          <div className="p-2 border-b border-white/5">
            <input
              className="w-full bg-surface-600 border border-white/5 rounded-lg px-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none"
              placeholder="Search companies…"
              value={search}
              onChange={e => setSearch(e.target.value)}
              autoFocus
            />
          </div>

          <div className="max-h-52 overflow-y-auto py-1">
            {/* Both primary and peer get a None/clear option */}
            <button
              className="w-full text-left px-3 py-2 text-xs text-slate-500 hover:bg-surface-700 transition-colors"
              onClick={() => { setSelected(null); setOpen(false) }}
            >
              {isPeer ? 'None (single company)' : 'None (auto-detect from query)'}
            </button>
            {filtered.length === 0 && (
              <p className="text-xs text-slate-600 text-center py-4">No companies indexed yet</p>
            )}
            {filtered.map(c => (
              <button
                key={c.company_id}
                className={clsx(
                  'w-full text-left px-3 py-2.5 transition-colors',
                  selected?.company_id === c.company_id
                    ? 'bg-brand-500/20 text-brand-300'
                    : 'text-slate-300 hover:bg-surface-700',
                )}
                onClick={() => { setSelected(c); setOpen(false); setSearch('') }}
              >
                <p className="text-xs font-medium">{c.company_name}</p>
                <p className="text-[10px] text-slate-500 mt-0.5">{c.year_min}–{c.year_max} · {c.doc_count} reports</p>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
