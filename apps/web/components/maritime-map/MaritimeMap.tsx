"use client"

import { useEffect, useRef, useState } from "react"
import * as maplibregl from "maplibre-gl"
import "maplibre-gl/dist/maplibre-gl.css"
import dynamic from "next/dynamic"

import { UnifiedDataProvider, TrackRecord, CableRecord, SarChipInfo } from "@/lib/data-source"

maplibregl.setWorkerUrl(
  new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString(),
)

const MAP_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"

interface MaritimeMapProps {
  provider: UnifiedDataProvider
  onSelectVessel?: (mmsi: number | null) => void
}

function pointCollection(
  items: { lon: number; lat: number; properties: Record<string, unknown> }[],
): GeoJSON.FeatureCollection<GeoJSON.Point> {
  return {
    type: "FeatureCollection",
    features: items.map((item) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [item.lon, item.lat] },
      properties: item.properties,
    })),
  }
}

function polygonCollection(
  items: { lon: number; lat: number; size: number; properties: Record<string, unknown> }[],
): GeoJSON.FeatureCollection<GeoJSON.Polygon> {
  return {
    type: "FeatureCollection",
    features: items.map((item) => {
      const d = item.size
      return {
        type: "Feature",
        geometry: {
          type: "Polygon",
          coordinates: [
            [
              [item.lon - d, item.lat - d],
              [item.lon + d, item.lat - d],
              [item.lon + d, item.lat + d],
              [item.lon - d, item.lat + d],
              [item.lon - d, item.lat - d],
            ],
          ],
        },
        properties: item.properties,
      }
    }),
  }
}

function MaritimeMap({ provider, onSelectVessel }: MaritimeMapProps) {
  const mapContainer = useRef<HTMLDivElement>(null)
  const mapInstance = useRef<maplibregl.Map | null>(null)
  const onSelectRef = useRef(onSelectVessel)
  const [mapReady, setMapReady] = useState(false)
  const [tracks, setTracks] = useState<TrackRecord[]>([])
  const [cables, setCables] = useState<CableRecord[]>([])
  const [sarChips, setSarChips] = useState<SarChipInfo[]>([])
  const [timeIndex, setTimeIndex] = useState(0)
  const [riskFilter, setRiskFilter] = useState<string>("all")

  useEffect(() => {
    onSelectRef.current = onSelectVessel
  }, [onSelectVessel])

  // Load data from provider first
  useEffect(() => {
    provider.getTracks().then(setTracks).catch(() => {})
    provider.getCables().then(setCables).catch(() => {})
    provider.getSarChips().then(setSarChips).catch(() => {})
  }, [provider])

  // Initialize the map once; data layers are updated in a separate effect
  useEffect(() => {
    if (!mapContainer.current || mapInstance.current) return

    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: MAP_STYLE,
      center: [19.5, 57.5] as [number, number],
      zoom: 6,
      pitch: 0,
      bearing: 0,
    })

    map.addControl(new maplibregl.NavigationControl(), "top-right")
    map.on("load", () => setMapReady(true))
    mapInstance.current = map

    return () => {
      map.remove()
      mapInstance.current = null
      setMapReady(false)
    }
  }, [])

  // Create or update GeoJSON sources and layers whenever data or time slice changes
  useEffect(() => {
    const map = mapInstance.current
    if (!map || !mapReady) return

    const visibleTracks = tracks.slice(0, Math.max(1, timeIndex + 1))
    const trackData = pointCollection(
      visibleTracks.map((t) => ({
        lon: t.lon,
        lat: t.lat,
        properties: { mmsi: t.mmsi, timestamp: t.timestamp, sog: t.sog, cog: t.cog },
      })),
    )
    const cableData = pointCollection(
      cables.map((c) => ({
        lon: c.lon,
        lat: c.lat,
        properties: { id: c.id, name: c.name, kind: c.kind },
      })),
    )
    const chipData = polygonCollection(
      sarChips.map((c) => ({
        lon: c.lon,
        lat: c.lat,
        size: 0.1,
        properties: { chip_id: c.chip_id, lon: c.lon, lat: c.lat },
      })),
    )

    const cablesSource = map.getSource("cables") as maplibregl.GeoJSONSource | undefined
    if (cablesSource) {
      cablesSource.setData(cableData)
    } else {
      map.addSource("cables", { type: "geojson", data: cableData })
      map.addLayer({
        id: "cables-layer",
        type: "circle",
        source: "cables",
        paint: {
          "circle-radius": 5,
          "circle-color": "#0064ff",
          "circle-opacity": 0.85,
          "circle-stroke-width": 1,
          "circle-stroke-color": "#fff",
        },
      })
    }

    const tracksSource = map.getSource("tracks") as maplibregl.GeoJSONSource | undefined
    if (tracksSource) {
      tracksSource.setData(trackData)
    } else {
      map.addSource("tracks", { type: "geojson", data: trackData })
      map.addLayer({
        id: "tracks-layer",
        type: "circle",
        source: "tracks",
        paint: {
          "circle-radius": 6,
          "circle-color": "#c81e00",
          "circle-opacity": 0.9,
          "circle-stroke-width": 2,
          "circle-stroke-color": "#fff",
        },
      })
      map.on("click", "tracks-layer", (e: maplibregl.MapMouseEvent & { features?: maplibregl.MapGeoJSONFeature[] }) => {
        const feature = e.features?.[0]
        if (feature?.properties?.mmsi) onSelectRef.current?.(Number(feature.properties.mmsi))
      })
      map.on("mouseenter", "tracks-layer", () => {
        map.getCanvas().style.cursor = "pointer"
      })
      map.on("mouseleave", "tracks-layer", () => {
        map.getCanvas().style.cursor = ""
      })
    }

    const chipsSource = map.getSource("sar-chips") as maplibregl.GeoJSONSource | undefined
    if (chipsSource) {
      chipsSource.setData(chipData)
    } else {
      map.addSource("sar-chips", { type: "geojson", data: chipData })
      map.addLayer({
        id: "sar-chips-layer",
        type: "fill",
        source: "sar-chips",
        paint: { "fill-color": "#ff8c00", "fill-opacity": 0.5, "fill-outline-color": "#ff8c00" },
      })
    }
  }, [mapReady, tracks, cables, sarChips, timeIndex])

  const currentTrack = tracks[timeIndex]

  return (
    <div className="flex h-screen w-full">
      <div className="flex-1 relative">
        <div ref={mapContainer} className="w-full h-full" />
        <div className="absolute top-4 left-4 p-3 bg-white/90 backdrop-blur-sm rounded shadow text-xs space-y-1 z-10">
          <div className="font-semibold mb-1">Legend</div>
          <div className="flex items-center gap-2"><span className="inline-block w-3 h-3 rounded-full bg-[#c81e00]" /> Vessel track</div>
          <div className="flex items-center gap-2"><span className="inline-block w-3 h-3 rounded-full bg-[#0064ff]" /> Subsea cable</div>
          <div className="flex items-center gap-2"><span className="inline-block w-3 h-3 bg-[#ff8c00] opacity-70" /> SAR chip</div>
        </div>
        <div className="absolute bottom-0 left-0 right-0 p-4 bg-white/90 backdrop-blur-sm border-t border-border z-10">
          <div className="flex flex-col gap-2 max-w-md mx-auto">
            <div className="flex items-center justify-between text-sm font-medium">
              <span>Time: {currentTrack?.timestamp ?? "n/a"}</span>
              <button
                onClick={() => setRiskFilter(riskFilter === "all" ? "high" : "all")}
                className="px-2 py-1 bg-blue-600 text-white rounded text-xs"
              >
                Risk tier: {riskFilter}
              </button>
            </div>
            <div className="relative w-full h-1 bg-gray-200 rounded overflow-hidden">
              <input
                type="range"
                min={0}
                max={Math.max(0, tracks.length - 1)}
                value={timeIndex}
                onChange={(e) => setTimeIndex(Number(e.target.value))}
                className="absolute inset-0 w-full h-full cursor-pointer accent-blue-600 appearance-none"
              />
            </div>
            <div className="text-xs text-gray-600 text-center">
              CC BY 4.0 · Fintraffic digitraffic.fi · EMODnet Human Activities / Cogea Srl
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

const LazyMaritimeMap = dynamic(
  () => Promise.resolve({ default: MaritimeMap }),
  { loading: () => <div className="h-screen w-full flex items-center justify-center">Loading map...</div>, ssr: false },
)

export default LazyMaritimeMap
export { MaritimeMap }
