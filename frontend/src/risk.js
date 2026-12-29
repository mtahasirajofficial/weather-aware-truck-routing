// Risk levels match the backend's Risk enum (0..4).
export const LEVELS = [
  { name: 'Low', color: '#2e9d5b' },
  { name: 'Moderate', color: '#e3b505' },
  { name: 'High', color: '#ee7b21' },
  { name: 'Severe', color: '#d62f2f' },
  { name: 'No Travel', color: '#6a1b9a' },
]

export const NO_DATA_COLOR = '#9aa5ad'

export const levelColor = (lvl) => (lvl == null ? NO_DATA_COLOR : LEVELS[lvl].color)
export const levelName = (lvl) => (lvl == null ? 'No forecast' : LEVELS[lvl].name)

export function formatDuration(seconds) {
  const h = Math.floor(seconds / 3600)
  const m = Math.round((seconds % 3600) / 60)
  return h ? `${h} h ${m} min` : `${m} min`
}

export function formatTime(iso) {
  return new Date(iso).toLocaleString(undefined, {
    weekday: 'short', hour: 'numeric', minute: '2-digit',
  })
}
