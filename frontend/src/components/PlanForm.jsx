import { useState } from 'react'

function defaultDeparture() {
  const d = new Date(Date.now() + 60 * 60 * 1000)
  d.setMinutes(0, 0, 0)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`
}

const EXAMPLES = [
  ['Denver, CO', 'Salt Lake City, UT'],
  ['Chicago, IL', 'Minneapolis, MN'],
  ['Dallas, TX', 'Oklahoma City, OK'],
]

export default function PlanForm({ onSubmit, loading }) {
  const [form, setForm] = useState({
    origin: 'Denver, CO',
    destination: 'Salt Lake City, UT',
    departure: defaultDeparture(),
    load_lb: 35000,
    interval_mi: 25,
  })
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = (e) => {
    e.preventDefault()
    onSubmit({
      ...form,
      departure: new Date(form.departure).toISOString(),
      load_lb: Number(form.load_lb),
      interval_mi: Number(form.interval_mi),
    })
  }

  return (
    <form className="plan-form" onSubmit={submit}>
      <label>Origin
        <input value={form.origin} onChange={set('origin')} required placeholder="City, State or lat,lon" />
      </label>
      <label>Destination
        <input value={form.destination} onChange={set('destination')} required placeholder="City, State or lat,lon" />
      </label>
      <div className="row">
        <label>Departure
          <input type="datetime-local" value={form.departure} onChange={set('departure')} required />
        </label>
        <label>Load (lb)
          <input type="number" min="0" max="200000" step="500" value={form.load_lb} onChange={set('load_lb')} required />
        </label>
      </div>
      <label>Weather checkpoint every
        <div className="segmented">
          {[10, 25, 50].map((mi) => (
            <button type="button" key={mi}
              className={Number(form.interval_mi) === mi ? 'active' : ''}
              onClick={() => setForm({ ...form, interval_mi: mi })}>{mi} mi</button>
          ))}
        </div>
      </label>
      <button className="primary" disabled={loading}>{loading ? 'Planning…' : 'Plan routes'}</button>
      <div className="examples">
        Try:{' '}
        {EXAMPLES.map(([o, d]) => (
          <button type="button" key={o} className="link"
            onClick={() => setForm({ ...form, origin: o, destination: d })}>{o.split(',')[0]} → {d.split(',')[0]}</button>
        ))}
      </div>
    </form>
  )
}
