"use client"

import { useEffect, useState } from "react"
import { UnifiedDataProvider, OwnershipRecord } from "@/lib/data-source"

interface VesselIntelligenceDrawerProps {
  mmsi: number | null
  provider: UnifiedDataProvider
  onClose: () => void
}

export function VesselIntelligenceDrawer({ mmsi, provider, onClose }: VesselIntelligenceDrawerProps) {
  const [ownership, setOwnership] = useState<OwnershipRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [trackCount, setTrackCount] = useState(0)
  const [trackSample, setTrackSample] = useState("n/a")

  useEffect(() => {
    if (!mmsi) {
      setLoading(false)
      return
    }
    setLoading(true)
    provider
      .getOwnership(String(mmsi))
      .then((data) => {
        setOwnership(data)
        setLoading(false)
      })
      .catch(() => setLoading(false))
    provider
      .getTracks()
      .then((tracks) => {
        const mine = tracks.filter((t) => t.mmsi === mmsi)
        setTrackCount(mine.length)
        setTrackSample(mine[0]?.timestamp ?? "n/a")
      })
      .catch(() => setTrackCount(0))
  }, [mmsi, provider])

  if (!mmsi) return null

  return (
    <div className="fixed right-0 top-0 h-full w-96 bg-white border-l border-border z-50 flex flex-col">
      <div className="flex items-center justify-between p-4 border-b border-border">
        <h2 className="text-lg font-semibold">Vessel Intelligence</h2>
        <button onClick={onClose} className="p-1 rounded hover:bg-gray-100" aria-label="Close">
          ✕
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-6">
        <section>
          <h3 className="text-sm font-medium text-gray-900 mb-2">MMSI: {mmsi}</h3>
          <div className="text-sm text-gray-600">
            <p>Track points loaded: {trackCount}</p>
            <p>Position samples: {trackSample}</p>
          </div>
        </section>

        <section>
          <h3 className="text-sm font-medium text-gray-900 mb-2">Ownership and sanctions</h3>
          {loading ? (
            <div className="text-sm text-gray-500">Loading...</div>
          ) : ownership.length === 0 ? (
            <div className="text-sm text-gray-500">No ownership data</div>
          ) : (
            <ul className="space-y-1 text-sm">
              {ownership.map((o) => (
                <li key={o.imo} className="ml-4 relative before:content-[''] before:absolute before:left-[-12px] before:top-0 before:bottom-0 before:w-[2px] before:bg-gray-300">
                  <span className="font-mono">{o.imo}</span> — {o.name}
                  <div className="text-xs text-gray-500">
                    Flag: {o.flag || "unknown"} · Entity: {o.owner_lei}
                    {o.risk ? ` · Risk: ${o.risk}` : ""}
                    {o.sanctioned
                      ? ` · Sanctioned by ${o.sanctioned_by} (${o.sanctioned_since})`
                      : ""}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  )
}
