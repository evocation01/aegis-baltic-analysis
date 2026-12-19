"use client"

import { useState } from "react"
import type { ReactElement } from "react"
import { UnifiedDataProvider } from "@/lib/data-source"
import MaritimeMap from "@/components/maritime-map"
import { VesselIntelligenceDrawer } from "@/components/vessel-dossier"

export default function HomePage(): ReactElement {
  const [provider] = useState(() => new UnifiedDataProvider())
  const [selectedMmsi, setSelectedMmsi] = useState<number | null>(null)

  return (
    <main className="flex min-h-screen flex-col">
      <div className="flex-1 relative">
        <MaritimeMap provider={provider} onSelectVessel={setSelectedMmsi} />
        <VesselIntelligenceDrawer
          mmsi={selectedMmsi}
          provider={provider}
          onClose={() => setSelectedMmsi(null)}
        />
      </div>
    </main>
  )
}
