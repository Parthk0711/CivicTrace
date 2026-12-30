import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

export default function LocationMap({ latitude, longitude, onPick }: { latitude: number | null; longitude: number | null; onPick: (lat: number, lng: number) => void }) {
  const element = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  const marker = useRef<L.CircleMarker | null>(null)
  const listener = useRef(onPick)
  listener.current = onPick
  useEffect(() => {
    if (!element.current) return
    const view = L.map(element.current, { scrollWheelZoom: false }).setView([18.5204, 73.8567], 12)
    map.current = view
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>', maxZoom: 19 }).addTo(view)
    view.on('click', ({ latlng }) => listener.current(Number(latlng.lat.toFixed(6)), Number(latlng.lng.toFixed(6))))
    return () => { view.remove(); map.current = null; marker.current = null }
  }, [])
  useEffect(() => {
    if (!map.current) return
    if (latitude == null || longitude == null) {
      marker.current?.remove()
      marker.current = null
      return
    }
    if (!marker.current) marker.current = L.circleMarker([latitude, longitude], { radius: 9, color: '#0d9488', fillOpacity: .8 }).addTo(map.current)
    marker.current.setLatLng([latitude, longitude])
    if (!map.current.getBounds().contains([latitude, longitude])) map.current.setView([latitude, longitude], 14)
  }, [latitude, longitude])
  return <div ref={element} className="location-map" aria-label="Optional location map" />
}
