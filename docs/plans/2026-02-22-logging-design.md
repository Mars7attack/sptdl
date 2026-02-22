# Logging centralisé pour spt-dl

## Problème

Le logging est quasi inexistant. Seuls `config.py` et `matcher.py` utilisent `logging`.
Le flag `--log-level` est accepté mais jamais appliqué. Toutes les erreurs passent par
`console.print()` et disparaissent à la fermeture du terminal. Les erreurs de download
sont tronquées à 300 caractères sans stack traces.

## Décision

Approche A : logging Python standard centralisé avec fichier persistant.

## Design

### Nouveau module `src/sptdl/log.py`

- `setup_logging(output_dir: Path, level: str = "DEBUG") -> None`
- Configure le logger racine `sptdl` avec un `RotatingFileHandler`
- Fichier : `{output_dir}/sptdl.log` (max 5 fichiers × 5 MB)
- Format : `[2025-02-22 14:30:01.123] [sptdl.downloader] [INFO ] message`
- Niveau fichier : toujours DEBUG

### Instrumentation par module

| Module | INFO | DEBUG | WARNING | ERROR |
|---|---|---|---|---|
| spotify_client | Début ingestion, URL parsé, nb tracks | Détails par track | Doublons supprimés | Erreurs API Spotify |
| downloader | Début/fin download par track, requête YT | Commande yt-dlp, stdout/stderr complet | Retry avec backoff | Échec final, erreur complète |
| tagger | Fichier taggé | Metadata embedée | Tag échoué | — |
| matcher | (existant) | (existant) | (existant) | — |
| analyzer | Début analyse, nb tracks | Features par track | — | — |
| ai_sorter | Provider utilisé, nb tracks | Prompt envoyé, réponse | Fallback heuristique | Erreur API, parsing JSON |
| pipeline | Début/fin phase, durée | — | — | Erreur fatale + traceback |

### Points d'intégration

- **CLI** (`cli.py`) : `setup_logging()` au démarrage, brancher `--log-level`
- **TUI** (`tui/app.py`) : `setup_logging()` dans `_run_pipeline()`
- Les `console.print()` existants restent en place, doublés de `log.xxx()`

### Ce qui ne change pas

- UX du TUI (pas de panel de logs)
- Comportement des `console.print()` existants
- Format de sortie des exports
