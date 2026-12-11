# The `docs` folder

A guide for readers. The working rules for everyone in this repository, people and artificial intelligence (AI) tools alike, are in [`AGENTS.md`](../AGENTS.md) at the root; this page only says where to look.

| Folder or file | What it holds |
|---|---|
| `docs/prompts/` | Every prompt given to an AI tool for work in this repository, word for word, each with its date stamp. |
| `docs/reports/` | The execution report written after each prompt, each with the time its execution finished, and research notes and re-checks. |
| `_superseded` folders hold earlier versions of a document after a newer one replaced it: the repo's rule is to supersede, never to amend, so the word says that a newer version exists. |

Files in `docs/prompts/` and `docs/reports/` start with the date, so each folder lists them in the order the work happened. A prompt and its report share a name; the report adds `_report` before `.md`. A file the build instructions name, such as `docs/reports/stage1_research.md`, keeps that name.

Each piece's branch is merged into `dev`, and `dev` into `main`. E.g. "major-task-X" -> "dev" - > "main". When doing minor tasks, work on the dev branch.
