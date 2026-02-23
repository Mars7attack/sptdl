# spt-dl

CLI/TUI pour ingerer des playlists Spotify, telecharger l'audio localement, trier un set DJ et exporter des playlists exploitables.

## Table of Contents

1. [Overview](#overview)
2. [Key Features](#key-features)
3. [Architecture](#architecture)
4. [Requirements](#requirements)
5. [Installation](#installation)
6. [Quick Start](#quick-start)
7. [Usage](#usage)
8. [Configuration](#configuration)
9. [Output Layout](#output-layout)
10. [Logging & Diagnostics](#logging--diagnostics)
11. [Troubleshooting](#troubleshooting)
12. [Testing](#testing)
13. [Contributing](#contributing)
14. [Project Status](#project-status)

## Overview

`spt-dl` automatise un workflow DJ en 4 etapes:

1. Ingestion Spotify (URL playlist/album ou CSV Exportify)
2. Download audio (YouTube Music strict)
3. Analyse + tri (IA ou heuristique)
4. Export (CSV, M3U, Serato crate)

Le projet propose:

- une interface CLI (`sptdl ...`)
- une interface TUI interactive (`sptdl` sans sous-commande)

## Key Features

- Ingestion Spotify via API OAuth (`spotipy`) ou CSV
- Deduplication des tracks (URI, ISRC, fuzzy)
- Download strict YouTube Music (pas de fallback YouTube video)
- Conversion audio forcee en `m4a`
- Tagging metadata (title/artist/album/artwork) via `mutagen`
- Matching fuzzy track <-> fichier local
- Analyse features DJ (BPM best effort, energie, danceability)
- Tri IA multi-provider (Claude/OpenAI/Gemini)
- Fallback heuristique si IA indisponible
- Exports:
  - CSV enrichi
  - M3U global + M3U par bucket
  - Serato crate (best effort)
- Logs centralises et etat de reprise (`.sptdl_state.json`)
- Auto-incrementation du dossier de sortie (`output`, `output_1`, `output_2`, ...)

## Architecture

### Core modules

- `src/sptdl/cli.py`: commandes CLI
- `src/sptdl/pipeline.py`: orchestration end-to-end
- `src/sptdl/spotify_client.py`: ingestion Spotify/CSV
- `src/sptdl/downloader.py`: resolution + download YouTube Music
- `src/sptdl/tagger.py`: tagging audio
- `src/sptdl/analyzer.py`: extraction features DJ
- `src/sptdl/ai_sorter.py`: tri IA/heuristique
- `src/sptdl/exporters/*`: CSV/M3U/Serato
- `src/sptdl/state_store.py`: resume state
- `src/sptdl/log.py`: logging configure
- `src/sptdl/paths.py`: helpers de path (`output_X`)

### TUI

- `src/sptdl/tui/screens/wizard.py`: collecte config pipeline
- `src/sptdl/tui/screens/dashboard.py`: suivi live phases
- `src/sptdl/tui/app.py`: execution pipeline + notifications

## Requirements

- Python `>= 3.11`
- `yt-dlp`
- `ffmpeg`

Optional (IA):

- `anthropic`
- `openai`
- `google-generativeai`

## Installation

```bash
git clone <repo-url>
cd spt-dl
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e ".[dev]"
```

Avec providers IA:

```bash
pip install -e ".[dev,ai]"
```

## Quick Start

### 1) Configurer Spotify OAuth

```bash
sptdl auth spotify
```

### 2) Lancer un pipeline complet

```bash
sptdl run --spotify-url "https://open.spotify.com/playlist/..."
```

ou

```bash
sptdl run --csv /chemin/export.csv
```

### 3) Lancer la TUI

```bash
sptdl
```

## Usage

### CLI Commands

### `sptdl run`

Pipeline complet: ingest -> download -> sort -> export.

Exemple:

```bash
sptdl run \
  --spotify-url "https://open.spotify.com/playlist/..." \
  --profile open_format \
  --ai-provider gemini \
  --concurrency 4 \
  --out-dir output
```

Options importantes:

- `--spotify-url` / `--csv`
- `--profile`
- `--style-prompt`
- `--ai-provider`
- `--no-ai`
- `--concurrency`
- `--out-dir`
- `--resume`
- `--dry-run`

### `sptdl ingest`

Construit un `manifest.json` depuis Spotify URL ou CSV.

### `sptdl download`

Download + matching + tagging depuis un manifest existant.

### `sptdl sort`

Analyse + tri depuis `manifest` + `audio_dir` existants.

### `sptdl export`

Export des decisions en CSV/M3U/Serato.

### `sptdl doctor`

Verification dependances (yt-dlp, ffmpeg, mutagen, keys IA, etc.).

### `sptdl profile list|show`

Inspection des profils DJ preconfigures.

### TUI Workflow

La TUI guide en 2 ecrans:

1. Wizard:
   - source (URL Spotify ou CSV)
   - profil DJ
   - mode IA/heuristique + provider + cle API
2. Dashboard:
   - progression des phases
   - feed tracks OK/failed

## Configuration

Configuration par defaut:

```text
$HOME/.config/sptdl/config.toml
```

Sections:

- `[spotify]`
- `[ai]`
- `[download]`
- `[export]`

Variables d'environnement supportees:

- `SPTDL_SPOTIFY_CLIENT_ID`
- `SPTDL_SPOTIFY_CLIENT_SECRET`
- `SPTDL_SPOTIFY_REDIRECT_URI`
- `SPTDL_AI_PROVIDER`
- `SPTDL_ANTHROPIC_API_KEY`
- `SPTDL_OPENAI_API_KEY`
- `SPTDL_GEMINI_API_KEY`
- `SPTDL_DOWNLOAD_CONCURRENCY`
- `SPTDL_DOWNLOAD_MAX_RETRIES`
- `SPTDL_DOWNLOAD_AUDIO_DIR`
- `SPTDL_EXPORT_DIR`

## Output Layout

`run` ecrit dans `out_dir` (defaut `output`).

Si `out_dir` existe deja (et pas `--resume`), creation auto:

- `output`
- `output_1`
- `output_2`
- etc.

Arborescence type:

```text
<out_dir>/
  manifest.json
  set_plan.json
  .sptdl_state.json
  sptdl.log
  audio/
    *.m4a
  exports/
    set_plan.csv
    set_plan.m3u8
    <bucket>.m3u8
    <bucket>.crate
```

Important:

- En TUI, `output` est resolu relativement au dossier de lancement (`cwd`).

## Logging & Diagnostics

- Logger central: `sptdl`
- Fichier: `<out_dir>/sptdl.log`
- Rotation: 5 MB x 5 fichiers
- Niveau fichier: `DEBUG`

Diagnostic rapide:

```bash
sptdl doctor
```

## Troubleshooting

### Pipeline termine mais aucun fichier detecte

La sortie est probablement dans un autre `cwd` (ex: `../output` au lieu de `./output`).

Verifier:

- le toast final TUI (affiche le path absolu)
- `<out_dir>/sptdl.log`

### Warnings yt-dlp JavaScript runtime

Certains warnings YouTube peuvent apparaitre si aucun runtime JS supporte n'est configure.
Le run peut fonctionner, mais certains cas d'extraction peuvent etre impactes.

### Tri IA non utilise

Si aucune cle API valide n'est disponible, fallback heuristique automatique.

### Spotify 403

Verifier:

- acces playlist sur le compte connecte
- mode dev Spotify + liste "Users and Access"

## Testing

Suite complete:

```bash
pytest -q
```

Suite ciblee (coeur pipeline/download):

```bash
pytest -q tests/test_downloader.py tests/test_cli.py tests/test_pipeline.py
```

## Contributing

Workflow recommande:

1. Creer une branche de travail
2. Ajouter/modifier les tests associes
3. Executer la suite `pytest`
4. Ouvrir PR avec resume technique + impacts

## Project Status

Projet en evolution active.

Scripts historiques `download.py` et `organize.py` restent presents pour des usages legacy, mais le workflow recommande est:

- `sptdl run` (CLI)
- `sptdl` (TUI)
