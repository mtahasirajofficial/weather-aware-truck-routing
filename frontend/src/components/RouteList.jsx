import { LEVELS, formatDuration, formatTime, levelColor, levelName } from '../risk'

function RiskBar({ milesByLevel, total }) {
  return (
    <div className="risk-bar" title="Miles by risk level">
      {LEVELS.map(({ name, color }) => {
        const mi = milesByLevel[name] || 0
        return mi > 0 ? <span key={name} style={{ width: `${(mi / total) * 100}%`, background: color }} /> : null
      })}
    </div>
  )
}

export default function RouteList({ routes, selectedId, onSelect }) {
  const sorted = [...routes].sort((a, b) => a.rank - b.rank)
  return (
    <div className="route-list">
      {sorted.map((r) => {
        const s = r.summary
        const m = s.miles_by_level
        return (
          <button key={r.id} className={`route-card ${selectedId === r.id ? 'selected' : ''}`} onClick={() => onSelect(r.id)}>
            <div className="route-head">
              <strong>{r.name}</strong>
              {r.recommended && <span className="badge">Recommended</span>}
              <span className="worst" style={{ color: levelColor(s.max_level) }}>Worst: {levelName(s.max_level)}</span>
            </div>
            <div className="route-stats">
              <span>{r.distance_mi} mi</span>
              <span>{formatDuration(r.duration_s)}</span>
              <span>Arrive {formatTime(r.arrival)}</span>
            </div>
            <RiskBar milesByLevel={m} total={r.distance_mi} />
            <div className="route-miles">
              {['No Travel', 'Severe', 'High'].map((n) => (
                <span key={n} className={m[n] > 0 ? 'hot' : ''}>{n}: {m[n]} mi</span>
              ))}
              <span>Avg risk {s.avg_risk.toFixed(2)}</span>
            </div>
            {r.recommended && r.reason && <p className="reason">{r.reason}</p>}
            {s.missing_forecast > 0 && <p className="note">{s.missing_forecast} checkpoint(s) beyond forecast range</p>}
          </button>
        )
      })}
    </div>
  )
}
