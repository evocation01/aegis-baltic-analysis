Phase 5: FastAPI Backend, Static Showcase Exporter & Next.js MapLibre/deck.gl Command UI
Objective: Expose contract-first typed APIs, export a static Baltic showcase (< 50 MB) for zero-cost Vercel deployment, and implement the WebGL maritime intelligence dashboard.
Target Modules: apps/api/src/api/routers/{vessels,alerts,cables,sar,ownership}.py, packages/ml/src/ml/exporter.py, apps/web/components/maritime-map/, apps/web/components/vessel-dossier/, apps/web/lib/data-source.ts.
Technical Specifications:
Contract-First FastAPI Endpoints: Implement fully typed routes (/vessels, /tracks/{mmsi}, /alerts, /cables, /sar/{event_id}, /ownership/{imo}) backed by Pydantic models. Export openapi.json offline and generate a client SDK in apps/web/lib/api-client/ using @hey-api/openapi-ts.
Static Showcase Exporter: Bundle curated incident slices into apps/web/public/data/ under a strict 50 MB total footprint: tracks.parquet, alerts.parquet, cables.parquet, ownership.json, and optimized, georeferenced Sentinel-1 SAR PNG chips.
Dual-Mode Data Client: If NEXT_PUBLIC_API_URL is omitted, query public/data/*.parquet using an in-browser DuckDB-WASM Web Worker (enforcing 2 GiB memory and 500k feature safety bounds). When defined, route queries through the generated API client.
WebGL Mapping Dashboard: Integrate MapLibre GL JS with deck.gl layers:
TripsLayer: Visualizes temporal vessel trajectories.
PathLayer: Renders EMODnet subsea infrastructure and 2-nm safety corridors.
BitmapLayer: Overlays Sentinel-1 SAR amplitude chips.
ScatterplotLayer: Highlights dark vessel candidates and STS encounter nodes.
Wrap the mapping viewport using next/dynamic(..., { ssr: false }) to avoid SSR hydration mismatches.
Interactive Analysis & Attribution: Include temporal playback controls, risk-severity filtering, and a collapsible Vessel Intelligence Drawer displaying NFA likelihood curves, SAR detection overlays, and multi-hop corporate trees. Display required CC BY 4.0 attributions in the footer for Fintraffic / digitraffic.fi and EMODnet Human Activities / Cogea Srl.
Definition of Done: Frontend builds without TypeScript errors (pnpm --dir apps/web build). Static deployment runs on Vercel Free Tier using DuckDB-WASM without a live backend. Playwright tests verify map rendering, alert filtering, and drawer interaction.
