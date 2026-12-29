const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')

export async function planTrip(body, signal) {
  const res = await fetch(`${API_URL}/api/plan/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    // DRF returns {field: [msg]} for validation errors, {detail} otherwise.
    const msg = data.detail || Object.entries(data).map(([k, v]) => `${k}: ${[].concat(v).join(' ')}`).join(' · ')
    throw new Error(msg || `Request failed (${res.status})`)
  }
  return data
}
