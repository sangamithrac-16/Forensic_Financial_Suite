import { useState, useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Upload, FileText, CheckCircle, XCircle, Loader, X } from 'lucide-react'
import { ingestPDF, fetchCompanies } from '../api/client'
import { useFISStore } from '../store/useStore'
import PipelineProgress from '../components/PipelineProgress'
import clsx from 'clsx'

interface IngestJob {
  file:        File
  companyId:   string
  companyName: string
  fiscalYear:  number
  docId?:      string
  taskId?:     string
  status:      'pending' | 'uploading' | 'processing' | 'indexed' | 'error' | 'duplicate'
  error?:      string
  chunkCount?: number
}

export default function UploadPage() {
  const queryClient = useQueryClient()
  const { companies } = useFISStore()

  const [jobs,        setJobs]        = useState<IngestJob[]>([])
  const [companyId,   setCompanyId]   = useState('')
  const [companyName, setCompanyName] = useState('')
  const [fiscalYear,  setFiscalYear]  = useState(new Date().getFullYear())

  const updateJob = (file: File, patch: Partial<IngestJob>) =>
    setJobs(prev => prev.map(j => j.file === file ? { ...j, ...patch } : j))

  const { mutateAsync: upload } = useMutation({
    mutationFn: (data: FormData) => ingestPDF(data),
  })

  const onDrop = useCallback(
    async (acceptedFiles: File[]) => {
      if (!companyId || !companyName || !fiscalYear) {
        alert('Please fill in Company ID, Company Name, and Fiscal Year before dropping files.')
        return
      }

      const newJobs: IngestJob[] = acceptedFiles.map(f => ({
        file: f, companyId, companyName, fiscalYear,
        status: 'pending',
      }))
      setJobs(prev => [...newJobs, ...prev])

      for (const job of newJobs) {
        updateJob(job.file, { status: 'uploading' })
        try {
          const fd = new FormData()
          fd.append('file',          job.file)
          fd.append('company_id',    job.companyId)
          fd.append('company_name',  job.companyName)
          fd.append('fiscal_year',   String(job.fiscalYear))

          const res = await upload(fd)
          if (res.status === 409 || res.detail?.includes('already indexed')) {
            updateJob(job.file, { status: 'duplicate', error: res.detail ?? 'Already indexed' })
          } else {
            updateJob(job.file, { status: 'processing', docId: res.doc_id, taskId: res.task_id })
            queryClient.invalidateQueries({ queryKey: ['companies'] })
          }
        } catch (err: any) {
          const msg = err?.response?.data?.detail ?? err?.message ?? 'Upload failed'
          if (err?.response?.status === 409) {
            updateJob(job.file, { status: 'duplicate', error: msg })
          } else {
            updateJob(job.file, { status: 'error', error: msg })
          }
        }
      }
    },
    [companyId, companyName, fiscalYear, upload, queryClient]
  )

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { 'application/pdf': ['.pdf'] },
    multiple: true,
  })

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Header */}
      <div className="px-6 py-4 border-b border-white/5 bg-surface-800/30 shrink-0">
        <h2 className="text-base font-semibold text-white">Upload Annual Reports</h2>
        <p className="text-xs text-slate-500">PDFs are auto-deduplicated by SHA-256 hash</p>
      </div>

      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {/* Metadata form */}
        <div className="glass p-5 space-y-4">
          <h3 className="text-sm font-semibold text-slate-300">Document Metadata</h3>
          <div className="grid grid-cols-3 gap-4">
            <div className="space-y-1.5">
              <label className="text-xs text-slate-400 font-medium">Company ID <span className="text-red-400">*</span></label>
              <input
                id="company-id-input"
                className="input-dark text-sm"
                placeholder="e.g. apple"
                value={companyId}
                onChange={e => setCompanyId(e.target.value.toLowerCase().replace(/\s+/g, '_'))}
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs text-slate-400 font-medium">Company Name <span className="text-red-400">*</span></label>
              <input
                id="company-name-input"
                className="input-dark text-sm"
                placeholder="e.g. Apple Inc."
                value={companyName}
                onChange={e => setCompanyName(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs text-slate-400 font-medium">Fiscal Year <span className="text-red-400">*</span></label>
              <input
                id="fiscal-year-input"
                type="number"
                className="input-dark text-sm"
                min={2000} max={2030}
                value={fiscalYear}
                onChange={e => setFiscalYear(parseInt(e.target.value))}
              />
            </div>
          </div>
        </div>

        {/* Drop zone */}
        <div
          {...getRootProps()}
          className={clsx(
            'border-2 border-dashed rounded-2xl p-12 text-center cursor-pointer transition-all duration-200',
            isDragActive
              ? 'border-brand-400 bg-brand-500/10'
              : 'border-white/10 hover:border-brand-500/40 hover:bg-surface-700/30',
          )}
        >
          <input {...getInputProps()} />
          <div className="flex flex-col items-center gap-3">
            <div className={clsx(
              'w-14 h-14 rounded-2xl flex items-center justify-center transition-all',
              isDragActive ? 'bg-brand-500/30' : 'bg-surface-700',
            )}>
              <Upload size={24} className={isDragActive ? 'text-brand-300' : 'text-slate-400'} />
            </div>
            <p className="text-slate-300 font-medium text-sm">
              {isDragActive ? 'Drop your PDFs here…' : 'Drag & drop PDF annual reports'}
            </p>
            <p className="text-slate-600 text-xs">or click to browse • multiple files supported</p>
          </div>
        </div>

        {/* Job list */}
        {jobs.length > 0 && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-400">Ingestion Queue</h3>
            {jobs.map((job, i) => (
              <div key={i} className="glass p-4 space-y-3">
                <div className="flex items-center gap-3">
                  <FileText size={16} className="text-slate-400 shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-slate-200 font-medium truncate">{job.file.name}</p>
                    <p className="text-xs text-slate-500">{job.companyName} · {job.fiscalYear}</p>
                  </div>
                  <StatusIcon status={job.status} />
                  <button
                    className="text-slate-600 hover:text-slate-300 transition-colors"
                    onClick={() => setJobs(prev => prev.filter((_, j) => j !== i))}
                  >
                    <X size={14} />
                  </button>
                </div>

                {job.status === 'duplicate' && (
                  <div className="text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
                    ⚠ Already indexed — {job.error}
                  </div>
                )}
                {job.status === 'error' && (
                  <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded-lg px-3 py-2">
                    ✕ {job.error}
                  </div>
                )}
                {(job.status === 'processing' || job.status === 'indexed') && job.docId && (
                  <PipelineProgress docId={job.docId} onComplete={(cc) => updateJob(job.file, { status: 'indexed', chunkCount: cc })} />
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

function StatusIcon({ status }: { status: IngestJob['status'] }) {
  if (status === 'uploading' || status === 'processing')
    return <Loader size={16} className="text-brand-400 animate-spin" />
  if (status === 'indexed')
    return <CheckCircle size={16} className="text-emerald-400" />
  if (status === 'error')
    return <XCircle size={16} className="text-red-400" />
  if (status === 'duplicate')
    return <XCircle size={16} className="text-amber-400" />
  return <div className="w-4 h-4 rounded-full border border-slate-600" />
}
