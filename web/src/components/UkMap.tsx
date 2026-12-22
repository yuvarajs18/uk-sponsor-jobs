import L from 'leaflet'
import { useEffect, useRef } from 'react'
import type { Point } from '../api'

const UK_BOUNDS: L.LatLngBoundsExpression = [[49.9, -8.2], [58.7, 1.8]]

/** UK map with one circle per place, sized by the number of jobs there. */
export function UkMap({ points, onPick, className = '' }: {
  points: Point[]; onPick?: (place: string) => void; className?: string
}) {
  const el = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  const layer = useRef<L.LayerGroup | null>(null)

  useEffect(() => {
    if (!el.current || map.current) return
    const m = L.map(el.current, { zoomControl: true, attributionControl: true, scrollWheelZoom: false })
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 18, className: 'map-tiles',
    }).addTo(m)
    m.fitBounds(UK_BOUNDS)
    layer.current = L.layerGroup().addTo(m)
    map.current = m
    const ro = new ResizeObserver(() => m.invalidateSize())
    ro.observe(el.current)
    return () => { ro.disconnect(); m.remove(); map.current = null }
  }, [])

  useEffect(() => {
    const m = map.current, g = layer.current
    if (!m || !g) return
    g.clearLayers()
    const accent = getComputedStyle(document.documentElement).getPropertyValue('--color-accent').trim() || '#2d5bff'
    const max = Math.max(1, ...points.map(p => p.count))
    points.forEach(p => {
      const r = 6 + 22 * Math.sqrt(p.count / max)
      const label = `${p.count} job${p.count === 1 ? '' : 's'}`
      const c = L.circleMarker([p.lat, p.lon], {
        radius: r, color: accent, weight: 1.5, fillColor: accent, fillOpacity: 0.28,
      })
      c.bindTooltip(`<strong>${esc(p.place.replace(" (employer's office)", ''))}</strong><br>${label}`, { direction: 'top' })
      c.bindPopup(
        `<strong>${esc(p.place)}</strong><br>${label}${p.top.length ? `<br><span style="opacity:.75">${p.top.map(esc).join(', ')}</span>` : ''}`,
      )
      if (onPick) c.on('click', () => onPick(p.place.replace(" (employer's office)", '')))
      c.addTo(g)
    })
    if (points.length) {
      const b = L.latLngBounds(points.map(p => [p.lat, p.lon] as [number, number]))
      m.fitBounds(b.pad(0.35), { maxZoom: points.length === 1 ? 7 : 8 })
    } else m.fitBounds(UK_BOUNDS)
  }, [points, onPick])

  return <div ref={el} className={`isolate overflow-hidden rounded-xl border border-line ${className}`} role="img"
    aria-label={`Map of the UK showing ${points.length} places with jobs`} />
}

const esc = (s: string) => s.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!))
