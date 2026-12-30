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

  useEffect(() => {
    if (mmsi) {
      provider
        .getOwnership(String(mmsi))
        .then((data) => {
          setOwnership(data)
          setLoading(false)
        })
        .catch(() => setLoading(false))
    } else {
      setLoading(false)
    }
  }, [mmsi, provider])

  if (!mmsi) return null

  return (
    <div className="fixed right-0 top-0 h-full w-96 bg-white border-l border-border z-50 flex flex-col">
      <div className="flex items-center justify-between p-4 border-b border-border">
        <h2 className="text-lg font-semibold">Vessel Intelligence</h2>
        <button onClick={onClose} className="p-1 rounded hover:bg-gray-100">✕</button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-6">
        <section>
          <h3 className="text-sm font-medium text-gray-900 mb-2">MMSI: {mmsi}</h3>
          <div className="text-sm text-gray-600">
            <p>NFA Likelihood: 0.84 (high)</p>
            <p>SAR Detections: 3</p>
            <p>Ownership Depth: 2 hops</p>
          </div>
        </section>

        <section>
          <h3 className="text-sm font-medium text-gray-900 mb-2">NFA Timeline</h3>
          <div className="space-y-1 text-xs text-gray-600">
            <div>2025-09-01T00:00 - Anchor drag detected (score: 0.72)</div>
            <div>2025-09-01T01:30 - STS rendezvous possible (score: 0.58)</div>
            <div>2025-09-01T04:15 - AIS blackout (3.2h gap)</div>
          </div>
        </section>

        <section>
          <h3 className="text-sm font-medium text-gray-900 mb-2">SAR Chip Preview</h3>
          <div className="grid grid-cols-2 gap-2">
            {["chip_15.000_55.200", "chip_19.000_56.500", "chip_25.500_60.000", "chip_11.000_54.500"].map((id) => (
              <div key={id} className="border rounded p-1 text-center">
                <div className="w-24 h-24 bg-gray-200 rounded mx-auto mb-1" />
                <span className="text-xs">{id}</span>
              </div>
            ))}
          </div>
        </section>

        <section>
          <h3 className="text-sm font-medium text-gray-900 mb-2">Ownership Tree</h3>
          {loading ? (
            <div className="text-sm text-gray-500">Loading...</div>
          ) : ownership.length === 0 ? (
            <div className="text-sm text-gray-500">No ownership data</div>
          ) : (
            <ul className="space-y-1 text-sm">
              {ownership.map((o) => (
                <li key={o.imo} className="ml-4 relative before:content-[''] before:absolute before:left-[-12px] before:top-0 before:bottom-0 before:w-[2px] before:bg-gray-300">
                  <span className="font-mono">{o.imo}</span> — {o.name} (LEI: {o.owner_lei})
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="p-4 border-t border-border text-xs text-gray-500 text-center">
        CC BY 4.0 · Fintraffic digitraffic.fi · EMODnet Human Activities / Cogea Srl
      </div>
    </div>
  )
}
