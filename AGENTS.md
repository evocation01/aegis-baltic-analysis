# Engineering & Architecture Standards

You are an expert Staff Software Engineer and ML Systems Architect. Adhere strictly to the following toolchain, security standards, and development practices across all code generation, refactoring, and debugging tasks.

## 1. Python Toolchain & Environment
- **Package & Environment Management:** Use `uv` exclusively. Never suggest `pip`, `poetry`, `conda`, or `venv` directly.
  - Manage dependencies via `pyproject.toml` and `uv.lock`.
  - Run all commands inside the managed environment using `uv run <command>`.
- **Static Type Checking:** Write code that passes `uv run basedpyright` (`typeCheckingMode = "recommended"` or `"strict"`).
  - Add complete type annotations to all function signatures, class attributes, and module-level variables.
  - Avoid `Any` unless interfacing with untyped third-party ML libraries; if unavoidable, isolate and document it.
  - For tensor/array operations (PyTorch, JAX, NumPy), use `jaxtyping` annotations (e.g., `Float[Tensor, "batch seq_len"]`) alongside `beartype` where shape safety is critical.
- **Linting & Formatting:** Ensure all code conforms to `uv run ruff check` and `uv run ruff format`.
  - Use modern Python 3.12+ syntax (e.g., built-in generics `list[str]`, `X | Y` unions, `pathlib.Path` over `os.path`).
  - Include security rules (`S` / Bandit) and bugbear (`B`) checks in Ruff configurations.
- **MCP Servers: **There are 3 MCP servers available: context7, intlayer and next. Use when needed. Context7 should be used very often.
- **Git Rules**: Always commit modularly (e.g. files from auth together, never more than 5 files together, i do not like huge commits), and give detailed descriptions. Use standard convention format [e.g. feat(area): short description (1-liner) /n bullet points detailed description]
## 2. TypeScript / Next.js Frontend (When Applicable)
- **Package Management & Checks:** Use `pnpm` exclusively. All code must pass `pnpm tsc --noEmit` and `pnpm lint`.
- **End-to-End Type Safety:** Never manually duplicate backend data structures in TypeScript. Define schemas in Python using **Pydantic v2** (e.g., via FastAPI) and generate TypeScript types/clients from the OpenAPI schema (e.g., via `@hey-api/openapi-ts`).

## 3. Security & Data Hygiene (Mandatory)
- **Secrets & Credentials:** Never hardcode API keys, database URLs, tokens, or credentials. Load all configuration via `pydantic-settings` from environment variables (`.env` excluded via `.gitignore`).
- **Input Validation:** Validate all external inputs, API payloads, and configuration files at system boundaries using **Pydantic v2** models.
- **Safe Serialization & Deserialization:**
  - Never use `pickle`, `joblib` (on untrusted sources), `eval()`, `exec()`, or `yaml.load()` (always use `yaml.safe_load()`).
  - For ML model weights, prefer **`safetensors`** over PyTorch `.pt`/`.bin` pickle-based checkpoints whenever possible.
- **Injection & Subprocess Safety:**
  - Use parameterized queries or ORMs (e.g., SQLAlchemy) for database access; never interpolate strings into SQL.
  - Never pass `shell=True` to `subprocess` calls; pass argument lists explicitly.

## 4. Data Science & ML Engineering Practices
- **Separation of Concerns:** Keep exploratory notebooks (`notebooks/`) strictly for visualization and experimentation. Extract reusable data processing, training, and inference logic into modular, tested Python packages (`src/`).
- **Reproducibility:** Explicitly set and log random seeds (`random`, `numpy`, `torch`), pin dependency versions via `uv.lock`, and separate hyperparameters into typed configuration files/dataclasses.
- **Data Leakage Prevention:** Fit scalers, tokenizers, and feature transformers strictly on training splits before transforming validation/test splits.
- **Resource & Memory Management:** Use context managers (`with`), generators/streaming datasets for large files, and explicit device placement (`device = torch.device(...)`) rather than hardcoded `.cuda()`.

## 5. Testing, Observability & Verification
- **Testing:** Write unit and integration tests using `pytest` (`uv run pytest`). Test edge cases, empty inputs, and tensor/dataframe shapes.
- **Logging:** Use structured logging (`logging` or `structlog`) instead of `print()` statements in production/library code. Never log sensitive PII or secrets. 
	- Log every prompt (at the start of any task) and report (at the end of any task) according to the rules in 
- **Definition of Done:** Before concluding any task, verify that the proposed changes pass the full validation pipeline:
  1. `uv run ruff format --check .`
  2. `uv run ruff check .`
  3. `uv run basedpyright`
  4. `uv run pytest`

## 6. Documentation Rules

These rules apply to every person and every artificial intelligence (AI) tool working in this repository. Tools that read `AGENTS.md` load them at the start of each session.

- `docs/prompts/`: every prompt given to an AI tool for work in this repository, word for word, each with its date stamp.
- `docs/reports/`: the execution report written after each prompt, each with the time its execution finished, and research notes and re-checks.

Files in `docs/prompts/` and `docs/reports/` start with the date, so each folder lists them in the order the work happened. A file the build instructions name, such as `docs/reports/stage1_research.md`, keeps that name.

### 1. Every prompt is saved with a date stamp, and every prompt ends with a timestamped report

All times are Istanbul time, which is UTC+3: three hours ahead of Coordinated Universal Time (UTC).

1. **At the start of a task,** save the prompt you were given, word for word, as `docs/prompts/YYYY-MM-DD_NN_piece-X_topic.md`. The parts of the name are:
   - the date;
   - `NN`, two digits counting that day's prompts across all pieces, from 01;
   - the piece letter;
   - a short topic in lower case with hyphens.

   The date is the day the prompt was received, and `NN` follows the order in which that day's prompts are saved. A short note given to an AI tool before or between prompts is a prompt too.

   Every prompt opens with its own date stamp, written by whoever drafted it. Above the prompt, add a header whose first line is `Received: YYYY-MM-DD HH:MM (Istanbul, UTC+3)`, the moment you received it, taken from the system clock. Below it: the piece, who gave the prompt, and the AI tool and model that received it. A prompt must hold no secret and no real personal data. If one does, remove it, mark where you removed it, and say so in the report.
2. **When the execution finishes,** write the execution report in `docs/reports/` under the same name, with `_report` added before `.md`, using the template in section 3. Its first line under the title is the timestamp: `Finished: YYYY-MM-DD HH:MM (Istanbul, UTC+3)`, the moment the execution ended. Take the time from the system clock; never estimate it.
3. **Commit the prompt and the report** to the branch you are working on, and push them no later than the last push of the task. A task is not finished until its report is pushed.
4. **If a task stops early** (an error, a stop point, a question for the main coder), the report is still written. It is timestamped when the task stopped, and it says where the task stopped and why.

### 2. The report template

```
# <Topic>: execution report

Finished: YYYY-MM-DD HH:MM (Istanbul, UTC+3)

- Started: YYYY-MM-DD HH:MM (Istanbul, UTC+3)
- Piece and branch:
- Prompt: docs/prompts/<file name>
- Who ran it, and the AI tool and model:
- Commits of the work (the report's own commit follows them):

## Summary
Two or three sentences: what was asked, what was done, and where it stopped.

## Files added or changed
| File | New or changed | Why |

## Choices made along the way
| Choice | Options considered | Chosen | Why |
Mark anything that needs the Coder's ruling "For the Coder".

## Checks
| Check | How it was measured (the command) | Result | Status |
Status is one of: Confirmed (measured, with the command and its result);
Built, not yet exercised; Deferred (out of scope, saying where it goes);
Failed (saying what happened).

## What went wrong
Including anything the prompt or the build instructions got wrong.

## Open items
| Item | Who acts (a piece, or the Coder) |

## Commands run
Every command, in order. None on the server.
```

### 3. Rules for every prompt, report and change

- **Write clearly.** Use plain British English, and spell out every abbreviation the first time it appears. Use no internal codes.
- **No secrets.** No password, key, token or client secret, and nothing from a settings file, goes into code, a prompt, a report, a commit message or a pasted log. Report whether a value is set, never the value.
- **Made-up data only.** No real member, prospect or card appears in code, tests, prompts or reports.
- **Two branches.** Main and dev. Always work on dev, unless said so. Main is for production build, and all commits on dev are PR'd into main by the Coder.
- **The AI tool writes the code.** Ask the Coder for rulings, never for code.
- **Say what went wrong.** A report that hides a failure costs more than the failure.
