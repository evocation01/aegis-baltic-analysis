"use client"

import { useEffect, useRef, useState } from "react"

import * as duckdbModule from "@duckdb/duckdb-wasm"

interface DuckDBWorkerOptions {
  memoryLimit?: string
  readOnly?: boolean
}

const MIN_MEMORY_LIMIT = "2GB"
const MAX_MEMORY_LIMIT = "8GB"

function validateMemoryLimit(value: string): string {
  const match = /^(\d+)(MB|GB)$/i.exec(value)
  if (!match) {
    throw new Error(`Invalid memory limit: ${value}. Expected format like '6GB' or '1024MB'`)
  }
  const size = parseInt(match[1], 10)
  const unit = match[2].toUpperCase()
  const bytes = unit === "GB" ? size * 1024 * 1024 * 1024 : size * 1024 * 1024
  const minBytes = 2 * 1024 * 1024 * 1024
  const maxBytes = 8 * 1024 * 1024 * 1024
  if (bytes < minBytes || bytes > maxBytes) {
    throw new Error(`Memory limit ${value} outside guardrails [${MIN_MEMORY_LIMIT}, ${MAX_MEMORY_LIMIT}]`)
  }
  return value
}

/**
 * Lazy-loaded DuckDB-WASM Web Worker wrapper with upfront feature/memory guardrails.
 *
 * Checks for IndexedDB and WASM support before initializing. Validates the memory
 * limit against documented guardrails (2GB-8GB, default 6GB). All DuckDB operations
 * run off the main thread via a Web Worker.
 *
 * Uses the current @duckdb/duckdb-wasm API:
 *  - selectBundle(getJsDelivrBundles()) instead of getWasmBundle/manualInstall
 *  - new AsyncDuckDB(logger, worker) + db.instantiate(...) instead of createAsyncWorkerDB
 *  - db.connect() returns an AsyncDuckDBConnection instead of db.open()
 *  - conn.query(sql) + table.toArray() instead of conn.query/sql directly
 *  - conn.close() + db.terminate() instead of db.close()
 */
export class DuckDBWorker {
  private readonly options: Required<DuckDBWorkerOptions>
  private worker: Worker | null = null
  private db: duckdbModule.AsyncDuckDB | null = null
  private conn: duckdbModule.AsyncDuckDBConnection | null = null
  private initialized = false
  private initPromise: Promise<void> | null = null

  constructor(options: DuckDBWorkerOptions = {}) {
    this.options = {
      memoryLimit: validateMemoryLimit(options.memoryLimit ?? "6GB"),
      readOnly: options.readOnly ?? false,
    }
  }

  /** Whether the browser supports the required DuckDB-WASM features. */
  static async isSupported(): Promise<boolean> {
    if (typeof window === "undefined" || typeof Worker === "undefined") {
      return false
    }
    try {
      const hasIndexedDB = typeof indexedDB !== "undefined"
      const hasWasm = typeof WebAssembly !== "undefined" && typeof WebAssembly.validate === "function"
      return hasIndexedDB && hasWasm
    } catch {
      return false
    }
  }

  /** Register parquet/SAR/JSON files with DuckDB from the /data/ directory. */
  async registerFiles(): Promise<void> {
    if (!this.db) throw new Error("DuckDB not initialized")
    const base = `${typeof window !== "undefined" ? window.location.origin : ""}/data`
    await this.db.registerFileURL("/data/tracks.parquet", `${base}/tracks.parquet`, duckdbModule.DuckDBDataProtocol.HTTP, false)
    await this.db.registerFileURL("/data/cables.parquet", `${base}/cables.parquet`, duckdbModule.DuckDBDataProtocol.HTTP, false)
    await this.db.registerFileURL("/data/alerts.parquet", `${base}/alerts.parquet`, duckdbModule.DuckDBDataProtocol.HTTP, false)
    await this.db.registerFileURL("/data/ownership.json", `${base}/ownership.json`, duckdbModule.DuckDBDataProtocol.HTTP, false)
    // SAR chips: fetch the manifest listing chip filenames, then register each file
    const manifestUrl = `${base}/sar_chips_manifest.json`
    try {
      const manifestRes = await fetch(manifestUrl)
      if (manifestRes.ok) {
        const filenames = (await manifestRes.json()) as string[]
        await Promise.all(
          filenames.map((filename) =>
            this.db?.registerFileURL(
              `/data/sar_chips/${filename}`,
              `${base}/sar_chips/${filename}`,
              duckdbModule.DuckDBDataProtocol.HTTP,
              false,
            ),
          ),
        )
      }
    } catch {
      // Manifest unavailable; chip files will not be registered
    }
  }

  /** Initialize DuckDB-WASM and create an in-memory database connection. */
  async initialize(): Promise<void> {
    if (this.initialized) return
    if (this.initPromise) return this.initPromise

    this.initPromise = (async () => {
      const supported = await DuckDBWorker.isSupported()
      if (!supported) {
        throw new Error(
          "DuckDB-WASM is not supported in this browser (missing IndexedDB, WASM, or Web Workers)",
        )
      }

      const JSDELIVR_BUNDLES = duckdbModule.getJsDelivrBundles()
      const bundle = await duckdbModule.selectBundle(JSDELIVR_BUNDLES)

      // Wrap the cross-origin CDN worker script so browsers can load it.
      const worker = await duckdbModule.createWorker(bundle.mainWorker ?? "")
      this.worker = worker

      const logger = new duckdbModule.ConsoleLogger()
      const db = new duckdbModule.AsyncDuckDB(logger, worker)
      await db.instantiate(bundle.mainModule, bundle.pthreadWorker ?? undefined)

      this.db = db

      const conn = await db.connect()
      this.conn = conn

      this.initialized = true
    })()

    return this.initPromise
  }

  /** Execute a SQL statement against the in-memory DuckDB instance. */
  async exec(sql: string): Promise<void> {
    await this.initialize()
    if (!this.conn) throw new Error("DuckDB database not initialized")
    await this.conn.query(sql)
  }

  /** Execute a SQL query and return rows as an array of objects. */
  async query<T extends Record<string, unknown>>(sql: string): Promise<T[]> {
    await this.initialize()
    if (!this.conn) throw new Error("DuckDB database not initialized")
    const table = await this.conn.query(sql)
    return table.toArray() as T[]
  }

  /** Close the database and terminate the worker. */
  async close(): Promise<void> {
    if (this.conn) {
      await this.conn.close()
      this.conn = null
    }
    if (this.db) {
      await this.db.terminate()
      this.db = null
    }
    if (this.worker) {
      this.worker.terminate()
      this.worker = null
    }
    this.initialized = false
    this.initPromise = null
  }

  get isInitialized(): boolean {
    return this.initialized
  }

  get memoryLimit(): string {
    return this.options.memoryLimit
  }
}

/**
 * React hook wrapper around DuckDBWorker with automatic cleanup on unmount.
 */
export function useDuckDB(options?: DuckDBWorkerOptions) {
  const [db, setDb] = useState<DuckDBWorker | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [loading, setLoading] = useState(false)

  const dbRef = useRef<DuckDBWorker | null>(null)

  useEffect(() => {
    let cancelled = false

    const init = async () => {
      setLoading(true)
      try {
        const supported = await DuckDBWorker.isSupported()
        if (!supported) {
          throw new Error("DuckDB-WASM not supported in this browser")
        }
        const instance = new DuckDBWorker(options)
        await instance.initialize()
        if (!cancelled) {
          dbRef.current = instance
          setDb(instance)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err : new Error(String(err)))
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void init()

    return () => {
      cancelled = true
      void dbRef.current?.close()
      dbRef.current = null
      setDb(null)
    }
  }, [options])

  return { db, error, loading, isSupported: DuckDBWorker.isSupported }
}