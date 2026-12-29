import { useEffect, useState } from 'react'
import { formatTime } from '../risk'

/** 0-48 h slider for the heatmap, with optional auto-play. */
export default function ForecastSlider({ hours, value, onChange, showHeat, onToggle }) {
  const [playing, setPlaying] = useState(false)
  const max = hours.length - 1

  useEffect(() => {
    if (!playing) return
    const t = setInterval(() => onChange((h) => (h >= max ? 0 : h + 1)), 400)
    return () => clearInterval(t)
  }, [playing, max, onChange])

  return (
    <div className="forecast">
      <label className="toggle">
        <input type="checkbox" checked={showHeat} onChange={(e) => onToggle(e.target.checked)} /> Weather heatmap
      </label>
      <button type="button" className="play" onClick={() => setPlaying(!playing)} disabled={!showHeat}
        aria-label={playing ? 'Pause' : 'Play'}>{playing ? '❚❚' : '▶'}</button>
      <input type="range" min="0" max={max} value={value} disabled={!showHeat}
        onChange={(e) => { setPlaying(false); onChange(Number(e.target.value)) }} />
      <span className="hour">+{value} h · {formatTime(hours[value])}</span>
    </div>
  )
}
