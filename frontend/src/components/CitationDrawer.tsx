import { type Source } from '../store/useStore'
import { X, ExternalLink, FileText, Calendar, BookOpen, Hash, BarChart3 } from 'lucide-react'
import clsx from 'clsx'

interface Props {
  open:             boolean
  onClose:          () => void
  sources:          Source[]
  activeCitation:   Source | null
  onSelectCitation: (s: Source) => void
}

export default function CitationDrawer({ open, onClose, sources, activeCitation, onSelectCitation }: Props) {
  if (!open) return null

  const active = activeCitation ?? sources[0]

  return (
    <>
      {/* Backdrop */}
      <div className="fixed inset-0 bg-black/40 backdrop-blur-sm z-40" onClick={onClose} />

      {/* Drawer */}
      <div className="fixed inset-y-0 right-0 w-[480px] z-50 flex flex-col bg-surface-800 border-l border-white/5 shadow-2xl animate-slide-up">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-white/5 shrink-0">
          <div className="flex items-center gap-2">
            <FileText size={16} className="text-brand-400" />
            <h3 className="text-sm font-semibold text-white">Citation Sources</h3>
            <span className="text-xs text-slate-500">({sources.length})</span>
          </div>
          <button className="btn-ghost p-1.5 rounded-lg" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <div className="flex flex-1 overflow-hidden">
          {/* Source list */}
          <div className="w-48 shrink-0 border-r border-white/5 overflow-y-auto py-2">
            {sources.map(src => (
              <button
                key={src.index}
                className={clsx(
                  'w-full text-left px-3 py-2.5 transition-all duration-100',
                  active?.index === src.index
                    ? 'bg-brand-500/15 border-r-2 border-brand-400'
                    : 'hover:bg-surface-700 border-r-2 border-transparent',
                )}
                onClick={() => onSelectCitation(src)}
              >
                <div className="flex items-center gap-1.5">
                  <span className="text-xs font-mono text-brand-400">[{src.index}]</span>
                  <span className="text-[10px] text-slate-500">{(src.score * 100).toFixed(0)}%</span>
                </div>
                <p className="text-[11px] text-slate-300 font-medium mt-0.5 truncate">{src.company}</p>
                <p className="text-[10px] text-slate-500">{src.year}</p>
              </button>
            ))}
          </div>

          {/* Active source detail */}
          {active && (
            <div className="flex-1 overflow-y-auto p-5 space-y-4">
              {/* Metadata grid */}
              <div className="grid grid-cols-2 gap-3">
                <MetaCard icon={<BookOpen size={12} />} label="Company" value={active.company} />
                <MetaCard icon={<Calendar size={12} />} label="Fiscal Year" value={String(active.year ?? '—')} />
                <MetaCard icon={<Hash size={12} />} label="Section" value={(active.section ?? '—').replace('_', ' ')} />
                <MetaCard icon={<FileText size={12} />} label="Page" value={active.page ? `Page ${active.page}` : 'N/A'} />
                <MetaCard icon={<BarChart3 size={12} />} label="Relevance" value={`${(active.score * 100).toFixed(1)}%`} />
                {active.bbox && (
                  <MetaCard
                    icon={<ExternalLink size={12} />}
                    label="BBox"
                    value={active.bbox.map(n => Math.round(n)).join(', ')}
                  />
                )}
              </div>

              {/* Text excerpt */}
              <div>
                <p className="text-[11px] text-slate-500 font-medium uppercase tracking-wider mb-2">Source Text</p>
                <div className="bg-surface-700/60 border border-white/5 rounded-xl p-4">
                  <p className="text-xs text-slate-300 leading-relaxed font-mono whitespace-pre-wrap">
                    {active.text_preview}
                    {active.text_preview.length >= 200 && (
                      <span className="text-slate-600">…</span>
                    )}
                  </p>
                </div>
              </div>

              {/* Chunk metadata */}
              <div>
                <p className="text-[11px] text-slate-500 font-medium uppercase tracking-wider mb-2">Chunk ID</p>
                <p className="text-[10px] font-mono text-slate-600 break-all">{active.chunk_id}</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  )
}

function MetaCard({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="bg-surface-700/50 border border-white/5 rounded-xl p-3">
      <div className="flex items-center gap-1.5 text-slate-500 mb-1">
        {icon}
        <span className="text-[10px] font-medium uppercase tracking-wider">{label}</span>
      </div>
      <p className="text-xs text-slate-200 font-medium capitalize truncate">{value}</p>
    </div>
  )
}
