import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { createElement, useEffect, useMemo } from 'react'
import { renderToStaticMarkup } from 'react-dom/server.browser'
import { GeoJSON, MapContainer, Marker, Tooltip, useMap } from 'react-leaflet'
import { CATEGORIES, formatTime, SEVERITY_COLOR, words } from '../lib/format'
import { useStates } from '../lib/geo'
import type { Incident } from '../lib/types'
import { CATEGORY_ICONS } from './bits'
import { cn, ErrorNote, Skeleton } from './ui'

const INDIA: L.LatLngBoundsExpression = [[6.6, 68.1], [37.2, 97.4]]
// One hue from dark to light: more incidents, brighter state.
const STEPS: [number, string][] = [[5, '#1f8a72'], [3, '#176656'], [2, '#134a43'], [1, '#103732'], [0, '#0e1829']]
const shade = (count: number) => STEPS.find(([from]) => count >= from)![1]

function Fit() {
  const map = useMap()
  useEffect(() => {
    map.attributionControl.setPrefix('Leaflet')
    const fit = () => { map.invalidateSize(); map.fitBounds(INDIA, { animate: false, paddingBottomRight: [0, map.getSize().x < 480 ? 64 : 0] }) }
    const observer = new ResizeObserver(fit)
    observer.observe(map.getContainer())
    return () => observer.disconnect()
  }, [map])
  return null
}

function icon(incident: Incident, shift: [number, number], selected: boolean) {
  const color = SEVERITY_COLOR[incident.severity]
  const size = selected ? 34 : 26
  const symbol = renderToStaticMarkup(createElement(CATEGORY_ICONS[incident.category] ?? CATEGORY_ICONS.other, { size: size * 0.52, strokeWidth: 2.2 }))
  const pulse = incident.severity === 'critical' && !['resolved', 'closed'].includes(incident.status)
    ? `<span class="absolute inset-0 animate-ping rounded-full opacity-40 [animation-duration:2.4s]" style="background:${color}"></span>` : ''
  return L.divIcon({
    className: '', iconSize: [size, size], iconAnchor: [size / 2 - shift[0], size / 2 - shift[1]],
    html: `<span class="relative grid size-full place-items-center rounded-full">${pulse}<span class="relative grid size-full place-items-center rounded-full border-2" style="color:${selected ? '#08111f' : color};background:${selected ? color : '#0b1220'};border-color:${color}">${symbol}</span></span>`,
  })
}

/** Incidents close to each other are spread in a small ring, so each one stays clickable. */
function spread(incidents: Incident[]): [number, number][] {
  const groups: number[][] = []
  incidents.forEach((incident, index) => {
    const near = groups.find(([first]) => Math.hypot(incidents[first].lat - incident.lat, incidents[first].lng - incident.lng) < 0.9)
    if (near) near.push(index)
    else groups.push([index])
  })
  const shifts = incidents.map((): [number, number] => [0, 0])
  for (const group of groups) {
    if (group.length === 1) continue
    const radius = Math.max(16, group.length * 5)
    group.forEach((index, place) => {
      const angle = (place / group.length) * 2 * Math.PI
      shifts[index] = [Math.cos(angle) * radius, Math.sin(angle) * radius]
    })
  }
  return shifts
}

export function IndiaMap({ incidents, counts, state, selected, onIncident, onState, className, wheel = false }: {
  incidents: Incident[]; counts: Record<string, number>; state?: string; selected?: Incident | null; wheel?: boolean
  onIncident: (incident: Incident) => void; onState?: (state: string) => void; className?: string
}) {
  const { states, failed } = useStates()
  const shifts = useMemo(() => spread(incidents), [incidents])
  if (failed) return <ErrorNote error="The map could not be loaded. Reload the page to try again. The incident list still works." />
  if (!states) return <Skeleton className={className} />
  return (
    <div className={cn('relative isolate overflow-hidden rounded-lg', className)}>
      <MapContainer bounds={INDIA} zoomSnap={0.1} zoomDelta={0.6} minZoom={3} maxZoom={9} scrollWheelZoom={wheel} maxBounds={[[-2, 58], [44, 108]]} className="size-full" aria-label="Map of India with incidents">
        <Fit />
        <GeoJSON key={JSON.stringify(counts) + state} data={states} attribution='Boundaries: <a href="https://github.com/datameet/maps" target="_blank" rel="noreferrer">DataMeet</a>, CC BY 4.0, simplified'
          style={(feature) => ({ color: feature?.properties.name === state ? '#45d4ef' : '#2a3c5a', weight: feature?.properties.name === state ? 2 : 0.8, fillColor: shade(counts[feature?.properties.name as string] ?? 0), fillOpacity: 0.9 })}
          onEachFeature={(feature, layer) => {
            const name = feature.properties.name as string
            const count = counts[name] ?? 0
            layer.bindTooltip(`${name.replace('&', '&amp;')}: ${count} incident${count === 1 ? '' : 's'}`, { sticky: true })
            if (onState) layer.on('click', () => onState(name))
          }} />
        {incidents.map((incident, index) => (
          <Marker key={incident.id ?? `${incident.lat}-${incident.lng}-${index}`} position={[incident.lat, incident.lng]} icon={icon(incident, shifts[index], selected === incident)}
            title={`${incident.title}, ${incident.severity}`} riseOnHover zIndexOffset={selected === incident ? 1000 : 0} eventHandlers={{ click: () => onIncident(incident), keydown: (e) => e.originalEvent.key === 'Enter' && onIncident(incident) }}>
            <Tooltip direction="top" offset={[0, -14]}><strong>{incident.title}</strong><br />{CATEGORIES[incident.category]}, {words(incident.severity)}<br />{incident.city || incident.state}, {formatTime(incident.occurred_at)}</Tooltip>
          </Marker>
        ))}
      </MapContainer>
      <div className="pointer-events-none absolute bottom-3 left-3 z-[500] rounded-lg border border-line bg-surface/90 px-3 py-2 text-[11px] text-muted">
        <p className="mb-1">Incidents in the state</p>
        <div className="flex items-center gap-2.5">{[...STEPS].reverse().map(([from, color], i, all) => (
          <span key={from} className="flex items-center gap-1"><span className="size-2.5 rounded-sm border border-line-strong" style={{ background: color }} />{from}{i === all.length - 1 ? '+' : all[i + 1][0] - from > 1 ? `–${all[i + 1][0] - 1}` : ''}</span>))}
        </div>
      </div>
    </div>
  )
}
