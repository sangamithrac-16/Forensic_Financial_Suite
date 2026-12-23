import { useEffect, useState } from 'react'
import { fetchIngestStatus } from '../api/client'
import { CheckCircle, Loader } from 'lucide-react'

interface Step {
  key:   string
  label: string
  pct:   number
}

const STEPS: Step[] = [
  { key: 'ocr',   label: 'OCR & Text Extraction', pct: 30 },
  { key: 'chunk', label: 'Hierarchical Chunking',  pct: 55 },
  { key: 'index', label: 'Embedding & Indexing',   pct: 90 },
  { key: 'done',  label: 'Indexed in Qdrant',      pct: 100 },
]

interface Props {
  docId:      string
  onComplete: (chunkCount: number) => void
}

export default function PipelineProgress({ docId, onComplete }: Props) {
  const [currentPct, setCurrentPct] = useState(5)
  const [currentStep, setCurrentStep] = useState('ocr')
  const [done, setDone] = useState(false)

  useEffect(() => {
    let interval: ReturnType<typeof setInterval>

    const poll = async () => {
      try {
        const status = await fetchIngestStatus(docId)
        if (status.status === 'indexed') {
          setCurrentPct(100)
          setCurrentStep('done')
          setDone(true)
          onComplete(status.chunk_count ?? 0)
          clearInterval(interval)
        } else if (status.status === 'processing') {
          setCurrentPct(p => Math.min(p + 8, 88))
        } else if (status.status === 'failed') {
          clearInterval(interval)
        }
      } catch {}
    }

    interval = setInterval(poll, 2_000)
    return () => clearInterval(interval)
  }, [docId, onComplete])

  const activeStep = [...STEPS].reverse().find((s: Step) => currentPct >= s.pct - 30) ?? STEPS[0]

  return (
    <div className="space-y-3">
      {/* Progress bar */}
      <div className="h-1.5 bg-surface-600 rounded-full overflow-hidden">
        <div
          className="h-full bg-gradient-to-r from-brand-500 to-purple-500 rounded-full transition-all duration-700 ease-out"
          style={{ width: `${currentPct}%` }}
        />
      </div>

      {/* Step indicators */}
      <div className="flex items-center justify-between">
        {STEPS.map(step => {
          const isActive   = step.key === activeStep.key
          const isComplete = currentPct >= step.pct

          return (
            <div key={step.key} className="flex flex-col items-center gap-1">
              <div className={
                isComplete
                  ? 'w-5 h-5 rounded-full bg-emerald-500/20 border border-emerald-500/50 flex items-center justify-center'
                  : isActive
                    ? 'w-5 h-5 rounded-full bg-brand-500/20 border border-brand-500/50 flex items-center justify-center'
                    : 'w-5 h-5 rounded-full bg-surface-600 border border-white/10 flex items-center justify-center'
              }>
                {isComplete
                  ? <CheckCircle size={10} className="text-emerald-400" />
                  : isActive
                    ? <Loader size={10} className="text-brand-400 animate-spin" />
                    : <div className="w-1.5 h-1.5 rounded-full bg-slate-600" />
                }
              </div>
              <span className={`text-[9px] font-medium text-center leading-tight max-w-[60px]
                ${isComplete ? 'text-emerald-400' : isActive ? 'text-brand-300' : 'text-slate-600'}`}>
                {step.label}
              </span>
            </div>
          )
        })}
      </div>

      {done && (
        <p className="text-xs text-emerald-400 text-center">✓ Successfully indexed</p>
      )}
    </div>
  )
}
