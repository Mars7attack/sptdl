"""spt-dl: CLI DJ intelligent."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from sptdl.config import set_runtime_config_path

app = typer.Typer(
    name="sptdl",
    help="CLI DJ intelligent pour telecharger et trier de la musique Spotify",
    rich_markup_mode="rich",
)
console = Console()

# ── Sub-command groups ──────────────────────────────────────────────

auth_app = typer.Typer(help="Authentification")
profile_app = typer.Typer(help="Profils DJ")
app.add_typer(auth_app, name="auth")
app.add_typer(profile_app, name="profile")

# ── Global state ────────────────────────────────────────────────────

_state: dict = {}


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    config: Annotated[
        Optional[Path],
        typer.Option("--config", help="Chemin vers un fichier config TOML custom"),
    ] = None,
    log_level: Annotated[
        str,
        typer.Option("--log-level", help="Niveau de log: debug, info, warning"),
    ] = "info",
) -> None:
    """CLI DJ intelligent pour telecharger et trier de la musique Spotify."""
    set_runtime_config_path(config)
    _state["log_level"] = log_level

    if ctx.invoked_subcommand is None:
        from sptdl.tui.app import SptdlApp
        SptdlApp().run()


# ── auth ────────────────────────────────────────────────────────────


@auth_app.command("spotify")
def auth_spotify() -> None:
    """Authentification OAuth Spotify et cache du token local."""
    from sptdl.config import (
        ensure_config,
        get_effective_config_path,
        save_default_config,
    )

    config = ensure_config()

    if not config.spotify.client_id:
        console.print(
            "[bold yellow]Spotify client_id non configure.[/bold yellow]\n"
            "Creez une app sur https://developer.spotify.com/dashboard\n"
            "puis renseignez client_id et client_secret dans:\n"
            f"  [cyan]{get_effective_config_path()}[/cyan]"
        )
        client_id = typer.prompt("Client ID Spotify")
        client_secret = typer.prompt("Client Secret Spotify", hide_input=True)
        config.spotify.client_id = client_id
        config.spotify.client_secret = client_secret
        path = save_default_config(config)
        console.print(f"[green]Config sauvegardee:[/green] {path}")

    # Trigger OAuth flow
    import spotipy
    from spotipy.oauth2 import SpotifyOAuth

    sp = spotipy.Spotify(
        auth_manager=SpotifyOAuth(
            client_id=config.spotify.client_id,
            client_secret=config.spotify.client_secret,
            redirect_uri=config.spotify.redirect_uri,
            scope="playlist-read-private playlist-read-collaborative user-library-read",
            cache_path=str(
                Path.home() / ".config" / "sptdl" / ".spotify_cache"
            ),
        )
    )
    user = sp.current_user()
    console.print(
        f"[green]Connecte a Spotify:[/green] {user['display_name']} ({user['id']})"
    )


# ── ingest ──────────────────────────────────────────────────────────


@app.command()
def ingest(
    spotify_url: Annotated[
        Optional[str],
        typer.Option("--spotify-url", help="URL playlist/album Spotify"),
    ] = None,
    csv: Annotated[
        Optional[Path],
        typer.Option("--csv", help="Fichier CSV export Spotify (Exportify)"),
    ] = None,
    out: Annotated[
        Path,
        typer.Option("--out", help="Chemin de sortie pour le manifest JSON"),
    ] = Path("manifest.json"),
) -> None:
    """Ingerer des pistes depuis une URL Spotify ou un CSV export."""
    from sptdl.spotify_client import (
        deduplicate_tracks,
        ingest_csv,
        ingest_spotify_url,
        save_manifest,
    )

    if not spotify_url and not csv:
        console.print(
            "[bold red]Erreur: specifiez --spotify-url ou --csv[/bold red]"
        )
        raise typer.Exit(1)

    if csv:
        manifest = ingest_csv(csv)
    else:
        manifest = ingest_spotify_url(spotify_url)  # type: ignore[arg-type]

    manifest.tracks = deduplicate_tracks(manifest.tracks)
    save_manifest(manifest, out)


# ── download ────────────────────────────────────────────────────────


@app.command()
def download(
    manifest: Annotated[
        Path,
        typer.Option("--manifest", help="Fichier manifest JSON"),
    ] = Path("manifest.json"),
    audio_dir: Annotated[
        Path,
        typer.Option("--audio-dir", help="Dossier de destination audio"),
    ] = Path("downloads"),
    concurrency: Annotated[
        int,
        typer.Option("--concurrency", help="Nombre de telechargements paralleles"),
    ] = 4,
    resume: Annotated[
        bool,
        typer.Option("--resume", help="Reprendre un telechargement interrompu"),
    ] = False,
) -> None:
    """Telecharger les pistes audio via yt-dlp."""
    from sptdl.downloader import download_tracks
    from sptdl.matcher import match_tracks_to_files
    from sptdl.models import RunState
    from sptdl.spotify_client import load_manifest
    from sptdl.state_store import load_state, save_state
    from sptdl.tagger import tag_tracks

    m = load_manifest(manifest)
    console.print(f"[cyan]{len(m.tracks)}[/cyan] pistes dans le manifest")

    existing_results = None
    state: RunState | None = None
    if resume:
        state = load_state(audio_dir.parent)
        if state is None:
            console.print("[yellow]Aucun etat de reprise trouve, demarrage fresh[/yellow]")
        elif state.manifest_id != m.id:
            console.print(
                "[yellow]Etat de reprise ignore (manifest different), demarrage fresh[/yellow]"
            )
            state = None
        elif state.downloads:
            existing_results = state.downloads
            console.print(
                f"[cyan]Reprise:[/cyan] {len(existing_results)} resultats precedents charges"
            )

    # Download
    results = download_tracks(
        m.tracks,
        audio_dir,
        concurrency=concurrency,
        max_retries=3,
        existing_results=existing_results,
    )

    # Match any unmatched files
    unmatched = [t for t in m.tracks if results.get(t.track_uri, None) is None
                 or results[t.track_uri].status == "failed"]
    if unmatched:
        console.print(f"Matching [cyan]{len(unmatched)}[/cyan] pistes non resolues...")
        matched = match_tracks_to_files(unmatched, audio_dir)
        results.update(matched)

    # Tag
    tag_tracks(m.tracks, results)

    # Save state for resume
    if state is None:
        state = RunState(manifest_id=m.id)
    state.downloads = results
    state.phase = "analyze"
    save_state(state, audio_dir.parent)

    # Summary
    ok = sum(1 for r in results.values() if r.status == "completed")
    fail = sum(1 for r in results.values() if r.status == "failed")
    skip = sum(1 for r in results.values() if r.status == "skipped")
    console.print(
        f"\n[bold]Resume:[/bold] [green]{ok}[/green] OK, "
        f"[yellow]{skip}[/yellow] skip, [red]{fail}[/red] echecs"
    )


# ── sort ────────────────────────────────────────────────────────────


@app.command()
def sort(
    manifest: Annotated[
        Path,
        typer.Option("--manifest", help="Fichier manifest JSON"),
    ] = Path("manifest.json"),
    audio_dir: Annotated[
        Path,
        typer.Option("--audio-dir", help="Dossier contenant les fichiers audio"),
    ] = Path("downloads"),
    profile: Annotated[
        Optional[str],
        typer.Option("--profile", help="Profil DJ (warmup, prime_time, closing, open_format)"),
    ] = None,
    style_prompt: Annotated[
        Optional[str],
        typer.Option("--style-prompt", help="Instructions de tri en langage naturel"),
    ] = None,
    ai_provider: Annotated[
        Optional[str],
        typer.Option("--ai-provider", help="Provider IA: claude, openai, gemini"),
    ] = None,
    no_ai: Annotated[
        bool,
        typer.Option("--no-ai", help="Desactiver l'IA, tri heuristique uniquement"),
    ] = False,
) -> None:
    """Trier les pistes par IA ou heuristique selon un profil DJ."""
    import json as json_mod

    from sptdl.ai_sorter import sort_tracks_ai
    from sptdl.analyzer import analyze_tracks, get_profile
    from sptdl.matcher import match_tracks_to_files
    from sptdl.spotify_client import load_manifest

    m = load_manifest(manifest)

    # Get profile
    dj_profile = get_profile(profile or "open_format")
    console.print(f"Profil: [cyan]{dj_profile.name}[/cyan] - {dj_profile.description}")

    if not audio_dir.is_dir():
        console.print(
            f"[yellow]Dossier audio introuvable:[/yellow] {audio_dir}. "
            "Le tri se fera sans correspondance locale."
        )

    # Match tracks to files for analysis
    download_results = match_tracks_to_files(m.tracks, audio_dir)

    # Analyze
    features = analyze_tracks(m.tracks, download_results)

    # Sort
    decisions = sort_tracks_ai(
        m.tracks,
        features,
        dj_profile,
        style_prompt=style_prompt,
        provider_name=ai_provider,
        no_ai=no_ai,
    )

    # Save sort plan
    plan_path = audio_dir.parent / "set_plan.json"
    plan_data = [d.model_dump(mode="json") for d in decisions]
    with open(plan_path, "w", encoding="utf-8") as f:
        json_mod.dump(plan_data, f, ensure_ascii=False, indent=2)
    console.print(f"Plan de set sauvegarde: [cyan]{plan_path}[/cyan]")


# ── export ──────────────────────────────────────────────────────────


@app.command()
def export(
    plan: Annotated[
        Path,
        typer.Option("--plan", help="Fichier plan de set JSON"),
    ] = Path("set_plan.json"),
    manifest: Annotated[
        Path,
        typer.Option("--manifest", help="Fichier manifest JSON"),
    ] = Path("manifest.json"),
    audio_dir: Annotated[
        Path,
        typer.Option("--audio-dir", help="Dossier contenant les fichiers audio"),
    ] = Path("downloads"),
    format: Annotated[
        Optional[list[str]],
        typer.Option("--format", help="Formats d'export: csv, serato-crate, m3u"),
    ] = None,
    out_dir: Annotated[
        Path,
        typer.Option("--out-dir", help="Dossier de sortie pour les exports"),
    ] = Path("exports"),
) -> None:
    """Exporter le set vers CSV intelligent, Serato crate, ou M3U."""
    import json as json_mod

    from sptdl.analyzer import analyze_tracks
    from sptdl.exporters.csv_export import export_csv
    from sptdl.exporters.m3u import export_m3u, export_m3u_by_bucket
    from sptdl.exporters.serato_crate import (
        export_serato_crates_by_bucket,
    )
    from sptdl.matcher import match_tracks_to_files
    from sptdl.models import SortDecision
    from sptdl.spotify_client import load_manifest

    # Load plan
    if not plan.exists():
        console.print(f"[bold red]Plan introuvable:[/bold red] {plan}")
        raise typer.Exit(1)
    with open(plan, encoding="utf-8") as f:
        plan_data = json_mod.load(f)
    decisions = [SortDecision.model_validate(d) for d in plan_data]
    console.print(f"[cyan]{len(decisions)}[/cyan] decisions chargees depuis {plan}")

    # Load manifest and resolve files
    m = load_manifest(manifest)
    if not audio_dir.is_dir():
        console.print(
            f"[yellow]Dossier audio introuvable:[/yellow] {audio_dir}. "
            "Les exports seront probablement vides."
        )
    download_results = match_tracks_to_files(m.tracks, audio_dir)
    features = analyze_tracks(m.tracks, download_results)

    # Default: all formats
    formats = [f.lower().strip() for f in format] if format else ["csv", "m3u"]

    for fmt in formats:
        if fmt == "csv":
            export_csv(
                decisions, m.tracks, features, download_results,
                out_dir / "set_plan.csv",
            )
        elif fmt == "m3u":
            export_m3u(
                decisions, m.tracks, download_results,
                out_dir / "set_plan.m3u8",
            )
            export_m3u_by_bucket(
                decisions, m.tracks, download_results, out_dir,
            )
        elif fmt == "serato-crate":
            export_serato_crates_by_bucket(
                decisions, m.tracks, download_results, out_dir,
            )
        else:
            console.print(f"[yellow]Format inconnu: {fmt}[/yellow]")

    console.print(f"\n[bold]Exports termines dans:[/bold] [cyan]{out_dir}[/cyan]")


# ── run (pipeline complet) ──────────────────────────────────────────


@app.command()
def run(
    spotify_url: Annotated[
        Optional[str],
        typer.Option("--spotify-url", help="URL playlist/album Spotify"),
    ] = None,
    csv: Annotated[
        Optional[Path],
        typer.Option("--csv", help="Fichier CSV export Spotify"),
    ] = None,
    profile: Annotated[
        Optional[str],
        typer.Option("--profile", help="Profil DJ"),
    ] = None,
    style_prompt: Annotated[
        Optional[str],
        typer.Option("--style-prompt", help="Instructions de tri libres"),
    ] = None,
    out_dir: Annotated[
        Path,
        typer.Option("--out-dir", help="Dossier de sortie"),
    ] = Path("output"),
    ai_provider: Annotated[
        Optional[str],
        typer.Option("--ai-provider", help="Provider IA: claude, openai, gemini"),
    ] = None,
    no_ai: Annotated[
        bool,
        typer.Option("--no-ai", help="Desactiver l'IA"),
    ] = False,
    concurrency: Annotated[
        int,
        typer.Option("--concurrency", help="Telechargements paralleles"),
    ] = 4,
    resume: Annotated[
        bool,
        typer.Option("--resume", help="Reprendre une execution interrompue"),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Simuler sans telecharger ni ecrire"),
    ] = False,
) -> None:
    """Pipeline complet: ingest -> download -> sort -> export."""
    if not spotify_url and not csv:
        console.print(
            "[bold red]Erreur: specifiez --spotify-url ou --csv[/bold red]"
        )
        raise typer.Exit(1)

    from sptdl.log import setup_logging
    from sptdl.paths import next_output_dir

    resolved_out_dir = next_output_dir(out_dir, allow_existing=resume)
    if resolved_out_dir != out_dir:
        console.print(
            "[yellow]Dossier de sortie existant detecte.[/yellow] "
            f"Utilisation de [cyan]{resolved_out_dir}[/cyan]"
        )

    setup_logging(resolved_out_dir)

    from sptdl.pipeline import run_pipeline

    run_pipeline(
        spotify_url=spotify_url,
        csv_path=csv,
        profile_name=profile or "open_format",
        style_prompt=style_prompt,
        out_dir=resolved_out_dir,
        ai_provider=ai_provider,
        no_ai=no_ai,
        concurrency=concurrency,
        resume=resume,
        dry_run=dry_run,
    )


# ── profile ─────────────────────────────────────────────────────────


@profile_app.command("list")
def profile_list() -> None:
    """Lister les profils DJ disponibles."""
    from rich.table import Table

    from sptdl.analyzer import list_profiles

    table = Table(title="Profils DJ")
    table.add_column("Nom", style="cyan")
    table.add_column("Description")
    table.add_column("Buckets", style="dim")
    table.add_column("Energie", style="green")

    for p in list_profiles():
        table.add_row(
            p.name,
            p.description,
            ", ".join(p.buckets),
            p.energy_curve or "-",
        )

    console.print(table)


@profile_app.command("show")
def profile_show(
    name: Annotated[str, typer.Argument(help="Nom du profil")],
) -> None:
    """Afficher les details d'un profil DJ."""
    from sptdl.analyzer import get_profile

    try:
        p = get_profile(name)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)

    console.print(f"[bold cyan]{p.name}[/bold cyan]")
    console.print(f"  {p.description}")
    console.print(f"  Buckets: {', '.join(p.buckets)}")
    console.print(f"  Courbe: {p.energy_curve or 'libre'}")
    if p.bpm_range:
        console.print(f"  BPM: {p.bpm_range[0]}-{p.bpm_range[1]}")
    console.print(f"\n[dim]{p.system_prompt}[/dim]")


# ── doctor ──────────────────────────────────────────────────────────


@app.command()
def doctor() -> None:
    """Verifier les dependances: yt-dlp, ffmpeg, cles API, versions."""
    import shutil
    import subprocess

    from rich.table import Table

    from sptdl.config import ensure_config

    table = Table(title="sptdl doctor")
    table.add_column("Check", style="cyan")
    table.add_column("Statut")
    table.add_column("Detail", style="dim")

    all_ok = True

    # yt-dlp
    yt_dlp = shutil.which("yt-dlp")
    if yt_dlp:
        try:
            ver = subprocess.check_output(
                ["yt-dlp", "--version"], text=True, timeout=5
            ).strip()
            table.add_row("yt-dlp", "[green]OK[/green]", ver)
        except Exception:
            table.add_row("yt-dlp", "[green]OK[/green]", str(yt_dlp))
    else:
        table.add_row("yt-dlp", "[red]ABSENT[/red]", "pip install yt-dlp")
        all_ok = False

    # ffmpeg
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        try:
            out = subprocess.check_output(
                ["ffmpeg", "-version"], text=True, timeout=5
            )
            ver = out.split("\n")[0].split(" ")[2] if out else "?"
            table.add_row("ffmpeg", "[green]OK[/green]", ver)
        except Exception:
            table.add_row("ffmpeg", "[green]OK[/green]", str(ffmpeg))
    else:
        table.add_row("ffmpeg", "[red]ABSENT[/red]", "brew install ffmpeg")
        all_ok = False

    # Python
    import sys
    table.add_row(
        "Python",
        "[green]OK[/green]",
        f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
    )

    # Config
    config = ensure_config()

    # Spotify
    if config.spotify.client_id:
        table.add_row(
            "Spotify OAuth",
            "[green]Configure[/green]",
            f"client_id: {config.spotify.client_id[:8]}...",
        )
    else:
        table.add_row(
            "Spotify OAuth",
            "[yellow]Non configure[/yellow]",
            "sptdl auth spotify",
        )

    # AI providers
    providers = []
    if config.ai.anthropic_api_key:
        providers.append("claude")
    if config.ai.openai_api_key:
        providers.append("openai")
    if config.ai.gemini_api_key:
        providers.append("gemini")

    if providers:
        table.add_row(
            "AI providers",
            "[green]OK[/green]",
            ", ".join(providers) + f" (defaut: {config.ai.default_provider})",
        )
    else:
        table.add_row(
            "AI providers",
            "[yellow]Aucun[/yellow]",
            "Configurez dans ~/.config/sptdl/config.toml",
        )

    # Serato
    from sptdl.exporters.serato_crate import serato_available

    if serato_available():
        table.add_row("Serato", "[green]Detecte[/green]", "~/Music/_Serato_/")
    else:
        table.add_row("Serato", "[dim]Non detecte[/dim]", "Export M3U disponible")

    # Optional: mutagen
    try:
        import mutagen
        table.add_row("mutagen", "[green]OK[/green]", mutagen.version_string)
    except ImportError:
        table.add_row("mutagen", "[red]ABSENT[/red]", "pip install mutagen")
        all_ok = False

    console.print(table)

    if all_ok:
        console.print("\n[bold green]Tout est bon ![/bold green]")
    else:
        console.print(
            "\n[bold yellow]Certaines dependances manquent.[/bold yellow]"
        )
        raise typer.Exit(1)
