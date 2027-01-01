import type { CableRecord, SarChipInfo } from "./data-source"

export type RiskTier = "all" | "high" | "medium" | "low"
export type ChipRisk = Exclude<RiskTier, "all">

export interface RiskThresholds {
  low: number
  high: number
}

export const RISK_COLORS: Record<ChipRisk, string> = {
  high: "#dc2626",
  medium: "#f59e0b",
  low: "#facc15",
}

export const RISK_ORDER: RiskTier[] = ["all", "high", "medium", "low"]

export const CABLE_COLOR = "#0064ff"
export const TRACK_COLOR = "#c81e00"

export function computeThresholds(chips: SarChipInfo[]): RiskThresholds {
  if (chips.length === 0) return { low: 7.65, high: 10.15 }
  const values = chips.map((c) => c.backscatter_db).sort((a, b) => a - b)
  const at = (q: number): number => {
    const idx = Math.min(values.length - 1, Math.max(0, Math.floor(q * values.length)))
    return values[idx] ?? 0
  }
  return { low: at(0.33), high: at(0.67) }
}

export function chipRisk(backscatterDb: number, thresholds: RiskThresholds): ChipRisk {
  if (backscatterDb >= thresholds.high) return "high"
  if (backscatterDb >= thresholds.low) return "medium"
  return "low"
}

export function pointCollection(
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

export function polygonCollection(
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

export function parseCablePaths(cable: CableRecord): [number, number][][] {
  if (!cable.path) return []
  try {
    const parsed = JSON.parse(cable.path) as unknown
    if (!Array.isArray(parsed)) return []
    return parsed as [number, number][][]
  } catch {
    return []
  }
}

export function lineCollection(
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

export function trackLineCollection(
  visibleTracks: { lon: number; lat: number; mmsi: number; timestamp: string }[],
): GeoJSON.FeatureCollection<GeoJSON.LineString> {
  const grouped = new Map<number, [number, number][]>()
  for (const point of visibleTracks) {
    const line = grouped.get(point.mmsi) ?? []
    line.push([point.lon, point.lat])
    grouped.set(point.mmsi, line)
  }
  const features: GeoJSON.Feature<GeoJSON.LineString>[] = []
  for (const [mmsi, coordinates] of grouped) {
    if (coordinates.length < 2) continue
    features.push({
      type: "Feature",
      geometry: { type: "LineString", coordinates },
      properties: { mmsi },
    })
  }
  return { type: "FeatureCollection", features }
}

/** Sorted unique timestamps across all track points. */
export function uniqueTimestamps(
  tracks: { timestamp: string }[],
): string[] {
  return [...new Set(tracks.map((t) => t.timestamp))].sort()
}
