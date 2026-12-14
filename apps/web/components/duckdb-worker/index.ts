"use client"

import { useEffect, useRef, useState } from "react"

import * as duckdbModule from "@duckdb/duckdb-wasm"

interface DuckDBDatabase {
  exec(sql: string): Promise<void>
  query<T>(sql: string, params?: unknown[]): Promise<T[]>
  open(): Promise<void>
  close(): Promise<void>
}

interface DuckDBWasmApi {
  getWasmBundle(workerUrl: string, wasmUrl: string): Promise<unknown>
  manualInstall(bundle: unknown): Promise<void>
  createAsyncWorkerDB(worker: Worker): Promise<DuckDBDatabase>
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const duckdb = duckdbModule as unknown as DuckDBWasmApi

const WORKER_URL = new URL("@duckdb/duckdb-wasm/dist/duckdb-browser-mvp.worker.js", import.meta.url).href
const WASM_URL = new URL("@duckdb/duckdb-wasm/dist/duckdb-mvp.wasm", import.meta.url).href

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
 */
export class DuckDBWorker {
  private readonly options: Required<DuckDBWorkerOptions>
  private worker: Worker | null = null
  private db: {
    exec(sql: string): Promise<void>
    query<T>(sql: string, params?: any[]): Promise<T[]>
    open(): Promise<void>
    close(): Promise<void>
  } | null = null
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

      const bundle = await duckdb.getWasmBundle(WORKER_URL, WASM_URL)
      await duckdb.manualInstall(bundle)

      const worker = new Worker(WORKER_URL, { type: "module" })
      this.worker = worker

      this.db = await duckdb.createAsyncWorkerDB(worker)
      await this.db.open()

      this.initialized = true
    })()

    return this.initPromise
  }

  /** Execute a SQL query against the in-memory DuckDB instance. */
  async exec(sql: string): Promise<void> {
    await this.initialize()
    if (!this.db) throw new Error("DuckDB database not initialized")
    await this.db.exec(sql)
  }

  /** Execute a SQL query and return rows as an array of objects. */
  async query<T extends Record<string, unknown>>(sql: string, params?: unknown[]): Promise<T[]> {
    await this.initialize()
    if (!this.db) throw new Error("DuckDB database not initialized")
    const result = await this.db.query<T>(sql, params ?? [])
    return result
  }

  /** Close the database and terminate the worker. */
  async close(): Promise<void> {
    if (this.db) {
      await this.db.close()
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
