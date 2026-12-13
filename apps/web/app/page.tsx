"use client"

import { useEffect, useState } from "react"
import type { ReactElement } from "react"

export default function HomePage(): ReactElement {
  const [device, setDevice] = useState<string>("unknown")
  const [memory, setMemory] = useState<number | null>(null)

  useEffect(() => {
    const check = () => {
      const mem = (globalThis as { memory?: { jsHeapSizeLimit?: number } }).memory
      setMemory(mem?.jsHeapSizeLimit ?? null)
      setDevice(typeof navigator !== "undefined" ? navigator.platform : "unknown")
    }
    check()
  }, [])

  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-4">
      <div className="max-w-2xl w-full bg-card rounded-xl border border-border p-6 shadow-sm">
        <h1 className="text-2xl font-semibold">Aegis Baltic Analysis</h1>
        <p className="mt-2 text-muted-foreground">
          Data science and intelligence application - Next.js App Router frontend
        </p>
        <div className="mt-6 grid grid-cols-2 gap-4">
          <div className="p-3 rounded border border-border">
            <div className="text-xs text-muted-foreground uppercase tracking-wider">Platform</div>
            <div className="font-mono text-sm">{device}</div>
          </div>
          <div className="p-3 rounded border border-border">
            <div className="text-xs text-muted-foreground uppercase tracking-wider">Heap limit (bytes)</div>
            <div className="font-mono text-sm">{memory?.toLocaleString() ?? "n/a"}</div>
          </div>
        </div>
      </div>
    </main>
  )
}
