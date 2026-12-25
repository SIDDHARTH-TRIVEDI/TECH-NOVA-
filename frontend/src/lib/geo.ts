import type { FeatureCollection, MultiPolygon, Polygon } from 'geojson'
import { useEffect, useState } from 'react'

export type States = FeatureCollection<Polygon | MultiPolygon, { name: string }>
let loading: Promise<States> | undefined

/** State boundaries, loaded once. Source: DataMeet, CC BY 4.0, simplified. */
export function useStates() {
  const [states, setStates] = useState<States>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    loading ??= fetch('/india-states.json').then((r) => (r.ok ? (r.json() as Promise<States>) : Promise.reject(new Error('map'))))
    loading.then(setStates, () => { loading = undefined; setFailed(true) })
  }, [])
  return { states, failed }
}

const SCALE = 20
/** Longitude and latitude to the coordinates of a flat 560 × 640 drawing. */
export const project = (lng: number, lat: number): [number, number] => [(lng - 68) * SCALE * 0.93 + 8, (37.4 - lat) * SCALE + 6]

export function outline(geometry: Polygon | MultiPolygon): string {
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
  return polygons.flatMap((polygon) => polygon.map((ring) => `M${ring.map(([lng, lat]) => project(lng, lat).map((n) => n.toFixed(1)).join(' ')).join('L')}Z`)).join('')
}
