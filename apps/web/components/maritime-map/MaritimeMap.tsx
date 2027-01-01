"use client"

import { useEffect, useMemo, useRef, useState } from "react"
import * as maplibregl from "maplibre-gl"
import "maplibre-gl/dist/maplibre-gl.css"
import dynamic from "next/dynamic"

import { UnifiedDataProvider, TrackRecord, CableRecord, SarChipInfo } from "@/lib/data-source"

maplibregl.setWorkerUrl(
  new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString(),
)

const MAP_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"

const CABLE_COLOR = "#0064ff"
const TRACK_COLOR = "#c81e00"
type RiskTier = "all" | "high" | "medium" | "low"
type ChipRisk = Exclude<RiskTier, "all">

const RISK_COLORS: Record<ChipRisk, string> = {
  high: "#dc2626",
  medium: "#f59e0b",
  low: "#facc15",
}
const RISK_ORDER: RiskTier[] = ["all", "high", "medium", "low"]

interface MaritimeMapProps {
  provider: UnifiedDataProvider
  onSelectVessel?: (mmsi: number | null) => void
}

interface RiskThresholds {
  low: number
  high: number
}

function computeThresholds(chips: SarChipInfo[]): RiskThresholds {
  if (chips.length === 0) return { low: 7.65, high: 10.15 }
  const values = chips.map((c) => c.backscatter_db).sort((a, b) => a - b)
  const at = (q: number): number => {
    const idx = Math.min(values.length - 1, Math.max(0, Math.floor(q * values.length)))
    return values[idx] ?? 0
  }
  return { low: at(0.33), high: at(0.67) }
}

function chipRisk(backscatterDb: number, thresholds: RiskThresholds): ChipRisk {
  if (backscatterDb >= thresholds.high) return "high"
  if (backscatterDb >= thresholds.low) return "medium"
  return "low"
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

function parseCablePaths(cable: CableRecord): [number, number][][] {
  if (!cable.path) return []
  try {
    const parsed = JSON.parse(cable.path) as unknown
    if (!Array.isArray(parsed)) return []
    return parsed as [number, number][][]
  } catch {
    return []
  }
}

function lineCollection(
  cables: CableRecord[],
): GeoJSON.FeatureCollection<GeoJSON.LineString> {
  const features: GeoJSON.Feature<GeoJSON.LineString>[] = []
  for (const cable of cables) {
    for (const path of parseCablePaths(cable)) {
      if (path.length < 2) continue
      features.push({
        type: "Feature",
        geometry: { type: "LineString", coordinates: path },
        properties: { id: cable.id, name: cable.name, kind: cable.kind },
      })
    }
  }
  return { type: "FeatureCollection", features }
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
  const [riskFilter, setRiskFilter] = useState<RiskTier>("all")

  useEffect(() => {
    onSelectRef.current = onSelectVessel
  }, [onSelectVessel])

  // Load data from provider first
  useEffect(() => {
    provider.getTracks().then(setTracks).catch(() => {})
    provider.getCables().then(setCables).catch(() => {})
    provider.getSarChips().then(setSarChips).catch(() => {})
  }, [provider])

  // Default the time slider to the full track history (all points shown)
  useEffect(() => {
    setTimeIndex(tracks.length > 0 ? tracks.length - 1 : 0)
  }, [tracks])

  // Initialize the map once; data layers are updated in a separate effect
  useEffect(() => {
    if (!mapContainer.current || mapInstance.current) return

    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: MAP_STYLE,
      center: [10, 40] as [number, number],
      zoom: 2,
      pitch: 0,
      bearing: 0,
      renderWorldCopies: false,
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

  const thresholds = useMemo(() => computeThresholds(sarChips), [sarChips])

  const filteredChips = useMemo(
    () =>
      riskFilter === "all"
        ? sarChips
        : sarChips.filter((chip) => chipRisk(chip.backscatter_db, thresholds) === riskFilter),
    [sarChips, riskFilter, thresholds],
  )

  // Create or update GeoJSON sources and layers whenever data or time slice changes
  useEffect(() => {
    const map = mapInstance.current
    if (!map || !mapReady) return

    const visibleTracks = tracks.slice(0, Math.max(0, timeIndex + 1))
    const trackData = pointCollection(
      visibleTracks.map((t) => ({
        lon: t.lon,
        lat: t.lat,
        properties: { mmsi: t.mmsi, timestamp: t.timestamp, sog: t.sog, cog: t.cog },
      })),
    )
    const cablePointData = pointCollection(
      cables.map((c) => ({
        lon: c.lon,
        lat: c.lat,
        properties: { id: c.id, name: c.name, kind: c.kind },
      })),
    )
    const cableLineData = lineCollection(cables)
    const chipPointData = pointCollection(
      filteredChips.map((c) => ({
        lon: c.lon,
        lat: c.lat,
        properties: {
          chip_id: c.chip_id,
          lon: c.lon,
          lat: c.lat,
          risk: chipRisk(c.backscatter_db, thresholds),
        },
      })),
    )
    const chipData = polygonCollection(
      filteredChips.map((c) => ({
        lon: c.lon,
        lat: c.lat,
        size: 0.1,
        properties: {
          chip_id: c.chip_id,
          lon: c.lon,
          lat: c.lat,
          risk: chipRisk(c.backscatter_db, thresholds),
        },
      })),
    )

    // SAR chips are added first so cables and vessel tracks always draw on top
    const chipsSource = map.getSource("sar-chips") as maplibregl.GeoJSONSource | undefined
    if (chipsSource) {
      chipsSource.setData(chipData)
    } else {
      map.addSource("sar-chips", { type: "geojson", data: chipData })
      map.addLayer({
        id: "sar-chips-layer",
        type: "fill",
        source: "sar-chips",
        minzoom: 4,
        paint: {
          "fill-color": [
            "match",
            ["get", "risk"],
            "high",
            RISK_COLORS.high,
            "medium",
            RISK_COLORS.medium,
            RISK_COLORS.low,
          ],
          "fill-opacity": 0.12,
          "fill-outline-color": [
            "match",
            ["get", "risk"],
            "high",
            RISK_COLORS.high,
            "medium",
            RISK_COLORS.medium,
            RISK_COLORS.low,
          ],
        },
      })
    }

    // Chip risk markers stay visible at every zoom, including the world view
    const chipPointsSource = map.getSource("sar-chips-points") as
      | maplibregl.GeoJSONSource
      | undefined
    if (chipPointsSource) {
      chipPointsSource.setData(chipPointData)
    } else {
      map.addSource("sar-chips-points", { type: "geojson", data: chipPointData })
      map.addLayer({
        id: "sar-chips-points-layer",
        type: "circle",
        source: "sar-chips-points",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 1, 2.5, 4, 4.5, 8, 7],
          "circle-color": [
            "match",
            ["get", "risk"],
            "high",
            RISK_COLORS.high,
            "medium",
            RISK_COLORS.medium,
            RISK_COLORS.low,
          ],
          "circle-opacity": 0.85,
          "circle-stroke-width": 1,
          "circle-stroke-color": "#ffffff",
        },
      })
    }

    const cableLinesSource = map.getSource("cables-lines") as
      | maplibregl.GeoJSONSource
      | undefined
    if (cableLinesSource) {
      cableLinesSource.setData(cableLineData)
    } else {
      map.addSource("cables-lines", { type: "geojson", data: cableLineData })
      map.addLayer({
        id: "cables-lines-layer",
        type: "line",
        source: "cables-lines",
        paint: {
          "line-color": CABLE_COLOR,
          "line-width": 1.5,
          "line-opacity": 0.7,
        },
      })
    }

    const cablesSource = map.getSource("cables") as maplibregl.GeoJSONSource | undefined
    if (cablesSource) {
      cablesSource.setData(cablePointData)
    } else {
      map.addSource("cables", { type: "geojson", data: cablePointData })
      map.addLayer({
        id: "cables-layer",
        type: "circle",
        source: "cables",
        paint: {
          "circle-radius": 4,
          "circle-color": CABLE_COLOR,
          "circle-opacity": 0.9,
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
          "circle-radius": 4,
          "circle-color": TRACK_COLOR,
          "circle-opacity": 0.9,
          "circle-stroke-width": 1,
          "circle-stroke-color": "#fff",
        },
      })
      map.on(
        "click",
        "tracks-layer",
        (
          e: maplibregl.MapMouseEvent & {
            features?: maplibregl.MapGeoJSONFeature[]
          },
        ) => {
          const feature = e.features?.[0]
          if (feature?.properties?.mmsi) onSelectRef.current?.(Number(feature.properties.mmsi))
        },
      )
      map.on("mouseenter", "tracks-layer", () => {
        map.getCanvas().style.cursor = "pointer"
      })
      map.on("mouseleave", "tracks-layer", () => {
        map.getCanvas().style.cursor = ""
      })
    }
  }, [mapReady, tracks, cables, filteredChips, thresholds, timeIndex])

  const currentTrack = tracks[Math.min(timeIndex, tracks.length - 1)]
  const tierCounts = useMemo(() => {
    const counts: Record<ChipRisk, number> = { high: 0, medium: 0, low: 0 }
    for (const chip of sarChips) counts[chipRisk(chip.backscatter_db, thresholds)] += 1
    return counts
  }, [sarChips, thresholds])

  return (
    <div className="flex h-screen w-full">
      <div className="flex-1 relative">
        <div
          ref={mapContainer}
          className="w-full h-full"
          style={{ backgroundColor: "#e5e7eb" }}
        />
        <div className="absolute top-4 left-4 p-3 bg-white/90 backdrop-blur-sm rounded shadow text-xs space-y-1 z-10">
          <div className="font-semibold mb-1">Legend</div>
          <div className="flex items-center gap-2">
            <span className="inline-block w-3 h-3 rounded-full" style={{ background: TRACK_COLOR }} />{" "}
            Vessel track
          </div>
          <div className="flex items-center gap-2">
            <span className="inline-block w-3 h-3 rounded-full" style={{ background: CABLE_COLOR }} />{" "}
            Subsea cable
          </div>
          <div className="flex items-center gap-2">
            <span
              className="inline-block w-3 h-3 rounded-sm border-2"
              style={{ borderColor: RISK_COLORS.high, background: "transparent" }}
            />{" "}
            SAR chip · high risk ({tierCounts.high})
          </div>
          <div className="flex items-center gap-2">
            <span
              className="inline-block w-3 h-3 rounded-sm border-2"
              style={{ borderColor: RISK_COLORS.medium, background: "transparent" }}
            />{" "}
            SAR chip · medium risk ({tierCounts.medium})
          </div>
          <div className="flex items-center gap-2">
            <span
              className="inline-block w-3 h-3 rounded-sm border-2"
              style={{ borderColor: RISK_COLORS.low, background: "transparent" }}
            />{" "}
            SAR chip · low risk ({tierCounts.low})
          </div>
        </div>
        <div className="absolute bottom-0 left-0 right-0 p-4 bg-white/90 backdrop-blur-sm border-t border-border z-10">
          <div className="flex flex-col gap-2 max-w-md mx-auto">
            <div className="flex items-center justify-between text-sm font-medium">
              <span>
                Time: {currentTrack?.timestamp ?? "n/a"} · Chips: {filteredChips.length}/
                {sarChips.length}
              </span>
              <button
                onClick={() =>
                  setRiskFilter(
                    RISK_ORDER[(RISK_ORDER.indexOf(riskFilter) + 1) % RISK_ORDER.length] ?? "all",
                  )
                }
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
                value={Math.min(timeIndex, Math.max(0, tracks.length - 1))}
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
  {
    loading: () => (
      <div className="h-screen w-full flex items-center justify-center">Loading map...</div>
    ),
    ssr: false,
  },
)

export default LazyMaritimeMap
export { MaritimeMap }
