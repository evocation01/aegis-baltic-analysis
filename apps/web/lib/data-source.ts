/** @format */

export interface TrackRecord {
  timestamp: string
  lat: number
  lon: number
  sog: number
  cog: number
  mmsi: number
}

export interface AlertRecord {
  id: string
  type: string
  start_date: string
  end_date: string
}

export interface CableRecord {
  id: string
  name: string
  kind: string
  lon: number
  lat: number
}

export interface OwnershipRecord {
  imo: string
  name: string
  owner_lei: string
}

export interface SarChipInfo {
  chip_id: string
  lon: number
  lat: number
  dt: string
  crs: string
  chip_size: number
  backscatter_db: number
}

export type DataProviderMode = "duckdb-wasm" | "api-client"

export interface DataProvider {
  readonly mode: DataProviderMode

  /** Vessel tracks */
  getTracks(): Promise<TrackRecord[]>

  /** Alert records (cable proximity, STS, etc) */
  getAlerts(): Promise<AlertRecord[]>

  /** EMODnet cable infrastructure */
  getCables(): Promise<CableRecord[]>

  /** Corporate ownership tree (LEI lookups) */
  getOwnership(imo?: string): Promise<OwnershipRecord[]>

  /** SAR amplitude chip metadata */
  getSarChips(): Promise<SarChipInfo[]>
}

import { DuckDBWorker } from "../components/duckdb-worker/index"
import { client } from "./api-client/client.gen"

const API_URL = process.env.NEXT_PUBLIC_API_URL

export class UnifiedDataProvider implements DataProvider {
  readonly mode: DataProviderMode

  constructor() {
    const apiUrl = process.env.NEXT_PUBLIC_API_URL
    if (apiUrl) {
      client.setConfig({ baseUrl: apiUrl })
      this.mode = "api-client"
    } else {
      this.mode = "duckdb-wasm"
    }
  }

  private _duckDb: DuckDBWorker | null = null
  private _duckDbPromise: Promise<DuckDBWorker> | null = null

  private async getDuckDb(): Promise<DuckDBWorker> {
    if (this._duckDb) return this._duckDb
    if (!this._duckDbPromise) {
      this._duckDbPromise = (async () => {
        const db = new DuckDBWorker()
        await db.initialize()
        await db.registerFiles()
        this._duckDb = db
        return db
      })()
    }
    return this._duckDbPromise
  }

  private async queryDuckDb(sql: string): Promise<unknown[]> {
    const db = await this.getDuckDb()
    // DuckDBWorker.query requires T extends Record<string, unknown>
    // Cast through unknown to bypass strict constraint
    return await (db.query<any>(sql) as unknown as Promise<unknown[]>)
  }

  async getTracks(): Promise<TrackRecord[]> {
    if (this.mode === "api-client") {
      const result = await fetch(`${API_URL}/vessels`)
      return (await result.json()) as TrackRecord[]
    }
    return (await this.queryDuckDb(
      "SELECT timestamp, lat::double, lon::double, sog::double, cog::double, mmsi::bigint FROM read_parquet('/data/tracks.parquet')",
    )) as TrackRecord[]
  }

  async getAlerts(): Promise<AlertRecord[]> {
    if (this.mode === "api-client") {
      const result = await fetch(`${API_URL}/alerts`)
      return (await result.json()) as AlertRecord[]
    }
    return (await this.queryDuckDb(
      "SELECT id, type, start_date::varchar, end_date::varchar FROM read_parquet('/data/alerts.parquet')",
    )) as AlertRecord[]
  }

  async getCables(): Promise<CableRecord[]> {
    if (this.mode === "api-client") {
      const result = await fetch(`${API_URL}/cables`)
      return (await result.json()) as CableRecord[]
    }
    return (await this.queryDuckDb(
      "SELECT id, name, kind FROM read_parquet('/data/cables.parquet')",
    )) as CableRecord[]
  }

  async getOwnership(imo?: string): Promise<OwnershipRecord[]> {
    if (this.mode === "api-client") {
      const url = imo ? `${API_URL}/ownership/${imo}` : `${API_URL}/ownership`
      const result = await fetch(url)
      const data = (await result.json()) as OwnershipRecord[]
      return imo ? data.filter((o) => o.imo === imo) : data
    }
    const sql = imo
      ? `SELECT imo, name, owner_lei FROM read_json_auto('/data/ownership.json') WHERE imo = '${imo}'`
      : `SELECT imo, name, owner_lei FROM read_json_auto('/data/ownership.json')`
    return (await this.queryDuckDb(sql)) as OwnershipRecord[]
  }

  async getSarChips(): Promise<SarChipInfo[]> {
    return (await this.queryDuckDb(
      "SELECT chip_id, lon::double, lat::double, dt, crs, chip_size::bigint, backscatter_db::double FROM read_json_auto('/data/sar_chips/*.json')",
    )) as SarChipInfo[]
  }
}