# AGENTS.md

Instructions for AI coding agents working on **jojoee**.

## Project overview

jojoee is a Python project with two responsibilities:

1. **README generator** — `event.py` prints commit-time statistics to stdout. CI replaces `README.md` when the report is nonempty and has changed.
2. **API server** — FastAPI app in `app/main.py` serves UTC clock images and GIFs (`module/image.py`).

Human-facing sample output is in [README.md](README.md). Do not duplicate the generated stats table here.

```
module/commit.py  →  event.py  →  README.md (via CI)
app/main.py       →  module/image.py  →  precompute/
```

## Setup

- **Python**: 3.14.5 (pinned in `.python-version`; matches CI workflows)
- **Tooling**: [uv](https://docs.astral.sh/uv/)

```bash
# Install uv: https://docs.astral.sh/uv/getting-started/installation/
uv python install 3.14.5
uv venv --python 3.14.5
source .venv/bin/activate
uv pip install -r requirements.txt -r requirements-dev.txt
```

If `.venv` has broken interpreter paths, recreate it:

```bash
rm -rf .venv
uv venv --python 3.14.5
source .venv/bin/activate
uv pip install -r requirements.txt -r requirements-dev.txt
```

**Stack**: FastAPI, uvicorn, Pillow, imageio, requests, pytest, flake8.

## Commands

Run from the repository root after activating `.venv`.

| Task | Command |
|------|---------|
| Syntax check | `python3 -m py_compile module/commit.py module/image.py event.py` |
| Lint | `python -m flake8 --ignore=E501` |
| Unit tests | `python -m pytest tests/` |
| README (dry run, no API) | `python3 event.py --dryrun` |
| README (live, needs tokens) | `python3 event.py` |
| API dev server | `uvicorn app.main:app --reload --port 8000` |
| Docker build | `docker build -t jojoee .` |
| Docker run | `docker run -p 8000:8000 jojoee` |

Live README generation requires `GH_USER` and `GH_TOKEN` in the environment.

## Project structure

```
jojoee/
├── app/main.py              # FastAPI routes and scheduled cleanup
├── module/
│   ├── commit.py            # GitHub commit analysis, README table text
│   └── image.py             # PNG/GIF generation and cache paths
├── tests/test_*.py          # pytest (class-based)
├── precompute/              # Generated image/GIF cache (do not hand-edit)
│   ├── image/
│   └── gif/
├── event.py                 # README generator entry point
├── Dockerfile
├── requirements.txt
├── requirements-dev.txt
└── .github/workflows/       # CI and daily README bot
```

## Code style

- Type hints on parameters and return types.
- Import `Dict`, `List` from `typing`.
- Secrets via `os.environ.get()`, never hardcode:

```python
GITHUB_TOKEN = os.environ.get("GH_TOKEN")
```

- Docstrings with `:param` and `:return`.
- Module constants in `UPPER_CASE`.
- Safe dict access: `event.get("type")`, not `event["type"]`.
- Validate API JSON before iterating:

```python
if not isinstance(events, list):
    sys.exit(1)
```

**FastAPI**

- Routes: `@app.get("/path")`
- Binary responses: `StreamingResponse` with `BytesIO`
- Background cleanup: `@repeat_every` on startup handlers

## README generation (`event.py`)

`event.py` calls `show_commit_text()` from `module/commit.py` only.

CI (`.github/workflows/readme.yml`) runs `uv run python event.py` into a temporary file. The workflow only replaces `README.md` when generation succeeds and produces changed, nonempty output. Changes to README content belong in `module/commit.py` or `event.py`.

Removing only the README footer does **not** imply removing `/api/utcnow*` endpoints in `app/main.py`.

## Exit codes

Used by `event.py` / `module/commit.py` for CI behavior:

| Exit | Meaning |
|------|---------|
| `sys.exit(1)` | Hard failure — CI must not commit |
| `0` with empty stdout | No matching commits. CI preserves the existing README. |
| `0` with a report on stdout | CI may replace and commit the README if the content changed. |

## GitHub API

- Validate the Commit Search response and reject incomplete results before publishing.
- Search for commits authored by `GH_USER` in the past 12 months, sorted by committer date descending. Fetch up to five pages of 100 results and count each SHA once in the Bangkok time buckets.
- Auth: `requests.get(url, auth=(GITHUB_USER, GITHUB_TOKEN))`.

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Health check `{"Hello": "World"}` |
| GET | `/api/utcnow`, `/api/utcnowimage` | UTC time as PNG |
| GET | `/api/utcnowgif` | UTC time as animated GIF |

Image routes use `is_image_request()` so non-image clients get an empty 200 instead of binary data.

## Testing

- Framework: **pytest**
- Layout: `tests/test_*.py`, class `TestRunner`, methods `test_<description>`
- CI runs: `python -m pytest tests --cov=./ --cov-report=xml`
- Add or update tests when behavior changes; skip trivial assertions.

## CI/CD

**Push** (`.github/workflows/continuous-integration.yml`): flake8 + pytest on Python 3.14.5 via uv.

**Daily README** (`.github/workflows/readme.yml`) runs at 1am UTC and auto-commits a changed report with `ci(bot): update README.md`.

The daily README workflow searches commits with `GH_USER` and `GH_TOKEN` and commits with the built-in `GITHUB_TOKEN`.

## Git and PR conventions

- Commit messages: `feat:`, `fix:`, `docs:`, `ci(bot):`, etc.
- **Do not create git commits** unless the user explicitly asks.
- **Do not push** unless the user explicitly asks.

## Boundaries

- **Never** commit, print, or paste secrets (`.env`, `GH_TOKEN`, `API_KEY*`, `API_SECRET*`, etc.).
- **Do not** hand-edit `README.md` for the stats table — change `module/commit.py` or `event.py`.
- **Treat `precompute/`** as generated cache; avoid committing large binaries unless intentional.
- **Do not** remove UTC API endpoints when the task is only about README footer text.
- **Do not** modify `.github/workflows/readme.yml` secret names or unrelated trading env blocks without explicit request.

## Verification checklist

Before finishing a change:

1. `python3 -m py_compile module/commit.py module/image.py event.py`
2. `python3 event.py --dryrun`
3. `python -m flake8 --ignore=E501`
4. `python -m pytest tests/`
5. For API changes: `uvicorn app.main:app --reload --port 8000` and hit affected routes

Optional for README logic with credentials: `python3 event.py` (live GitHub API).

## After implementing a feature

1. Add or update tests in `tests/` when behavior changes.
2. Run lint and pytest.
3. Use conventional commit prefixes when the user requests a commit.
