import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useText } from './ui'

// Browsers can render a valid PNG even when its HTTP status is 403. Fetch
// once, check status before decoding, and use the normal browser HTTP cache.
class StreetTiles extends L.GridLayer {
  private pending = new WeakMap<HTMLElement, AbortController>()

  protected createTile(coords: L.Coords, done: L.DoneCallback) {
    const tile = document.createElement('img')
    tile.alt = ''
    const controller = new AbortController()
    this.pending.set(tile, controller)
    const { x, y, z } = coords
    const url = 'https://tile.openstreetmap.org/' + z + '/' + x + '/' + y + '.png'
    void fetch(url, { referrerPolicy: 'strict-origin', credentials: 'omit', signal: controller.signal })
      .then(async response => {
        if (!response.ok || response.headers.get('content-type')?.split(';')[0] !== 'image/png') throw new Error('Tile unavailable')
        const blob = await response.blob()
        if (controller.signal.aborted) return
        const src = URL.createObjectURL(blob)
        try {
          tile.src = src
          await tile.decode()
          if (!controller.signal.aborted) done(undefined, tile)
        } finally {
          URL.revokeObjectURL(src)
        }
      }).catch(error => {
        if (!controller.signal.aborted) done(error, tile)
      })
    return tile
  }

  cancel(tile: HTMLElement) {
    this.pending.get(tile)?.abort()
  }
}

type Point = { latitude: number | null; longitude: number | null }
function coordinates({ latitude, longitude }: Point): L.LatLngTuple | null {
  return latitude != null && longitude != null && Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180
    ? [latitude, longitude] : null
}

export default function LocationMap(props: Point & { onPick: (lat: number, lng: number) => void }) {
  const t = useText()
  const element = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  const marker = useRef<L.Marker | null>(null)
  const latest = useRef(props)
  latest.current = props
  const [failed, setFailed] = useState(false)
  const [loading, setLoading] = useState(true)
  const pinLabel = t('Selected location')

  useEffect(() => {
    if (failed || !element.current) return
    const node = element.current
    const start = coordinates(latest.current)
    // The wizard can unmount this map before Leaflet's delayed zoom callback.
    const view = L.map(node, { scrollWheelZoom: false, worldCopyJump: true, zoomAnimation: false })
      .setView(start || [18.5204, 73.8567], start ? 14 : 12)
    map.current = view
    let stopped = false
    let timeout: number | undefined
    function fail() {
      if (stopped) return
      stopped = true
      node.style.visibility = 'hidden'
      setFailed(true)
    }
    function waitForTiles() {
      window.clearTimeout(timeout)
      timeout = window.setTimeout(fail, 12000)
    }
    const tiles = new StreetTiles({
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" rel="noopener noreferrer">OpenStreetMap contributors</a>',
      maxZoom: 19, updateWhenIdle: true,
      updateWhenZooming: false, keepBuffer: 1
    })
    tiles.on('tileunload', event => tiles.cancel(event.tile))
    tiles.on('loading', waitForTiles).on('tileerror', fail).on('load', () => {
      window.clearTimeout(timeout)
      if (!stopped) setLoading(false)
    })
    function choose(point: L.LatLng) {
      const p = point.wrap()
      latest.current.onPick(Number(p.lat.toFixed(6)), Number(p.lng.toFixed(6)))
    }
    view.on('click', ({ latlng }) => choose(latlng))
    const resize = new ResizeObserver(() => { if (!stopped) view.invalidateSize({ pan: false }) })
    resize.observe(node)
    // Defer the first request until layout settles, including React's development remount.
    const frame = requestAnimationFrame(() => {
      if (!stopped) {
        waitForTiles()
        tiles.addTo(view)
      }
    })
    return () => {
      stopped = true
      cancelAnimationFrame(frame)
      window.clearTimeout(timeout)
      resize.disconnect()
      view.remove()
      tiles.off()
      map.current = null
      marker.current = null
    }
  }, [failed])

  useEffect(() => {
    const view = map.current
    if (!view) return
    const point = coordinates(latest.current)
    if (!point) {
      marker.current?.remove()
      marker.current = null
      return
    }
    if (!marker.current) {
      const pin = L.marker(point, {
        draggable: true, title: pinLabel, alt: pinLabel,
        icon: L.divIcon({ className: 'location-pin', iconSize: [26, 26], iconAnchor: [13, 13] })
      }).addTo(view)
      pin.on('dragend', () => {
        const p = pin.getLatLng().wrap()
        latest.current.onPick(Number(p.lat.toFixed(6)), Number(p.lng.toFixed(6)))
      })
      marker.current = pin
    }
    marker.current.setLatLng(point)
    if (!view.getBounds().contains(point)) view.panTo(point, { animate: false })
  }, [props.latitude, props.longitude, failed, pinLabel])

  if (failed) return <div className="map-fallback" role="status">
    <p>{t('Map temporarily unavailable. You can still enter your location manually or use your current location.')}</p>
    <button className="button secondary compact" type="button" onClick={() => { setLoading(true); setFailed(false) }}>{t('Retry Map')}</button>
  </div>
  return <div className="map-frame" aria-busy={loading}>
    <div ref={element} className="location-map" aria-label={t('Optional location map')} />
    {loading && <div className="map-cover" role="status">{t('Loading map…')}</div>}
  </div>
}
