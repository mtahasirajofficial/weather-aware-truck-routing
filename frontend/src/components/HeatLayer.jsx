import { useEffect, useRef } from 'react'
import { useMap } from 'react-leaflet'
import L from 'leaflet'
import { levelColor } from '../risk'

const CELL_RADIUS_M = 26000 // ~16 mi; neighbouring cells overlap into a smooth band
const OPACITY = [0.12, 0.3, 0.4, 0.5, 0.6] // stronger tint for worse risk

/** Weather-risk heatmap along the trip corridor.
 *
 * Each forecast cell is drawn as a soft circle coloured by its risk level.
 * Unlike an additive heatmap, overlapping cells never "add up" into a worse
 * colour, so what you see is the real level. The circles are created once
 * per plan; moving the slider only restyles them, which keeps it smooth. */
export default function HeatLayer({ points, levels }) {
  const map = useMap()
  const circles = useRef([])

  useEffect(() => {
    const renderer = L.canvas({ padding: 0.3 })
    const group = L.layerGroup().addTo(map)
    circles.current = points.map(([lat, lon]) =>
      L.circle([lat, lon], { radius: CELL_RADIUS_M, stroke: false, fillOpacity: 0, renderer, interactive: false }).addTo(group),
    )
    return () => {
      group.remove()
      circles.current = []
    }
  }, [map, points])

  useEffect(() => {
    circles.current.forEach((c, i) => {
      const lvl = levels[i]
      c.setStyle(lvl == null
        ? { fillOpacity: 0 }
        : { fillColor: levelColor(lvl), fillOpacity: OPACITY[lvl] })
    })
  }, [levels, points])

  return null
}
