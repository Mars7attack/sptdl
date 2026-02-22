# Design: TUI Interactive DJ Console

## Resume

Transformer l'experience CLI `sptdl` en une interface terminal interactive qui reprend les codes visuels de l'univers DJ (table de mixage, faders, VU-metres, boutons rotatifs). Mode hybride : wizard pour configurer, puis dashboard live pendant l'execution.

## Direction artistique

**Style :** Skeuomorphisme ASCII reprenant les codes visuels DJ.

**Palette "Soft Gradient" :**

| Role | Couleur | Hex |
|------|---------|-----|
| Cadres/bordures | Violet | `#8B5CF6` |
| Logo/titres | Bleu → violet → rose | `#60A5FA` → `#8B5CF6` → `#F9A8D4` |
| Selection active | Violet clair | `#C084FC` |
| Barres progression | Violet moyen | `#A78BFA` |
| Texte principal | Blanc | `#FFFFFF` |
| Texte secondaire | Lavande | `#A5B4FC` |
| Succes | Vert emeraude | `#34D399` |
| Erreur | Rose-rouge | `#FB7185` |

## Vocabulaire visuel DJ

| Element UI | Metaphore DJ | Usage |
|---|---|---|
| `(( ))` boutons rotatifs | Bouton cranté console | Choix source URL/CSV |
| Faders verticaux `┊ █ ●` | Faders de canal | Selection profil DJ |
| `▐░▓█▓░▌` bandeau | LED strip | Decoration titres de section |
| Barres `█░` horizontales | VU-metres LED | Progression pipeline |
| `▶▶` | Bouton PLAY | Lancer le pipeline |
| `↳ Track ... ● downloading` | Now Playing / CDJ | Feed temps reel |
| `├──┼──┼──┤` graduations | Graduations fader | Echelle progression |
| `╔══╗ ║ ║ ╚══╝` panneau | Chassis console | Groupement sections |

**Principe :** pas d'elements hors univers DJ. Pas d'emojis random, pas de spinners generiques.

## Flow utilisateur

```
sptdl (sans arguments)
  │
  ├─ 1. LOGO — Header permanent
  │
  ├─ 2. WIZARD (3 panneaux interactifs)
  │     a. SOURCE — boutons rotatifs URL/CSV + saisie
  │     b. CHANNEL — faders profil + style prompt optionnel
  │     c. CONFIRM — recapitulatif + bouton PLAY
  │
  ├─ 3. DASHBOARD LIVE
  │     - 4 VU-metres (ingest/download/sort/export)
  │     - Feed "now playing" des pistes en cours
  │     - Stats live (OK/skip/fail)
  │
  └─ 4. RESUME FINAL — tableau recap + chemins exports
```

- Chaque ecran wizard remplace le precedent (navigation, pas scroll)
- Fleches haut/bas pour selectionner, Entree pour valider
- Escape/Ctrl+C pour annuler proprement
- Dashboard update en place (comme htop)
- A la fin, retour terminal normal avec resume statique
- Les commandes individuelles (sptdl ingest, download, etc.) restent disponibles

## Mockup de reference

```
 ╔══════════════════════════════════════════════════════════════╗
 ║                                                              ║
 ║   ███████╗██████╗ ████████╗     ██████╗ ██╗                 ║
 ║   ██╔════╝██╔══██╗╚══██╔══╝     ██╔══██╗██║                 ║
 ║   ███████╗██████╔╝   ██║  █████╗██║  ██║██║                 ║
 ║   ╚════██║██╔═══╝    ██║  ╚════╝██║  ██║██║                 ║
 ║   ███████║██║        ██║        ██████╔╝███████╗            ║
 ║   ╚══════╝╚═╝        ╚═╝        ╚═════╝ ╚══════╝            ║
 ║                    DJ Intelligent                            ║
 ╚══════════════════════════════════════════════════════════════╝

 ┌─ INPUT ▐░▓█▓░▌─────────────────────────────────────────────┐
 │                                                              │
 │  ◉ (( )) URL Spotify      ○ (( )) Fichier CSV              │
 │                                                              │
 │  URL: https://open.spotify.com/playlist/37i9dQ...           │
 │                                                              │
 └──────────────────────────────────────────────────────────────┘

 ┌─ CHANNEL SELECT ▐░▓█▓░▌────────────────────────────────────┐
 │                                                              │
 │  ┊   ┊   ╽   ┊       ░▒▓█  warmup       Montee prog.      │
 │  ┊   ┊   █   ┊       ████  prime_time ◀ Energie max        │
 │  ┊   ┊   █   ┊       █▓▒░  closing      Descente           │
 │  ┊   ┊   ●   ┊       █▒█▒  open_format  Multi-genre        │
 │  W   P   C   O                                              │
 │                                                              │
 │  STYLE ──┤ que du disco, transitions douces         ├──     │
 │                                                              │
 └──────────────────────────────────────────────────────────────┘

          ╔══════════════════════════════╗
          ║    ▶▶  LANCER LE SET  ▶▶    ║
          ╚══════════════════════════════╝

 ┌─ VU-METRE ▐░▓█▓░▌──────────────────────────────────────────┐
 │                                                              │
 │  INGEST    ██████████████████████████████████████  171  DONE │
 │  DOWNLOAD  █████████████████████████░░░░░░░░░░░░  67%  LIVE │
 │  SORT      ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░   ·   ··· │
 │  EXPORT    ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░   ·   ··· │
 │            ├──────┼──────┼──────┼──────┼──────┤              │
 │            0     25     50     75    100    %                │
 │                                                              │
 │  NOW ↳ Donna Summer - Hot Stuff .............. ● downloading │
 │      ↳ Bee Gees - Stayin' Alive .............. ✓ OK         │
 │      ↳ Earth Wind Fire - September ........... ✓ OK         │
 │                                                              │
 └──────────────────────────────────────────────────────────────┘
```

## Stack technique

**Framework :** Textual (du meme ecosysteme que Rich).

- Apps plein ecran avec widgets composables
- Gestion clavier native (fleches, Entree, Escape)
- Styling CSS-like pour la palette
- Compatible avec Rich renderables existants
- Bonne gestion des updates live (reactif)

**Dependance :** ajout de `"textual>=0.50"` dans pyproject.toml.

**Coexistence :** les commandes Typer existantes restent inchangees. Seul `sptdl` sans arguments lance l'app Textual.

## Architecture fichiers

```
src/sptdl/
├── cli.py                    # Inchange — commandes Typer
├── tui/                      # NOUVEAU
│   ├── __init__.py
│   ├── app.py                # App Textual principale
│   ├── theme.py              # Palette, constantes couleurs
│   ├── widgets/
│   │   ├── __init__.py
│   │   ├── logo.py           # Header ASCII art SPT-DL
│   │   ├── source_panel.py   # Boutons rotatifs URL/CSV + input
│   │   ├── channel_panel.py  # Faders profil + style prompt
│   │   ├── launch_button.py  # Bouton PLAY
│   │   ├── vu_meter.py       # Barre progression VU-metre
│   │   └── now_playing.py    # Feed temps reel pistes
│   └── screens/
│       ├── __init__.py
│       ├── wizard.py         # Ecran wizard (source+channel+confirm)
│       └── dashboard.py      # Ecran live pipeline (VU-metres+feed)
```

**Point d'entree :** `cli.py` callback detecte aucune commande → lance `SptdlApp().run()`.

**Zero duplication :** le TUI appelle les memes fonctions backend (`run_pipeline`, `ingest_csv`, etc.).
