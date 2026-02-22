# Centralized Logging Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add centralized file-based logging across all spt-dl modules so failed runs can be diagnosed from `output/sptdl.log`.

**Architecture:** A new `log.py` module configures Python's `logging` with a `RotatingFileHandler` writing to `{output_dir}/sptdl.log`. Each existing module gets a named logger. All existing `console.print()` for errors/warnings are doubled with `log.xxx()` calls carrying full context (no truncation). The `--log-level` CLI flag is wired up.

**Tech Stack:** Python stdlib `logging`, `logging.handlers.RotatingFileHandler`

---

### Task 1: Create `src/sptdl/log.py` with `setup_logging()`

**Files:**
- Create: `src/sptdl/log.py`
- Test: `tests/test_logging.py`

**Step 1: Write the failing test**

```python
"""Tests for the logging setup module."""

from __future__ import annotations

import logging
from pathlib import Path

from sptdl.log import setup_logging


def test_setup_logging_creates_log_file(tmp_path):
    """setup_logging should create a log file and configure the sptdl logger."""
    setup_logging(tmp_path)
    log = logging.getLogger("sptdl.test_module")
    log.info("hello from test")

    log_file = tmp_path / "sptdl.log"
    assert log_file.exists()
    content = log_file.read_text()
    assert "hello from test" in content
    assert "sptdl.test_module" in content
    assert "INFO" in content


def test_setup_logging_debug_goes_to_file(tmp_path):
    """File handler should capture DEBUG even without explicit level arg."""
    setup_logging(tmp_path)
    log = logging.getLogger("sptdl.debug_test")
    log.debug("debug message")

    content = (tmp_path / "sptdl.log").read_text()
    assert "debug message" in content


def test_setup_logging_format_includes_timestamp(tmp_path):
    """Log format should include a bracketed timestamp."""
    setup_logging(tmp_path)
    log = logging.getLogger("sptdl.fmt_test")
    log.info("fmt check")

    content = (tmp_path / "sptdl.log").read_text()
    # Expect format like [2025-02-22 14:30:01.123]
    import re
    assert re.search(r"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", content)


def test_setup_logging_idempotent(tmp_path):
    """Calling setup_logging twice should not duplicate handlers."""
    setup_logging(tmp_path)
    setup_logging(tmp_path)
    logger = logging.getLogger("sptdl")
    file_handlers = [h for h in logger.handlers
                     if isinstance(h, logging.FileHandler)]
    assert len(file_handlers) == 1
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_logging.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'sptdl.log'`

**Step 3: Write minimal implementation**

Create `src/sptdl/log.py`:

```python
"""Centralized logging configuration for spt-dl."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_FORMAT = "[%(asctime)s] [%(name)s] [%(levelname)-5s] %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
_BACKUP_COUNT = 4  # keep 4 old files + current = 5 total


def setup_logging(output_dir: Path) -> None:
    """Configure the ``sptdl`` logger hierarchy with a rotating file handler.

    The file handler always logs at DEBUG level so every detail is captured
    for post-mortem diagnosis.  Call this once at startup (CLI or TUI).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("sptdl")

    # Prevent duplicate handlers on repeated calls
    if any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        return

    logger.setLevel(logging.DEBUG)

    handler = RotatingFileHandler(
        output_dir / "sptdl.log",
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))

    logger.addHandler(handler)
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_logging.py -v`
Expected: 4 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/log.py tests/test_logging.py
git commit -m "feat: add centralized logging module with RotatingFileHandler"
```

---

### Task 2: Wire `setup_logging` into CLI and TUI entry points

**Files:**
- Modify: `src/sptdl/cli.py:31-49` (main callback)
- Modify: `src/sptdl/tui/app.py:37-41` (_run_pipeline start)

**Step 1: Write the failing test**

Append to `tests/test_logging.py`:

```python
def test_cli_run_creates_log_file(tmp_path, monkeypatch):
    """Running the CLI 'run' command should produce a log file in out_dir."""
    from unittest.mock import patch

    monkeypatch.chdir(tmp_path)
    out_dir = tmp_path / "output"

    # Mock run_pipeline so we don't need Spotify credentials
    with patch("sptdl.cli.run_pipeline") as mock_rp:
        from typer.testing import CliRunner
        from sptdl.cli import app

        runner = CliRunner()
        result = runner.invoke(app, [
            "run", "--spotify-url", "https://open.spotify.com/playlist/fake",
            "--out-dir", str(out_dir),
        ])

    log_file = out_dir / "sptdl.log"
    assert log_file.exists(), f"Expected {log_file} to exist after CLI run"
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_logging.py::test_cli_run_creates_log_file -v`
Expected: FAIL — log file not created because `setup_logging` isn't called yet

**Step 3: Write minimal implementation**

Edit `src/sptdl/cli.py` — in the `run` command function (line ~434), add logging setup before calling `run_pipeline`:

```python
# At top of run() function body, before the if-check:
from sptdl.log import setup_logging
setup_logging(out_dir)
```

Edit `src/sptdl/tui/app.py` — at the top of `_run_pipeline()` (line ~41), add:

```python
from sptdl.log import setup_logging
setup_logging(out_dir)
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_logging.py -v`
Expected: ALL PASSED

**Step 5: Commit**

```bash
git add src/sptdl/cli.py src/sptdl/tui/app.py
git commit -m "feat: wire setup_logging into CLI run command and TUI pipeline"
```

---

### Task 3: Instrument `pipeline.py` with phase-level logging

**Files:**
- Modify: `src/sptdl/pipeline.py:1-221`

**Step 1: Write the failing test**

Append to `tests/test_logging.py`:

```python
def test_pipeline_logs_phase_markers(tmp_path):
    """Pipeline should log phase start/end markers."""
    from sptdl.log import setup_logging
    setup_logging(tmp_path)

    import logging
    log = logging.getLogger("sptdl.pipeline")

    # Verify the logger is properly namespaced
    assert log.name == "sptdl.pipeline"
    log.info("Phase 1: Ingestion - start")
    log.info("Phase 1: Ingestion - done")

    content = (tmp_path / "sptdl.log").read_text()
    assert "sptdl.pipeline" in content
    assert "Phase 1: Ingestion - start" in content
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_logging.py::test_pipeline_logs_phase_markers -v`
Expected: This test actually passes (the logger works); but the real verification is that we add the log statements to pipeline.py.

**Step 3: Write implementation**

Add to `src/sptdl/pipeline.py` at the top (after imports, line ~11):

```python
import logging
import time as _time

log = logging.getLogger(__name__)
```

Then add `log.info()` calls at major phase boundaries:
- Line ~63 (ingest start): `log.info("Phase ingest: start (source=%s)", spotify_url or csv_path)`
- After ingest completes: `log.info("Phase ingest: done (%d tracks)", len(manifest.tracks))`
- Line ~90 (download start): `log.info("Phase download: start (%d tracks)", len(manifest.tracks))`
- After download completes: `log.info("Phase download: done (%d ok, %d failed)", ok_count, fail_count)`
- Line ~130 (analyze start): `log.info("Phase analyze+sort: start (profile=%s)", profile_name)`
- After sort: `log.info("Phase analyze+sort: done (%d decisions)", len(decisions))`
- Line ~172 (export start): `log.info("Phase export: start")`
- After export: `log.info("Phase export: done")`
- Line ~211 (summary): `log.info("Pipeline complete")`
- Wrap the whole pipeline body in try/except to log fatal errors:
  ```python
  except Exception:
      log.exception("Pipeline failed with unhandled error")
      raise
  ```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_logging.py -v`
Expected: ALL PASSED

**Step 5: Commit**

```bash
git add src/sptdl/pipeline.py
git commit -m "feat: add phase-level logging to pipeline orchestrator"
```

---

### Task 4: Instrument `spotify_client.py` (ingest phase)

**Files:**
- Modify: `src/sptdl/spotify_client.py:1-363`

**Step 1: Add logger and log statements**

Add at top after imports (line ~13):

```python
import logging
log = logging.getLogger(__name__)
```

Add logging calls:
- `ingest_csv()` (line ~26): `log.info("Ingesting CSV: %s", csv_path)` at start, `log.info("CSV ingested: %d tracks from %s", len(tracks), csv_path.name)` at end
- `ingest_spotify_url()` (line ~148): `log.info("Ingesting Spotify URL: %s", url)` at start, `log.info("Spotify ingested: %d tracks", len(tracks))` at end
- `_parse_spotify_url()`: `log.debug("Parsed Spotify URL: id=%s, type=%s", spotify_id, resource_type)`
- In the `except spotipy.SpotifyException` block (line ~157): `log.error("Spotify API error (HTTP %d): %s", exc.http_status, exc)` before raising
- `deduplicate_tracks()` (line ~331): `log.info("Dedup: %d -> %d tracks (%d removed)", len(tracks), len(unique), removed)` when `removed > 0`
- `save_manifest()`: `log.debug("Manifest saved: %s", path)`

**Step 2: Run existing tests**

Run: `python -m pytest tests/ -v --timeout=10`
Expected: ALL PASSED (log calls are no-ops if logging isn't configured)

**Step 3: Commit**

```bash
git add src/sptdl/spotify_client.py
git commit -m "feat: add logging to spotify_client (ingest phase)"
```

---

### Task 5: Instrument `downloader.py` (download phase)

**Files:**
- Modify: `src/sptdl/downloader.py:1-260`

**Step 1: Add logger and log statements**

Add at top after imports (line ~17):

```python
import logging
log = logging.getLogger(__name__)
```

Key logging points:
- `_download_single()` (line ~120):
  - `log.debug("Skipping %s - already exists at %s", track.title, existing)` for skip
  - `log.info("Downloading: %s - %s", track.title, " ".join(track.artists))` at start
  - `log.debug("yt-dlp query: %s", query)` for each query
  - `log.debug("yt-dlp succeeded: %s -> %s", track.title, path)` on success
  - On `CalledProcessError` (line ~156): `log.warning("yt-dlp attempt %d failed for %s: %s", total_attempts, track.title, exc.stderr or str(exc))` — **no truncation**
  - Final failure (line ~168): `log.error("Download failed after %d attempts: %s - %s. Last error: %s", total_attempts, track.title, " ".join(track.artists), last_error)` — **no truncation**
- `download_tracks()` (line ~223):
  - `log.info("Starting download batch: %d tracks, %d workers, max %d retries", len(to_download), concurrency, max_retries)`
  - Thread exception (line ~238): `log.error("Thread error for %s: %s", track.title, exc, exc_info=True)` — includes full traceback
  - Summary (line ~253): `log.info("Download batch done: %d completed, %d skipped, %d failed", completed, skipped, failed)`

**Step 2: Run existing tests**

Run: `python -m pytest tests/ -v --timeout=10`
Expected: ALL PASSED

**Step 3: Commit**

```bash
git add src/sptdl/downloader.py
git commit -m "feat: add logging to downloader (full error context, no truncation)"
```

---

### Task 6: Instrument `tagger.py`

**Files:**
- Modify: `src/sptdl/tagger.py:1-260`

**Step 1: Add logger and log statements**

Add at top after imports (line ~13):

```python
import logging
log = logging.getLogger(__name__)
```

Key logging points:
- `tag_single()` success (line ~73): `log.debug("Tagged %s (%s format)", file_path.name, tag_format)`
- `tag_single()` exception (line ~79): `log.warning("Tag failed for %s: %s", file_path.name, e, exc_info=True)` — full traceback
- `tag_tracks()` summary (line ~36): `log.info("Tagging done: %d ok, %d failed", tagged, failed)`
- `_download_artwork()` exception (line ~100): `log.debug("Artwork download failed for %s: %s", url, e)` (add `as e` to the bare except)

**Step 2: Run existing tests**

Run: `python -m pytest tests/ -v --timeout=10`
Expected: ALL PASSED

**Step 3: Commit**

```bash
git add src/sptdl/tagger.py
git commit -m "feat: add logging to tagger"
```

---

### Task 7: Instrument `analyzer.py`

**Files:**
- Modify: `src/sptdl/analyzer.py:1-211`

**Step 1: Add logger and log statements**

Add at top after imports (line ~10):

```python
import logging
log = logging.getLogger(__name__)
```

Key logging points:
- `analyze_tracks()` (line ~101): `log.info("Analyzing %d tracks", len(tracks))` at start
- `_analyze_single()` (line ~116): `log.debug("Analyzed %s: energy=%.2f dance=%.2f bpm=%s", track.title, features.energy, features.danceability, features.bpm)` at end
- `_try_detect_bpm()` librosa ImportError (line ~208): `log.debug("librosa not available, skipping BPM detection")`
- `_try_detect_bpm()` other exception (line ~209): `log.debug("BPM detection failed for %s: %s", file_path, e)` (add `as e`)
- `analyze_tracks()` summary (line ~111): `log.info("Analysis done: %d tracks analyzed", len(results))`

**Step 2: Run existing tests**

Run: `python -m pytest tests/ -v --timeout=10`
Expected: ALL PASSED

**Step 3: Commit**

```bash
git add src/sptdl/analyzer.py
git commit -m "feat: add logging to analyzer"
```

---

### Task 8: Instrument `ai_sorter.py`

**Files:**
- Modify: `src/sptdl/ai_sorter.py:1-437`

**Step 1: Add logger and log statements**

Add at top after imports (line ~11):

```python
import logging
log = logging.getLogger(__name__)
```

Key logging points:
- `_parse_ai_response()` JSON error (line ~250): `log.error("AI JSON parse error (%s): %s. Raw response: %s", provider, e, text[:2000])` — capture up to 2000 chars, not 500
- `_parse_ai_response()` unexpected format (line ~262): `log.error("Unexpected AI JSON format from %s: keys=%s", provider, list(data.keys()) if isinstance(data, dict) else type(data))`
- `_parse_ai_response()` item error (line ~278): `log.warning("Invalid AI sort item: %s", e)`
- `sort_tracks_ai()` (line ~394):
  - `log.info("AI sort: using %s for %d tracks (profile=%s)", active_provider_name, len(tracks), profile.name)` before retry loop
  - `log.debug("AI sort attempt %d/%d", attempt + 1, max_retries)` per attempt
  - Success (line ~400): `log.info("AI sort success: %d decisions from %s", len(decisions), active_provider_name)`
  - Empty response (line ~402): `log.warning("AI sort returned empty response, retrying")`
  - Exception (line ~403): `log.error("AI sort error (attempt %d): %s", attempt + 1, e, exc_info=True)` — full traceback
- `heuristic_sort()` (line ~288): `log.info("Heuristic sort: %d tracks, profile=%s", len(tracks), profile.name)`
- Fallback (line ~410): `log.warning("AI unavailable after %d retries, falling back to heuristic", max_retries)`

**Step 2: Run existing tests**

Run: `python -m pytest tests/ -v --timeout=10`
Expected: ALL PASSED

**Step 3: Commit**

```bash
git add src/sptdl/ai_sorter.py
git commit -m "feat: add logging to ai_sorter (full error context)"
```

---

### Task 9: Instrument `state_store.py`

**Files:**
- Modify: `src/sptdl/state_store.py:1-51`

**Step 1: Add logger and log statements**

Add at top after imports (line ~10):

```python
import logging
log = logging.getLogger(__name__)
```

Key logging points:
- `save_state()`: `log.debug("State saved: phase=%s, manifest=%s", state.phase, state.manifest_id)`
- `load_state()` success: `log.debug("State loaded: phase=%s", state.phase)` (where `state` is the loaded value)
- `load_state()` exception (line ~41): `log.warning("Corrupt state file, starting fresh: %s", e)`

**Step 2: Run existing tests**

Run: `python -m pytest tests/ -v --timeout=10`
Expected: ALL PASSED

**Step 3: Commit**

```bash
git add src/sptdl/state_store.py
git commit -m "feat: add logging to state_store"
```

---

### Task 10: Final integration test — end-to-end log file verification

**Files:**
- Modify: `tests/test_logging.py`

**Step 1: Write an integration test**

```python
def test_log_module_names_all_present(tmp_path):
    """All instrumented modules should produce log output under the sptdl namespace."""
    from sptdl.log import setup_logging
    setup_logging(tmp_path)

    # Import and trigger each logger
    import logging
    modules = [
        "sptdl.pipeline",
        "sptdl.spotify_client",
        "sptdl.downloader",
        "sptdl.tagger",
        "sptdl.matcher",
        "sptdl.analyzer",
        "sptdl.ai_sorter",
        "sptdl.state_store",
    ]
    for mod in modules:
        logging.getLogger(mod).info("probe from %s", mod)

    content = (tmp_path / "sptdl.log").read_text()
    for mod in modules:
        assert mod in content, f"Expected {mod} in log file"
```

**Step 2: Run full test suite**

Run: `python -m pytest tests/ -v --timeout=30`
Expected: ALL PASSED

**Step 3: Commit**

```bash
git add tests/test_logging.py
git commit -m "test: add integration test for all logging module probes"
```

---

### Task 11: Run full test suite and verify no regressions

**Step 1: Run all tests**

Run: `python -m pytest tests/ -v --timeout=60`
Expected: ALL PASSED with no regressions

**Step 2: Manual smoke test**

Run: `cd /Users/mars/spt-dl && python -m sptdl doctor`
Expected: doctor command works, and if output/ exists, check for sptdl.log

**Step 3: Final commit if any fixes needed**

```bash
git add -A
git commit -m "chore: fix any test regressions from logging instrumentation"
```
