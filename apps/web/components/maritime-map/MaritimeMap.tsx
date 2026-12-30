"use client"

import { useEffect, useRef, useState } from "react"
import * as maplibregl from "maplibre-gl"
import "maplibre-gl/dist/maplibre-gl.css"
import dynamic from "next/dynamic"

import { UnifiedDataProvider, TrackRecord, CableRecord, SarChipInfo } from "@/lib/data-source"

maplibregl.setWorkerUrl(
  new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString(),
)

const MAP_STYLE =
  "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"

interface MaritimeMapProps {
  provider: UnifiedDataProvider
  onSelectVessel?: (mmsi: number | null) => void
}

function MaritimeMap({ provider, onSelectVessel }: MaritimeMapProps) {
  const mapContainer = useRef<HTMLDivElement>(null)
  const mapInstance = useRef<maplibregl.Map | null>(null)
  const [tracks, setTracks] = useState<TrackRecord[]>([])
  const [cables, setCables] = useState<CableRecord[]>([])
  const [sarChips, setSarChips] = useState<SarChipInfo[]>([])
  const [timeIndex, setTimeIndex] = useState(0)
  const [riskFilter, setRiskFilter] = useState<string>("all")

  // Load data from provider first
  useEffect(() => {
    provider.getTracks().then(setTracks).catch(() => {})
    provider.getCables().then(setCables).catch(() => {})
    provider.getSarChips().then(setSarChips).catch(() => {})
  }, [provider])

  // Initialize map after data loads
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
    mapInstance.current = map

    map.on("load", () => {
      // Add cable layer
      if (cables.length > 0) {
        const cableFeatures: any[] = cables.map((c) => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [c.lon, c.lat] },
          properties: { id: c.id, name: c.name, kind: c.kind },
        }))
        map.addSource("cables", { type: "geojson", data: { type: "FeatureCollection", features: cableFeatures } })
        map.addLayer({
          id: "cables-layer",
          type: "circle",
          source: "cables",
          paint: { "circle-radius": 4, "circle-color": "#0064ff", "circle-opacity": 0.8, "circle-stroke-width": 1, "circle-stroke-color": "#fff" },
        })
      }

      // Add track layer
      if (tracks.length > 0) {
        const trackFeatures: any[] = tracks.map((t) => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [t.lon, t.lat] },
          properties: { mmsi: t.mmsi, timestamp: t.timestamp, sog: t.sog, cog: t.cog },
        }))
        map.addSource("tracks", { type: "geojson", data: { type: "FeatureCollection", features: trackFeatures } })
        map.addLayer({
          id: "tracks-layer",
          type: "circle",
          source: "tracks",
          paint: { "circle-radius": 6, "circle-color": "#c81e00", "circle-opacity": 0.9, "circle-stroke-width": 2, "circle-stroke-color": "#fff" },
        })
        map.on("click", "tracks-layer", (e: any) => {
          const feature = e.features?.[0]
          if (feature?.properties?.mmsi) onSelectVessel?.(feature.properties.mmsi as number)
        })
      }

      // Add SAR chip layer
      if (sarChips.length > 0) {
        const chipFeatures: any[] = sarChips.map((c) => ({
          type: "Feature",
          geometry: {
            type: "Polygon",
            coordinates: [[[c.lon - 0.1, c.lat - 0.1], [c.lon + 0.1, c.lat - 0.1], [c.lon + 0.1, c.lat + 0.1], [c.lon - 0.1, c.lat + 0.1], [c.lon - 0.1, c.lat - 0.1]]] as [number, number][][],
          },
          properties: { chip_id: c.chip_id, lon: c.lon, lat: c.lat },
        }))
        map.addSource("sar-chips", { type: "geojson", data: { type: "FeatureCollection", features: chipFeatures } })
        map.addLayer({
          id: "sar-chips-layer",
          type: "fill",
          source: "sar-chips",
          paint: { "fill-color": "#ff8c00", "fill-opacity": 0.5, "fill-outline-color": "#ff8c00" },
        })
      }
    })

    return () => {
      map.remove()
      mapInstance.current = null
    }
  }, [tracks, cables, sarChips])

  const visibleTracks = tracks.slice(0, Math.max(1, timeIndex + 1))

  return (
    <div className="flex h-screen w-full">
      <div className="flex-1 relative">
        <div ref={mapContainer} className="w-full h-full" />
        <div className="absolute bottom-0 left-0 right-0 p-4 bg-white/90 backdrop-blur-sm border-t border-border z-10">
          <div className="flex flex-col gap-2 max-w-md mx-auto">
            <div className="flex items-center justify-between text-sm font-medium">
              <span>Time: {visibleTracks[timeIndex]?.timestamp ?? "n/a"}</span>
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
                max={Math.max(0, visibleTracks.length - 1)}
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
