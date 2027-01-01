import { describe, it, expect } from "vitest"
import {
  chipRisk,
  computeThresholds,
  lineCollection,
  parseCablePaths,
  trackLineCollection,
  uniqueTimestamps,
} from "./map-utils"
import type { CableRecord, SarChipInfo } from "./data-source"

function chip(backscatter_db: number): SarChipInfo {
  return {
    chip_id: `chip_${backscatter_db}`,
    lon: 10,
    lat: 55,
    dt: "VV",
    crs: "EPSG:4326",
    chip_size: 256,
    backscatter_db,
  }
}

describe("risk thresholds", () => {
  it("returns defaults for an empty chip list", () => {
    expect(computeThresholds([])).toEqual({ low: 7.65, high: 10.15 })
  })

  it("splits chips into three risk tiers by quantile", () => {
    const chips = [5, 6, 7, 8, 9, 10, 11, 12, 13].map(chip)
    const thresholds = computeThresholds(chips)
    const tiers = chips.map((c) => chipRisk(c.backscatter_db, thresholds))
    expect(tiers.filter((t) => t === "high").length).toBeGreaterThan(0)
    expect(tiers.filter((t) => t === "medium").length).toBeGreaterThan(0)
    expect(tiers.filter((t) => t === "low").length).toBeGreaterThan(0)
  })

  it("classifies values at the threshold as the higher tier", () => {
    expect(chipRisk(10, { low: 5, high: 10 })).toBe("high")
    expect(chipRisk(5, { low: 5, high: 10 })).toBe("medium")
    expect(chipRisk(4.9, { low: 5, high: 10 })).toBe("low")
  })
})

describe("cable path parsing", () => {
  const cable = (path?: string): CableRecord => ({
    id: "c1",
    name: "Cable",
    kind: "telecom",
    lon: 0,
    lat: 0,
    path,
  })

  it("returns an empty list for missing or invalid paths", () => {
    expect(parseCablePaths(cable())).toEqual([])
    expect(parseCablePaths(cable("not json"))).toEqual([])
    expect(parseCablePaths(cable('{"a":1}'))).toEqual([])
  })

  it("parses valid path coordinates", () => {
    const path = JSON.stringify([
      [
        [10, 54],
        [11, 55],
      ],
    ])
    expect(parseCablePaths(cable(path))).toEqual([
      [
        [10, 54],
        [11, 55],
      ],
    ])
  })

  it("builds LineString features and skips single-point paths", () => {
    const withLine = cable(
      JSON.stringify([
        [
          [10, 54],
          [11, 55],
        ],
      ]),
    )
    const withPoint = cable(JSON.stringify([[[10, 54]]]))
    const collection = lineCollection([withLine, withPoint])
    expect(collection.features).toHaveLength(1)
    expect(collection.features[0]?.geometry.coordinates).toHaveLength(2)
  })
})

describe("track lines and timestamps", () => {
  it("groups points by MMSI and skips vessels with a single point", () => {
    const collection = trackLineCollection([
      { lon: 10, lat: 54, mmsi: 1, timestamp: "2025-09-01T00:00:00Z" },
      { lon: 11, lat: 55, mmsi: 1, timestamp: "2025-09-01T00:10:00Z" },
      { lon: 12, lat: 56, mmsi: 2, timestamp: "2025-09-01T00:05:00Z" },
    ])
    expect(collection.features).toHaveLength(1)
    expect(collection.features[0]?.properties).toEqual({ mmsi: 1 })
  })

  it("returns sorted unique timestamps", () => {
    const times = uniqueTimestamps([
      { timestamp: "2025-09-01T00:10:00Z" },
      { timestamp: "2025-09-01T00:00:00Z" },
      { timestamp: "2025-09-01T00:10:00Z" },
    ])
    expect(times).toEqual(["2025-09-01T00:00:00Z", "2025-09-01T00:10:00Z"])
  })
})
