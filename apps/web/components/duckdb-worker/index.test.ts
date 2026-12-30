import { describe, it, expect, vi, beforeEach, afterEach } from "vitest"
import { renderHook, act } from "@testing-library/react"
import { DuckDBWorker, useDuckDB } from "./index"

class FakeBrowserWorker {
  static instances: { terminate: ReturnType<typeof vi.fn> }[] = []
  terminate = vi.fn()
  constructor() {
    FakeBrowserWorker.instances.push(this as unknown as { terminate: ReturnType<typeof vi.fn> })
  }
}

const { duckdb, state } = vi.hoisted(() => {
  class ConsoleLogger {}

  class FakeAsyncDuckDB {
    instantiate = vi.fn(async () => {})
    connect = vi.fn(async () => conn)
    registerFileURL = vi.fn(async () => {})
    terminate = vi.fn(async () => {})
  }

  const state = {
    conn: null as {
      query: ReturnType<typeof vi.fn>
      close: ReturnType<typeof vi.fn>
    } | null,
    db: null as {
      instantiate: ReturnType<typeof vi.fn>
      connect: ReturnType<typeof vi.fn>
      registerFileURL: ReturnType<typeof vi.fn>
      terminate: ReturnType<typeof vi.fn>
    } | null,
  }

  const conn = {
    query: vi.fn(async () => ({ toArray: () => [] })),
    close: vi.fn(async () => {}),
  }
  const db = new FakeAsyncDuckDB()

  const DuckDBModule = {
    getJsDelivrBundles: vi.fn(() => ({
      mvp: { mainModule: "mvp.js", mainWorker: "mvp.js" },
    })),
    selectBundle: vi.fn(async () => ({
      mainModule: "mvp.js",
      mainWorker: "mvp.js",
      pthreadWorker: null,
    })),
    createWorker: vi.fn(async () => new FakeBrowserWorker()),
    AsyncDuckDB: vi.fn(function AsyncDuckDB() {
      return db
    }),
    ConsoleLogger,
    DuckDBDataProtocol: {
      BUFFER: 0,
      NODE_FS: 1,
      BROWSER_FILEREADER: 2,
      BROWSER_FSACCESS: 3,
      HTTP: 4,
      S3: 5,
    },
  }

  state.conn = conn
  state.db = db
  return { duckdb: DuckDBModule, state }
})

vi.mock("@duckdb/duckdb-wasm", () => ({
  getJsDelivrBundles: duckdb.getJsDelivrBundles,
  selectBundle: duckdb.selectBundle,
  createWorker: duckdb.createWorker,
  AsyncDuckDB: duckdb.AsyncDuckDB,
  ConsoleLogger: duckdb.ConsoleLogger,
  DuckDBDataProtocol: duckdb.DuckDBDataProtocol,
}))

beforeEach(() => {
  FakeBrowserWorker.instances = []
  vi.clearAllMocks()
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
  it("selects the bundle, creates the worker, opens the database and marks initialized", async () => {
    const w = new DuckDBWorker()
    await w.initialize()
    expect(duckdb.selectBundle).toHaveBeenCalledTimes(1)
    expect(duckdb.createWorker).toHaveBeenCalledTimes(1)
    expect(duckdb.AsyncDuckDB).toHaveBeenCalledTimes(1)
    expect(state.db?.instantiate).toHaveBeenCalledTimes(1)
    expect(state.db?.connect).toHaveBeenCalledTimes(1)
    expect(w.isInitialized).toBe(true)
  })

  it("returns early on the second initialize call", async () => {
    const w = new DuckDBWorker()
    await w.initialize()
    await w.initialize()
    expect(duckdb.AsyncDuckDB).toHaveBeenCalledTimes(1)
  })

  it("reuses an in-flight initPromise", async () => {
    const w = new DuckDBWorker()
    const first = w.initialize()
    const second = w.initialize()
    await Promise.all([first, second])
    expect(duckdb.AsyncDuckDB).toHaveBeenCalledTimes(1)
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
    expect(state.conn?.query).toHaveBeenCalledWith("CREATE TABLE t(x)")
  })

  it("throws when the database handle is missing", async () => {
    const w = new DuckDBWorker()
    const internal = w as unknown as { initialized: boolean; conn: unknown }
    internal.initialized = true
    internal.conn = null
    await expect(w.exec("SELECT 1")).rejects.toThrow("DuckDB database not initialized")
  })
})

describe("DuckDBWorker.query", () => {
  it("runs a query and returns rows from the table", async () => {
    const w = new DuckDBWorker()
    const rows = [{ x: 1 }]
    const table = { toArray: () => rows }
    state.conn?.query.mockResolvedValueOnce(table)
    const result = await w.query<{ x: number }>("SELECT x FROM t")
    expect(state.conn?.query).toHaveBeenCalledWith("SELECT x FROM t")
    expect(result).toEqual(rows)
  })

  it("throws when the database handle is missing", async () => {
    const w = new DuckDBWorker()
    const internal = w as unknown as { initialized: boolean; conn: unknown }
    internal.initialized = true
    internal.conn = null
    await expect(w.query("SELECT 1")).rejects.toThrow("DuckDB database not initialized")
  })
})

describe("DuckDBWorker.close", () => {
  it("closes the connection, terminates the database and the worker", async () => {
    const w = new DuckDBWorker()
    await w.initialize()
    await w.close()
    expect(state.conn?.close).toHaveBeenCalledTimes(1)
    expect(state.db?.terminate).toHaveBeenCalledTimes(1)
    expect(FakeBrowserWorker.instances[0]?.terminate).toHaveBeenCalledTimes(1)
    expect(w.isInitialized).toBe(false)
  })

  it("skips conn.close when the connection handle is missing", async () => {
    const w = new DuckDBWorker()
    const internal = w as unknown as { initialized: boolean; conn: unknown }
    internal.initialized = true
    internal.conn = null
    await w.close()
    expect(state.conn?.close).not.toHaveBeenCalled()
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
    expect(state.conn?.close).toHaveBeenCalled()
  })

  it("wraps non-Error failures in an Error", async () => {
    duckdb.AsyncDuckDB.mockImplementationOnce(function AsyncDuckDB() {
      throw "boom"
    })
    const { result } = renderHook(() => useDuckDB())
    await flush()
    expect(result.current.error).toBeInstanceOf(Error)
    expect((result.current.error as Error).message).toBe("boom")
  })
})
