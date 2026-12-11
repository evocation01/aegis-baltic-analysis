# apps/web

Next.js App Router frontend for the Aegis Baltic Analysis monorepo.

## Overview

- Next.js App Router with React 19 and TypeScript strict mode
- Tailwind CSS v4 via PostCSS
- `@hey-api/openapi-ts` client generation consuming `openapi.json`
- Lazy-loaded DuckDB-WASM Web Worker wrapper with upfront feature/memory guardrails

## Key directories

- `app/` - App Router pages and layouts (`page.tsx`, `layout.tsx`, `globals.css`)
- `components/duckdb-worker/` - DuckDB-WASM Web Worker wrapper with guardrails
- `lib/` - Generated OpenAPI client (via `@hey-api/openapi-ts`)
- `public/` - Static assets

## Setup

```bash
pnpm install
pnpm generate:client   # generate OpenAPI client from ../api/openapi.json
```

## Build

```bash
pnpm build
pnpm start
```
