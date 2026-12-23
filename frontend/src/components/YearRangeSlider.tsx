import { useFISStore } from '../store/useStore'
import { Calendar } from 'lucide-react'

const MIN_YEAR = 2010
const MAX_YEAR = 2025

export default function YearRangeSlider() {
  const { yearRange, setYearRange } = useFISStore()
  const [start, end] = yearRange

  const getPercent = (value: number) => {
    return ((value - MIN_YEAR) / (MAX_YEAR - MIN_YEAR)) * 100
  }

  const years = Array.from({ length: MAX_YEAR - MIN_YEAR + 1 }, (_, i) => MIN_YEAR + i)

  return (
    <div className="space-y-4 pt-2">
      <div className="flex items-center justify-between gap-4">
        <label className="text-[11px] text-slate-500 font-medium flex items-center gap-1.5 shrink-0">
          <Calendar size={11} />
          Year Range
        </label>
        <div className="flex items-center gap-2">
          {/* Start Year Box */}
          <select
            className="bg-surface-700 border border-white/10 rounded-lg px-2 py-1 text-[11px] font-mono font-bold text-brand-400 focus:outline-none focus:border-brand-500/50 cursor-pointer"
            value={start}
            onChange={(e) => {
              const v = parseInt(e.target.value)
              setYearRange([v, Math.max(v, end)])
            }}
          >
            {years.map(y => <option key={y} value={y}>{y}</option>)}
          </select>

          <span className="text-slate-600 text-[10px]">to</span>

          {/* End Year Box */}
          <select
            className="bg-surface-700 border border-white/10 rounded-lg px-2 py-1 text-[11px] font-mono font-bold text-brand-400 focus:outline-none focus:border-brand-500/50 cursor-pointer"
            value={end}
            onChange={(e) => {
              const v = parseInt(e.target.value)
              setYearRange([Math.min(v, start), v])
            }}
          >
            {years.map(y => <option key={y} value={y}>{y}</option>)}
          </select>
        </div>
      </div>

      <div className="range-slider-container px-1">
        <div className="range-slider-track" />
        <div
          className="range-slider-highlight"
          style={{
            left: `${getPercent(start)}%`,
            width: `${getPercent(end) - getPercent(start)}%`,
          }}
        />

        <input
          type="range"
          min={MIN_YEAR}
          max={MAX_YEAR}
          value={start}
          onChange={(e) => {
            const v = Math.min(parseInt(e.target.value), end)
            setYearRange([v, end])
          }}
          className="range-slider-input"
        />

        <input
          type="range"
          min={MIN_YEAR}
          max={MAX_YEAR}
          value={end}
          onChange={(e) => {
            const v = Math.max(parseInt(e.target.value), start)
            setYearRange([start, v])
          }}
          className="range-slider-input"
        />
      </div>

      <div className="flex justify-between px-1">
        {[2010, 2013, 2016, 2019, 2022, 2025].map((y) => (
          <span key={y} className="text-[9px] text-slate-600 font-mono">
            {y}
          </span>
        ))}
      </div>
    </div>
  )
}
