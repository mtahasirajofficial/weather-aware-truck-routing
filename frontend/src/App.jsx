import { useRef, useState } from 'react'
import PlanForm from './components/PlanForm'
import RouteList from './components/RouteList'
import TripMap from './components/TripMap'
import ForecastSlider from './components/ForecastSlider'
import { planTrip } from './api'
import { LEVELS, NO_DATA_COLOR } from './risk'

export default function App() {
  const [plan, setPlan] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [heatHour, setHeatHour] = useState(0)
  const [showHeat, setShowHeat] = useState(true)
  const inflight = useRef(null)

  const submit = async (body) => {
    inflight.current?.abort()
    const ctrl = new AbortController()
    inflight.current = ctrl
    setLoading(true)
    setError('')
    try {
      const data = await planTrip(body, ctrl.signal)
      setPlan(data)
      setSelectedId(data.routes.find((r) => r.recommended)?.id ?? 0)
      setHeatHour(0)
    } catch (e) {
      if (e.name !== 'AbortError') setError(e.message)
    } finally {
      if (inflight.current === ctrl) setLoading(false)
    }
  }

  return (
    <div className="app">
      <aside className="panel">
        <header>
          <h1>Weather-Aware Truck Routing</h1>
          <p>Compare three routes by forecast weather at the truck's arrival time, load weight and drive time.</p>
        </header>
        <PlanForm onSubmit={submit} loading={loading} />
        {error && <div className="error">{error}</div>}
        {loading && <div className="loading">Fetching routes and forecasts…</div>}
        {plan && <RouteList routes={plan.routes} selectedId={selectedId} onSelect={setSelectedId} />}
        <div className="legend">
          {LEVELS.map((l) => <span key={l.name}><i style={{ background: l.color }} />{l.name}</span>)}
          <span><i style={{ background: NO_DATA_COLOR }} />No forecast</span>
        </div>
      </aside>
      <main className="map-wrap">
        <TripMap plan={plan} selectedId={selectedId} onSelect={setSelectedId} heatHour={heatHour} showHeat={showHeat} />
        {plan && (
          <ForecastSlider hours={plan.heatmap.hours} value={heatHour} onChange={setHeatHour}
            showHeat={showHeat} onToggle={setShowHeat} />
        )}
      </main>
    </div>
  )
}
