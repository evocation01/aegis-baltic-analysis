"use client"

import { useEffect, useMemo, useRef, useState } from "react"
import * as maplibregl from "maplibre-gl"
import "maplibre-gl/dist/maplibre-gl.css"
import dynamic from "next/dynamic"

import { UnifiedDataProvider, TrackRecord, CableRecord, SarChipInfo } from "@/lib/data-source"
import {
  CABLE_COLOR,
  RISK_COLORS,
  RISK_ORDER,
  TRACK_COLOR,
  chipRisk,
  computeThresholds,
  lineCollection,
  pointCollection,
  polygonCollection,
  trackLineCollection,
  uniqueTimestamps,
  type ChipRisk,
  type RiskTier,
} from "@/lib/map-utils"

maplibregl.setWorkerUrl(
  new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString(),
)

const MAP_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"

interface MaritimeMapProps {
  provider: UnifiedDataProvider
  onSelectVessel?: (mmsi: number | null) => void
}

function escapeHtml(value: unknown): string {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;")
}

function MaritimeMap({ provider, onSelectVessel }: MaritimeMapProps) {
  const mapContainer = useRef<HTMLDivElement>(null)
  const mapInstance = useRef<maplibregl.Map | null>(null)
  const onSelectRef = useRef(onSelectVessel)
  const [mapReady, setMapReady] = useState(false)
  const [tracks, setTracks] = useState<TrackRecord[]>([])
  const [cables, setCables] = useState<CableRecord[]>([])
  const [sarChips, setSarChips] = useState<SarChipInfo[]>([])
  const [timeCursor, setTimeCursor] = useState(0)
  const [riskFilter, setRiskFilter] = useState<RiskTier>("all")

  useEffect(() => {
    onSelectRef.current = onSelectVessel
  }, [onSelectVessel])

  useEffect(() => {
    provider.getTracks().then(setTracks).catch(() => {})
    provider.getCables().then(setCables).catch(() => {})
    provider.getSarChips().then(setSarChips).catch(() => {})
  }, [provider])

  const timestamps = useMemo(() => uniqueTimestamps(tracks), [tracks])

  // Open the slider at the end of the track history
  useEffect(() => {
    setTimeCursor(timestamps.length > 0 ? timestamps.length - 1 : 0)
  }, [timestamps])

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

  const currentTimestamp = timestamps[Math.min(timeCursor, timestamps.length - 1)]
  const visibleTracks = useMemo(
    () => (currentTimestamp ? tracks.filter((t) => t.timestamp <= currentTimestamp) : []),
    [tracks, currentTimestamp],
  )

  useEffect(() => {
    const map = mapInstance.current
    if (!map || !mapReady) return

    const trackData = pointCollection(
      visibleTracks.map((t) => ({
        lon: t.lon,
        lat: t.lat,
        properties: { mmsi: t.mmsi, timestamp: t.timestamp, sog: t.sog, cog: t.cog },
      })),
    )
    const trackLineData = trackLineCollection(visibleTracks)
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
          backscatter_db: c.backscatter_db,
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

    const addOrUpdate = (
      id: string,
      data: GeoJSON.FeatureCollection,
      create: () => void,
    ): void => {
      const source = map.getSource(id) as maplibregl.GeoJSONSource | undefined
      if (source) {
        source.setData(data)
      } else {
        map.addSource(id, { type: "geojson", data })
        create()
      }
    }

    const showPopup = (lngLat: maplibregl.LngLatLike, html: string): void => {
      new maplibregl.Popup({ closeButton: true, maxWidth: "260px" })
        .setLngLat(lngLat)
        .setHTML(html)
        .addTo(map)
    }

    // Chips first so cables and tracks draw on top
    addOrUpdate("sar-chips", chipData, () => {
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
    })

    addOrUpdate("sar-chips-points", chipPointData, () => {
      map.addLayer({
        id: "sar-chips-points-layer",
        type: "circle",
        source: "sar-chips-points",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 1, 3, 4, 5, 8, 8],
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
      map.on("click", "sar-chips-points-layer", (e) => {
        const feature = e.features?.[0]
        if (!feature) return
        const props = feature.properties ?? {}
        const risk = String(props.risk ?? "")
        showPopup(
          e.lngLat,
          `<div style="font-size:12px;line-height:1.5"><strong>${escapeHtml(
            props.chip_id,
          )}</strong><br/>Risk tier: ${escapeHtml(risk)}<br/>Backscatter: ${escapeHtml(
            props.backscatter_db,
          )} dB</div>`,
        )
      })
      map.on("mouseenter", "sar-chips-points-layer", () => {
        map.getCanvas().style.cursor = "pointer"
      })
      map.on("mouseleave", "sar-chips-points-layer", () => {
        map.getCanvas().style.cursor = ""
      })
    })

    addOrUpdate("cables-lines", cableLineData, () => {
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
    })

    addOrUpdate("cables", cablePointData, () => {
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
      map.on("click", "cables-layer", (e) => {
        const feature = e.features?.[0]
        if (!feature) return
        const props = feature.properties ?? {}
        showPopup(
          e.lngLat,
          `<div style="font-size:12px;line-height:1.5"><strong>${escapeHtml(
            props.name,
          )}</strong><br/>Kind: ${escapeHtml(props.kind)}</div>`,
        )
      })
      map.on("mouseenter", "cables-layer", () => {
        map.getCanvas().style.cursor = "pointer"
      })
      map.on("mouseleave", "cables-layer", () => {
        map.getCanvas().style.cursor = ""
      })
    })

    addOrUpdate("tracks-lines", trackLineData, () => {
      map.addLayer({
        id: "tracks-lines-layer",
        type: "line",
        source: "tracks-lines",
        paint: {
          "line-color": TRACK_COLOR,
          "line-width": 1.2,
          "line-opacity": 0.45,
        },
      })
    })

    addOrUpdate("tracks", trackData, () => {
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
      map.on("click", "tracks-layer", (e) => {
        const feature = e.features?.[0]
        if (feature?.properties?.mmsi) onSelectRef.current?.(Number(feature.properties.mmsi))
      })
      map.on("mouseenter", "tracks-layer", () => {
        map.getCanvas().style.cursor = "pointer"
      })
      map.on("mouseleave", "tracks-layer", () => {
        map.getCanvas().style.cursor = ""
      })
    })
  }, [mapReady, tracks, cables, filteredChips, thresholds, visibleTracks])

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
              className="inline-block w-3 h-3 rounded-full"
              style={{ border: `2px solid ${RISK_COLORS.high}`, background: "transparent" }}
            />{" "}
            SAR chip · high risk ({tierCounts.high})
          </div>
          <div className="flex items-center gap-2">
            <span
              className="inline-block w-3 h-3 rounded-full"
              style={{ border: `2px solid ${RISK_COLORS.medium}`, background: "transparent" }}
            />{" "}
            SAR chip · medium risk ({tierCounts.medium})
          </div>
          <div className="flex items-center gap-2">
            <span
              className="inline-block w-3 h-3 rounded-full"
              style={{ border: `2px solid ${RISK_COLORS.low}`, background: "transparent" }}
            />{" "}
            SAR chip · low risk ({tierCounts.low})
          </div>
        </div>
        <div className="absolute bottom-0 left-0 right-0 p-4 bg-white/90 backdrop-blur-sm border-t border-border z-10">
          <div className="flex flex-col gap-2 max-w-md mx-auto">
            <div className="flex items-center justify-between text-sm font-medium">
              <span>
                Time: {currentTimestamp ?? "n/a"} · Chips: {filteredChips.length}/
                {sarChips.length}
              </span>
              <button
                onClick={() =>
                  setRiskFilter(
                    RISK_ORDER[(RISK_ORDER.indexOf(riskFilter) + 1) % RISK_ORDER.length] ?? "all",
                  )
                }
                aria-label={`Risk tier filter, currently ${riskFilter}`}
                className="px-2 py-1 bg-blue-600 text-white rounded text-xs"
              >
                Risk tier: {riskFilter}
              </button>
            </div>
            <div className="relative w-full h-1 bg-gray-200 rounded overflow-hidden">
              <input
                type="range"
                aria-label="Time cursor"
                min={0}
                max={Math.max(0, timestamps.length - 1)}
                value={Math.min(timeCursor, Math.max(0, timestamps.length - 1))}
                onChange={(e) => setTimeCursor(Number(e.target.value))}
                className="absolute inset-0 w-full h-full cursor-pointer accent-blue-600 appearance-none"
              />
            </div>
            <div className="text-xs text-gray-600 text-center">
              CC BY 4.0 · Fintraffic digitraffic.fi · EMODnet Human Activities / Cogea Srl ·
              Sentinel-1 metadata © Copernicus Data Space Ecosystem (CDSE)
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
