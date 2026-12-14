import { describe, it, expect, vi, beforeEach, afterEach } from "vitest"
import { renderHook, act } from "@testing-library/react"
import { DuckDBWorker, useDuckDB } from "./index"

const { fakeDb } = vi.hoisted(() => ({
  fakeDb: {
    exec: vi.fn(async (): Promise<void> => {}),
    query: vi.fn(async (): Promise<unknown[]> => []),
    open: vi.fn(async (): Promise<void> => {}),
    close: vi.fn(async (): Promise<void> => {}),
  },
}))

const { getWasmBundle, manualInstall, createAsyncWorkerDB } = vi.hoisted(() => ({
  getWasmBundle: vi.fn(async (): Promise<unknown> => ({})),
  manualInstall: vi.fn(async (): Promise<void> => {}),
  createAsyncWorkerDB: vi.fn(async (): Promise<typeof fakeDb> => fakeDb),
}))

vi.mock("@duckdb/duckdb-wasm", () => ({
  getWasmBundle,
  manualInstall,
  createAsyncWorkerDB,
}))

class FakeBrowserWorker {
  static instances: FakeBrowserWorker[] = []
  terminate = vi.fn()
  constructor() {
    FakeBrowserWorker.instances.push(this)
  }
}


beforeEach(() => {
  vi.clearAllMocks()
  FakeBrowserWorker.instances = []
  globalThis.Worker = FakeBrowserWorker as unknown as typeof Worker
  globalThis.indexedDB = {} as unknown as IDBFactory
  globalThis.WebAssembly = { validate: vi.fn(() => true) } as unknown as typeof WebAssembly
})

afterEach(() => {
  globalThis.Worker = undefined as unknown as typeof Worker
  globalThis.indexedDB = undefined as unknown as IDBFactory
  globalThis.WebAssembly = undefined as unknown as typeof WebAssembly
  vi.restoreAllMocks()
})

describe("DuckDBWorker constructor and validateMemoryLimit", () => {
  it("accepts a valid memory limit", () => {
    const w = new DuckDBWorker({ memoryLimit: "6GB" })
    expect(w.memoryLimit).toBe("6GB")
  })

  it("defaults the memory limit to 6GB", () => {
    const w = new DuckDBWorker()
    expect(w.memoryLimit).toBe("6GB")
  })

  it("accepts the lower guardrail 2GB", () => {
    const w = new DuckDBWorker({ memoryLimit: "2GB" })
    expect(w.memoryLimit).toBe("2GB")
  })

  it("accepts the upper guardrail 8GB", () => {
    const w = new DuckDBWorker({ memoryLimit: "8GB" })
    expect(w.memoryLimit).toBe("8GB")
  })

  it("rejects an invalid memory limit format", () => {
    expect(() => new DuckDBWorker({ memoryLimit: "abc" })).toThrow(
      "Invalid memory limit: abc. Expected format like '6GB' or '1024MB'",
    )
  })

  it("rejects a memory limit below the minimum", () => {
    expect(() => new DuckDBWorker({ memoryLimit: "1GB" })).toThrow(
      "Memory limit 1GB outside guardrails [2GB, 8GB]",
    )
  })

  it("rejects a memory limit above the maximum", () => {
    expect(() => new DuckDBWorker({ memoryLimit: "16GB" })).toThrow(
      "Memory limit 16GB outside guardrails [2GB, 8GB]",
    )
  })

  it("rejects an MB memory limit below the minimum", () => {
    expect(() => new DuckDBWorker({ memoryLimit: "1MB" })).toThrow(
      "Memory limit 1MB outside guardrails [2GB, 8GB]",
    )
  })

  it("starts uninitialized", () => {
    const w = new DuckDBWorker()
    expect(w.isInitialized).toBe(false)
  })
})

describe("DuckDBWorker.isSupported", () => {
  it("returns true when Worker, IndexedDB and WebAssembly are available", async () => {
    await expect(DuckDBWorker.isSupported()).resolves.toBe(true)
  })

  it("returns false when Worker is missing", async () => {
    globalThis.Worker = undefined as unknown as typeof Worker
    await expect(DuckDBWorker.isSupported()).resolves.toBe(false)
  })

  it("returns false when IndexedDB is missing", async () => {
    globalThis.indexedDB = undefined as unknown as IDBFactory
    await expect(DuckDBWorker.isSupported()).resolves.toBe(false)
  })

  it("returns false when WebAssembly.validate is missing", async () => {
    globalThis.WebAssembly = {} as unknown as typeof WebAssembly
    await expect(DuckDBWorker.isSupported()).resolves.toBe(false)
  })

  it("returns false when WebAssembly is missing entirely", async () => {
    globalThis.WebAssembly = undefined as unknown as typeof WebAssembly
    await expect(DuckDBWorker.isSupported()).resolves.toBe(false)
  })

  it("returns false when feature detection throws", async () => {
    Object.defineProperty(globalThis, "indexedDB", {
      configurable: true,
      get() {
        throw new Error("poisoned getter")
      },
    })
    try {
      await expect(DuckDBWorker.isSupported()).resolves.toBe(false)
    } finally {
      Object.defineProperty(globalThis, "indexedDB", {
        configurable: true,
        writable: true,
        value: {},
      })
    }
  })
})

describe("DuckDBWorker.initialize", () => {
  it("installs the wasm bundle, opens the database and marks initialized", async () => {
    const w = new DuckDBWorker()
    await w.initialize()
    expect(getWasmBundle).toHaveBeenCalledTimes(1)
    expect(manualInstall).toHaveBeenCalledTimes(1)
    expect(createAsyncWorkerDB).toHaveBeenCalledTimes(1)
    expect(fakeDb.open).toHaveBeenCalledTimes(1)
    expect(w.isInitialized).toBe(true)
  })

  it("returns early on the second initialize call", async () => {
    const w = new DuckDBWorker()
    await w.initialize()
    await w.initialize()
    expect(createAsyncWorkerDB).toHaveBeenCalledTimes(1)
  })

  it("reuses an in-flight initPromise", async () => {
    const w = new DuckDBWorker()
    const first = w.initialize()
    const second = w.initialize()
    await Promise.all([first, second])
    expect(createAsyncWorkerDB).toHaveBeenCalledTimes(1)
  })

  it("throws when the browser is unsupported", async () => {
    globalThis.indexedDB = undefined as unknown as IDBFactory
    const w = new DuckDBWorker()
    await expect(w.initialize()).rejects.toThrow(/not supported in this browser/)
  })
})

describe("DuckDBWorker.exec", () => {
  it("executes SQL after initializing", async () => {
    const w = new DuckDBWorker()
    await w.exec("CREATE TABLE t(x)")
    expect(fakeDb.exec).toHaveBeenCalledWith("CREATE TABLE t(x)")
  })

  it("throws when the database handle is missing", async () => {
    const w = new DuckDBWorker()
    const internal = w as unknown as { initialized: boolean; db: unknown }
    internal.initialized = true
    internal.db = null
    await expect(w.exec("SELECT 1")).rejects.toThrow("DuckDB database not initialized")
  })
})

describe("DuckDBWorker.query", () => {
  it("runs a query and returns rows with empty params by default", async () => {
    const w = new DuckDBWorker()
    fakeDb.query.mockResolvedValueOnce([{ x: 1 }])
    const rows = await w.query<{ x: number }>("SELECT x FROM t")
    expect(fakeDb.query).toHaveBeenCalledWith("SELECT x FROM t", [])
    expect(rows).toEqual([{ x: 1 }])
  })

  it("passes params when provided", async () => {
    const w = new DuckDBWorker()
    fakeDb.query.mockResolvedValueOnce([])
    await w.query("SELECT x FROM t WHERE x = ?", [1])
    expect(fakeDb.query).toHaveBeenCalledWith("SELECT x FROM t WHERE x = ?", [1])
  })

  it("throws when the database handle is missing", async () => {
    const w = new DuckDBWorker()
    const internal = w as unknown as { initialized: boolean; db: unknown }
    internal.initialized = true
    internal.db = null
    await expect(w.query("SELECT 1")).rejects.toThrow("DuckDB database not initialized")
  })
})

describe("DuckDBWorker.close", () => {
  it("closes the database and terminates the worker", async () => {
    const w = new DuckDBWorker()
    await w.initialize()
    const workerInstance = FakeBrowserWorker.instances[0]
    await w.close()
    expect(fakeDb.close).toHaveBeenCalledTimes(1)
    expect(workerInstance.terminate).toHaveBeenCalledTimes(1)
    expect(w.isInitialized).toBe(false)
  })

  it("skips db.close when the database handle is missing", async () => {
    const w = new DuckDBWorker()
    const internal = w as unknown as { initialized: boolean; db: unknown }
    internal.initialized = true
    internal.db = null
    await w.close()
    expect(fakeDb.close).not.toHaveBeenCalled()
  })

  it("skips worker termination when no worker exists", async () => {
    const w = new DuckDBWorker()
    await w.close()
    expect(FakeBrowserWorker.instances).toHaveLength(0)
  })
})

describe("useDuckDB", () => {
  const flush = async () => {
    await act(async () => {})
    await act(async () => {})
  }

  it("initializes a DuckDBWorker and exposes it", async () => {
    const { result } = renderHook(() => useDuckDB())
    await flush()
    expect(result.current.db).toBeInstanceOf(DuckDBWorker)
    expect(result.current.error).toBeNull()
    expect(result.current.loading).toBe(false)
  })

  it("sets an error when the browser is unsupported", async () => {
    globalThis.indexedDB = undefined as unknown as IDBFactory
    const { result } = renderHook(() => useDuckDB())
    await flush()
    expect(result.current.db).toBeNull()
    expect(result.current.error).toBeInstanceOf(Error)
    expect(result.current.loading).toBe(false)
  })

  it("closes the database on unmount", async () => {
    const { result, unmount } = renderHook(() => useDuckDB())
    await flush()
    expect(result.current.db).not.toBeNull()
    unmount()
    expect(fakeDb.close).toHaveBeenCalled()
  })

  it("skips state updates when unmounted while initializing", async () => {
    let resolveDb!: (value: typeof fakeDb) => void
    createAsyncWorkerDB.mockImplementationOnce(
      () =>
        new Promise<typeof fakeDb>((resolve) => {
          resolveDb = resolve
        }),
    )
    const { result, unmount } = renderHook(() => useDuckDB())
    await act(async () => {})
    unmount()
    await act(async () => {
      resolveDb(fakeDb)
      await Promise.resolve()
    })
    expect(result.current.db).toBeNull()
    expect(result.current.loading).toBe(true)
  })

  it("wraps non-Error failures in an Error", async () => {
    createAsyncWorkerDB.mockImplementationOnce(async () => {
      throw "boom"
    })
    const { result } = renderHook(() => useDuckDB())
    await flush()
    expect(result.current.error).toBeInstanceOf(Error)
    expect((result.current.error as Error).message).toBe("boom")
  })

  it("skips error state when unmounted before failure", async () => {
    let rejectDb!: (reason: unknown) => void
    createAsyncWorkerDB.mockImplementationOnce(
      () =>
        new Promise<typeof fakeDb>((_, reject) => {
          rejectDb = reject
        }),
    )
    const { result, unmount } = renderHook(() => useDuckDB())
    await act(async () => {})
    unmount()
    await act(async () => {
      rejectDb(new Error("late failure"))
      await Promise.resolve()
    })
    expect(result.current.error).toBeNull()
  })
})
