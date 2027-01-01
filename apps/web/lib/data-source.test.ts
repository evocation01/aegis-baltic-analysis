import { describe, it, expect, vi, beforeEach, afterEach } from "vitest"

const { duckdb, state } = vi.hoisted(() => {
  class ConsoleLogger {}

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
  const db = {
    instantiate: vi.fn(async () => {}),
    connect: vi.fn(async () => conn),
    registerFileURL: vi.fn(async () => {}),
    terminate: vi.fn(async () => {}),
  }

  const DuckDBModule = {
    getJsDelivrBundles: vi.fn(() => ({
      mvp: { mainModule: "mvp.js", mainWorker: "mvp.js" },
    })),
    selectBundle: vi.fn(async () => ({
      mainModule: "mvp.js",
      mainWorker: "mvp.js",
      pthreadWorker: null,
    })),
    createWorker: vi.fn(async () => ({ terminate: vi.fn() })),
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
  vi.clearAllMocks()
  globalThis.Worker = class {
    terminate = vi.fn()
  } as unknown as typeof Worker
  globalThis.indexedDB = {} as unknown as IDBFactory
  globalThis.WebAssembly = {
    validate: vi.fn(() => true),
  } as unknown as typeof WebAssembly
  globalThis.fetch = vi.fn()
})

afterEach(() => {
  globalThis.Worker = undefined as unknown as typeof Worker
  globalThis.indexedDB = undefined as unknown as IDBFactory
  globalThis.WebAssembly = undefined as unknown as typeof WebAssembly
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
})

describe("UnifiedDataProvider duckdb-wasm mode", () => {
  it("defaults to duckdb-wasm mode", async () => {
    const { UnifiedDataProvider } = await import("./data-source")
    const provider = new UnifiedDataProvider()
    expect(provider.mode).toBe("duckdb-wasm")
  })

  it("getTracks queries tracks.parquet", async () => {
    const { UnifiedDataProvider } = await import("./data-source")
    // Mock conn.query to return rows via toArray()
    state.conn!.query.mockResolvedValueOnce({ toArray: () => [{ timestamp: "2025-09-01T00:00:00Z", lat: 55.7, lon: 25.3, sog: 12.5, cog: 45.0, mmsi: 111111111 }] })
    const provider = new UnifiedDataProvider()
    const tracks = await provider.getTracks()
    expect(tracks).toHaveLength(1)
    expect(tracks[0].mmsi).toBe(111111111)
    const sql = state.conn!.query.mock.calls[0]?.[0] ?? ""
    expect(sql).toContain("read_parquet('/data/tracks.parquet')")
  })

  it("getTracks called twice reuses same DuckDB worker instance", async () => {
    const { UnifiedDataProvider } = await import("./data-source")
    state.conn!.query.mockResolvedValueOnce({ toArray: () => [{ timestamp: "2025-09-01T00:00:00Z", lat: 55.7, lon: 25.3, sog: 12.5, cog: 45.0, mmsi: 111111111 }] })
    const provider = new UnifiedDataProvider()
    await provider.getTracks()
    const firstCallCount = state.conn!.query.mock.calls.length
    await provider.getTracks()
    expect(state.conn!.query.mock.calls.length).toBe(firstCallCount + 1)
  })

  it("getAlerts queries alerts.parquet", async () => {
    const { UnifiedDataProvider } = await import("./data-source")
    state.conn!.query.mockResolvedValueOnce({ toArray: () => [{ id: "alert-1", type: "cable_proximity", start_date: "2025-01-01T00:00:00Z", end_date: "2025-12-31T23:59:59Z" }] })
    const provider = new UnifiedDataProvider()
    const alerts = await provider.getAlerts()
    expect(alerts).toHaveLength(1)
    expect(alerts[0].type).toBe("cable_proximity")
    const sql = state.conn!.query.mock.calls[0]?.[0] ?? ""
    expect(sql).toContain("read_parquet('/data/alerts.parquet')")
  })

  it("getCables queries cables.parquet", async () => {
    const { UnifiedDataProvider } = await import("./data-source")
    state.conn!.query.mockResolvedValueOnce({ toArray: () => [{ id: "cable-1", name: "Baltic Cable", kind: "telecom" }] })
    const provider = new UnifiedDataProvider()
    const cables = await provider.getCables()
    expect(cables).toHaveLength(1)
    expect(cables[0].kind).toBe("telecom")
    const sql = state.conn!.query.mock.calls[0]?.[0] ?? ""
    expect(sql).toContain("read_parquet('/data/cables.parquet')")
  })

  it("getOwnership filters by imo when provided", async () => {
    const { UnifiedDataProvider } = await import("./data-source")
    state.conn!.query.mockResolvedValueOnce({ toArray: () => [{ imo: "9001234", owner_lei: "549300ABCDEF123456" }] })
    const provider = new UnifiedDataProvider()
    const ownership = await provider.getOwnership("9001234")
    expect(ownership).toHaveLength(1)
    expect(ownership[0].imo).toBe("9001234")
    const sql = state.conn!.query.mock.calls[0]?.[0] ?? ""
    expect(sql).toContain("read_json_auto('/data/ownership.json')")
    expect(sql).toContain("WHERE imo = '9001234' OR mmsi = '9001234'")
  })

  it("getOwnership without imo returns all records", async () => {
    const { UnifiedDataProvider } = await import("./data-source")
    state.conn!.query.mockResolvedValueOnce({ toArray: () => [{ imo: "9001234", owner_lei: "549300ABCDEF123456" }] })
    const provider = new UnifiedDataProvider()
    const ownership = await provider.getOwnership()
    expect(ownership).toHaveLength(1)
    const sql = state.conn!.query.mock.calls[0]?.[0] ?? ""
    expect(sql).toContain("read_json_auto('/data/ownership.json')")
    expect(sql).not.toContain("WHERE imo =")
  })

  it("getSarChips queries sar_chips directory", async () => {
    const { UnifiedDataProvider } = await import("./data-source")
    state.conn!.query.mockResolvedValueOnce({ toArray: () => [{ chip_id: "chip_25.300_55.700", lon: 25.3, lat: 55.7, dt: "VV", crs: "EPSG:4326", chip_size: 256, backscatter_db: 10.5 }] })
    const provider = new UnifiedDataProvider()
    const chips = await provider.getSarChips()
    expect(chips).toHaveLength(1)
    expect(chips[0].dt).toBe("VV")
    const sql = state.conn!.query.mock.calls[0]?.[0] ?? ""
    expect(sql).toContain("read_json_auto('/data/sar_chips/*.json')")
  })
})

describe("UnifiedDataProvider api-client mode", () => {
  beforeEach(() => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", "http://localhost:8000")
    vi.resetModules()
  })

  it("getTracks uses fetch with API base URL", async () => {
    const fetchMock = globalThis.fetch as unknown as ReturnType<typeof vi.fn>
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => [
        { timestamp: "2025-09-01T00:00:00Z", lat: 55.7, lon: 25.3, sog: 12.5, cog: 45.0, mmsi: 111111111 },
      ],
    } as Response)

    const { UnifiedDataProvider } = await import("./data-source")
    const provider = new UnifiedDataProvider()
    expect(provider.mode).toBe("api-client")
    const tracks = await provider.getTracks()
    expect(tracks).toHaveLength(1)
    expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/vessels")
  })

  it("getAlerts uses fetch with API base URL", async () => {
    const fetchMock = globalThis.fetch as unknown as ReturnType<typeof vi.fn>
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => [
        { id: "alert-1", type: "cable_proximity", start_date: "2025-01-01T00:00:00Z", end_date: "2025-12-31T23:59:59Z" },
      ],
    } as Response)

    const { UnifiedDataProvider } = await import("./data-source")
    const provider = new UnifiedDataProvider()
    const alerts = await provider.getAlerts()
    expect(alerts).toHaveLength(1)
    expect(alerts[0].type).toBe("cable_proximity")
    expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/alerts")
  })

  it("getCables uses fetch with API base URL", async () => {
    const fetchMock = globalThis.fetch as unknown as ReturnType<typeof vi.fn>
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => [{ id: "cable-1", name: "Baltic Cable", kind: "telecom" }],
    } as Response)

    const { UnifiedDataProvider } = await import("./data-source")
    const provider = new UnifiedDataProvider()
    const cables = await provider.getCables()
    expect(cables).toHaveLength(1)
    expect(cables[0].kind).toBe("telecom")
    expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/cables")
  })

  it("getOwnership uses fetch with API base URL", async () => {
    const fetchMock = globalThis.fetch as unknown as ReturnType<typeof vi.fn>
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => [{ imo: "9001234", owner_lei: "549300ABCDEF123456" }],
    } as Response)

    const { UnifiedDataProvider } = await import("./data-source")
    const provider = new UnifiedDataProvider()
    const ownership = await provider.getOwnership("9001234")
    expect(ownership).toHaveLength(1)
    expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/ownership/9001234")
  })

  it("getOwnership without imo uses ownership base URL", async () => {
    const fetchMock = globalThis.fetch as unknown as ReturnType<typeof vi.fn>
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => [{ imo: "9001234", owner_lei: "549300ABCDEF123456" }],
    } as Response)

    const { UnifiedDataProvider } = await import("./data-source")
    const provider = new UnifiedDataProvider()
    const ownership = await provider.getOwnership()
    expect(ownership).toHaveLength(1)
    expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/ownership")
  })
})
