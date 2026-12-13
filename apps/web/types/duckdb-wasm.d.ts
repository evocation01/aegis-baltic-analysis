declare module "duckdb-wasm" {
  interface DuckDBWasmModule {
    getWasmBundle(workerUrl: string, wasmUrl: string): Promise<any>;
    manualInstall(bundle: any): Promise<void>;
    createAsyncWorkerDB(worker: Worker): any;
    exec(sql: string): Promise<void>;
    query<T>(sql: string, params?: any[]): Promise<T[]>;
  }
  interface DuckDBDatabase {
    exec(sql: string): Promise<void>;
    query<T>(sql: string, params?: any[]): Promise<T[]>;
    open(): Promise<void>;
    close(): Promise<void>;
  }
  interface DuckDBWasmModule {
    getWasmBundle(workerUrl: string, wasmUrl: string): Promise<any>;
    manualInstall(bundle: any): Promise<void>;
    createAsyncWorkerDB(worker: Worker): Promise<DuckDBDatabase>;
    exec(sql: string): Promise<void>;
    query<T>(sql: string, params?: any[]): Promise<T[]>;
  }
  const module: DuckDBWasmModule;
  export default module;
}