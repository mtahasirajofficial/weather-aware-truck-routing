import { useEffect, useMemo } from 'react'
import { CircleMarker, MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'
import L from 'leaflet'
import HeatLayer from './HeatLayer'
import { formatTime, levelColor, levelName } from '../risk'

const pin = (color) => L.divIcon({
  className: 'pin',
  html: `<span style="background:${color}"></span>`,
  iconSize: [18, 18],
  iconAnchor: [9, 9],
})
const START = pin('#0f3d4a')
const END = pin('#f5b400')

function FitBounds({ routes }) {
  const map = useMap()
  useEffect(() => {
    if (!routes?.length) return
    const all = routes.flatMap((r) => r.geometry)
    map.fitBounds(L.latLngBounds(all), { padding: [30, 30] })
  }, [routes, map])
  return null
}

export default function TripMap({ plan, selectedId, onSelect, heatHour, showHeat }) {
  const routes = useMemo(() => plan?.routes || [], [plan])
  const selected = routes.find((r) => r.id === selectedId)
  // Draw unselected routes first so the selected one sits on top.
  const ordered = useMemo(() => [...routes].sort((a, b) => (a.id === selectedId) - (b.id === selectedId)), [routes, selectedId])

  return (
    <MapContainer center={[39.5, -98.35]} zoom={4} preferCanvas className="map">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {plan && showHeat && (
        <HeatLayer points={plan.heatmap.points} levels={plan.heatmap.levels[heatHour] || []} />
      )}
      {ordered.map((r) => {
        const isSel = r.id === selectedId
        return (
          <Polyline key={r.id} positions={r.geometry}
            pathOptions={{ color: isSel ? '#0f3d4a' : '#6b7c85', weight: isSel ? 6 : 4, opacity: isSel ? 0.95 : 0.55, dashArray: r.recommended || isSel ? null : '6 8' }}
            eventHandlers={{ click: () => onSelect(r.id) }}>
            <Tooltip sticky>{r.name}{r.recommended ? ' (recommended)' : ''} · {r.distance_mi} mi</Tooltip>
          </Polyline>
        )
      })}
      {selected?.checkpoints.map((c, i) => (
        <CircleMarker key={i} center={[c.lat, c.lon]} radius={6}
          pathOptions={{ color: '#fff', weight: 1.5, fillColor: levelColor(c.level), fillOpacity: 1 }}>
          <Tooltip>
            <strong>Mile {c.mile} · {levelName(c.level)}</strong><br />
            ETA {formatTime(c.eta)}<br />
            {c.level == null ? 'Outside forecast range' : (
              <>Wind {c.wind_mph} mph · Rain {c.rain_in_hr} in/h · Snow {c.snow_in_hr} in/h
                {c.reasons.length > 0 && <><br />Driven by {c.reasons.join(', ')}</>}</>
            )}
          </Tooltip>
        </CircleMarker>
      ))}
      {plan && (
        <>
          <Marker position={[plan.origin.lat, plan.origin.lon]} icon={START}><Tooltip>Start: {plan.origin.name}</Tooltip></Marker>
          <Marker position={[plan.destination.lat, plan.destination.lon]} icon={END}><Tooltip>End: {plan.destination.name}</Tooltip></Marker>
        </>
      )}
      <FitBounds routes={plan?.routes} />
    </MapContainer>
  )
}
