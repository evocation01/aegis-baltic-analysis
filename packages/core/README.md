# packages/core

Core utilities shared across the monorepo:

- **Device selection** (`device.py`): Strict `DeviceSpec` resolving MPS (Apple Silicon), CUDA (Linux cloud), or CPU with explicit preference ordering and availability validation.
- **Finite-loss assertions** (`loss.py`): Lightweight `assert_finite_loss` that detaches tensors before inspection to prevent computation graph memory leaks.
- **DuckDB bounded-memory helper** (`duckdb.py`): `DuckDBConnection` context manager with hard memory limit (default 6 GB) suitable for Apple Silicon 16 GB RAM and bounded cloud environments.

## Dependencies

- `duckdb>=1.2.0,<2.0.0`
- `torch>=2.15.0,<3.0.0` (macOS: standard PyPI MPS wheel; Linux CUDA: from https://download.pytorch.org/whl/cu124)

## Testing

```bash
uv run pytest packages/core/tests -v
```
