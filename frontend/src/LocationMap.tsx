import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

// A 403 response can itself be a decodable PNG. Check HTTP status before
// attaching any pixels. Keep the document's no-referrer policy everywhere else.
class StreetTiles extends L.GridLayer {
  private requests = new Map<HTMLElement, AbortController>()

  constructor() {
    super({
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
      maxZoom: 19, updateWhenIdle: true, updateWhenZooming: false, keepBuffer: 1,
    })
    this.on('tileunload', ({ tile }) => this.requests.get(tile)?.abort())
  }

  protected createTile({ z, x, y }: L.Coords, done: L.DoneCallback) {
    const tile = document.createElement('img')
    tile.alt = ''
    const controller = new AbortController()
    this.requests.set(tile, controller)
    const timeout = window.setTimeout(() => controller.abort(), 12000)
    const load = async () => {
      const response = await fetch(`https://tile.openstreetmap.org/${z}/${x}/${y}.png`, {
        referrerPolicy: 'strict-origin', credentials: 'omit', signal: controller.signal,
      })
      if (!response.ok || response.headers.get('content-type')?.split(';')[0] !== 'image/png') throw new Error('Map unavailable')
      const url = URL.createObjectURL(await response.blob())
      try {
        tile.src = url
        await tile.decode()
        done(undefined, tile)
      } finally { URL.revokeObjectURL(url) }
    }
    void load().catch(error => {
      if (tile.isConnected) done(error, tile)
    }).finally(() => {
      window.clearTimeout(timeout)
      this.requests.delete(tile)
    })
    return tile
  }

}

type Props = { latitude: number | null; longitude: number | null; onPick: (lat: number, lng: number) => void }
function point({latitude, longitude}: Props): L.LatLngTuple | null {
  return latitude != null && longitude != null && Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180
    ? [latitude, longitude] : null
}

export default function LocationMap(props: Props) {
  const element = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  const marker = useRef<L.Marker | null>(null)
  const latest = useRef(props)
  latest.current = props
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    if (failed || !element.current) return
    const selected = point(latest.current)
    const view = L.map(element.current, { scrollWheelZoom: false }).setView(selected ?? [18.5204, 73.8567], selected ? 14 : 12)
    map.current = view
    const tiles = new StreetTiles()
    tiles.once('tileerror', () => setFailed(true)).addTo(view)
    view.on('click', ({ latlng }) => pick(latlng))
    const resize = new ResizeObserver(() => view.invalidateSize({ pan: false }))
    resize.observe(element.current)
    return () => {
      resize.disconnect()
      tiles.off('tileerror')
      view.remove()
      map.current = null
      marker.current = null
    }
  }, [failed])

  function pick(pos: L.LatLng) {
    latest.current.onPick(Number(pos.lat.toFixed(6)), Number(pos.wrap().lng.toFixed(6)))
  }
  useEffect(() => {
    const view = map.current
    if (!view) return
    const location = point(latest.current)
    if (!location) {
      marker.current?.remove()
      marker.current = null
      return
    }
    if (!marker.current) {
      const pin = L.marker(location, {
        draggable: true, title: 'Selected location',
        icon: L.divIcon({ className: 'location-pin', iconSize: [22, 22] }),
      }).addTo(view)
      pin.on('dragend', () => pick(pin.getLatLng()))
      marker.current = pin
    }
    marker.current.setLatLng(location)
    if (!view.getBounds().contains(location)) view.setView(location, 14)
  }, [props.latitude, props.longitude, failed])
  if (failed) return <div className="notice map-fallback" role="status">
    <p>Map temporarily unavailable. You can still enter your location manually or use your current location.</p>
    <button className="button secondary" type="button" onClick={() => setFailed(false)}>Retry Map</button>
  </div>
  return <div ref={element} className="location-map" aria-label="Optional location map" />
}
