#!/usr/bin/env python3
"""Organise les MP3 téléchargés dans des dossiers par playlist."""

import csv
import os
import re
import shutil
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
DOWNLOADS_DIR = SCRIPT_DIR / "downloads"
PLAYLISTS_DIR = SCRIPT_DIR / "playlists"
MATCH_THRESHOLD = 0.40

# Patterns YouTube à supprimer des noms de fichiers
YOUTUBE_NOISE = [
    r'\(official\s*(music\s*)?video\)',
    r'\(official\s*(hd\s*)?video\)',
    r'\(official\s*lyric\s*video\)',
    r'\(official\s*audio\)',
    r'\(official\s*visualiser\)',
    r'\(clip\s*officiel(\s*hd)?\)',
    r'\(audio\s*officiel\)',
    r'\(video\s*oficial\)',
    r'\(video\)',
    r'\(audio\)',
    r'\(visualizer\)',
    r'\(lyrics?\)',
    r'\[official\s*(music\s*)?video\]',
    r'\[official\s*(4k\s*)?(music\s*)?video\]',
    r'\[4k\s*remaster\]',
    r'\[hd\]',
    r'\bofficial\s*(music\s*)?(video|audio)\s*(hd)?\b',
    r'\bclip\s*officiel(\s*(hd|remasterise))?\b',
    r'\bclip\s*original\b',
    r'\boriginal\s*video\b',
    r'\bvideo\s*hq\b',
    r'\bwith\s*\(lyrics?\)',
    r'\bwith\s*subtitles\b',
    r'#\w+',
]


def normalize(text):
    """Normalise un texte : sans accents, minuscules, sans ponctuation."""
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    text = text.lower()
    text = re.sub(r'\b(feat\.?|ft\.?|featuring)\b', 'feat', text)
    text = text.replace('&', ' ')
    text = re.sub(r'[^\w\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def strip_youtube_noise(text):
    """Supprime les décorations YouTube d'un titre de fichier."""
    for pattern in YOUTUBE_NOISE:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE)
    return text.strip()


def get_track_variants(track_name):
    """Retourne le nom complet + la partie avant ' - ' si présente."""
    variants = [track_name]
    if ' - ' in track_name:
        base = track_name.split(' - ', 1)[0].strip()
        if len(base) >= 3:
            variants.append(base)
    return variants


def score_match(track_name, artist_name, filename):
    """Calcule un score de correspondance entre une entrée CSV et un fichier."""
    fname_stem = filename.removesuffix('.mp3')
    fname_cleaned = strip_youtube_noise(fname_stem)

    n_track = normalize(track_name)
    n_artist = normalize(artist_name)
    n_fname = normalize(fname_cleaned)
    n_query = normalize(track_name + ' ' + artist_name)

    # Signal 1 : SequenceMatcher query complet vs filename
    sm_full = SequenceMatcher(None, n_query, n_fname).ratio()

    # Signal 2 : SequenceMatcher track name vs filename
    sm_track = SequenceMatcher(None, n_track, n_fname).ratio()

    # Signal 3 : Word overlap (mots du query présents dans filename)
    q_words = set(n_query.split())
    f_words = set(n_fname.split())
    word_overlap = len(q_words & f_words) / len(q_words) if q_words else 0

    # Signal 4 : Word coverage (mots du filename présents dans query)
    word_coverage = len(q_words & f_words) / len(f_words) if f_words else 0

    # Bonus : artiste principal présent comme sous-chaîne
    artist_clean = normalize(artist_name.replace('\\', '').split(',')[0].strip())
    artist_bonus = 0.10 if (len(artist_clean) >= 3 and artist_clean in n_fname) else 0

    score = (0.30 * sm_full
             + 0.25 * sm_track
             + 0.25 * word_overlap
             + 0.10 * word_coverage
             + artist_bonus)

    return score


def find_best_match(track_name, artist_name, available_files):
    """Trouve le meilleur fichier correspondant parmi ceux disponibles."""
    best_file = None
    best_score = 0
    variants = get_track_variants(track_name)

    for filename in available_files:
        for variant in variants:
            s = score_match(variant, artist_name, filename)
            if s > best_score:
                best_score = s
                best_file = filename

    if best_score >= MATCH_THRESHOLD:
        return best_file, best_score
    return None, best_score


def resolve_playlist_dir(playlist_name):
    """Resolve a playlist directory safely under PLAYLISTS_DIR.

    Returns None when the playlist name is empty, absolute, or escapes
    the playlists root.
    """
    cleaned = playlist_name.strip()
    if not cleaned:
        return None

    raw = Path(cleaned)
    if raw.is_absolute():
        return None

    candidate = (PLAYLISTS_DIR / raw).resolve()
    playlists_root = PLAYLISTS_DIR.resolve()
    if candidate == playlists_root or playlists_root in candidate.parents:
        return candidate
    return None


def main():
    if len(sys.argv) != 2:
        print("Usage : python organize.py <fichier_csv>")
        sys.exit(1)

    csv_path = Path(sys.argv[1])
    if not csv_path.is_file():
        print(f"Erreur : fichier introuvable : {csv_path}")
        sys.exit(1)

    if not DOWNLOADS_DIR.is_dir():
        print(f"Erreur : dossier introuvable : {DOWNLOADS_DIR}")
        sys.exit(1)

    # Lire le CSV
    entries = []
    try:
        with open(csv_path, newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader)
            name_idx = header.index("Track Name")
            artist_idx = header.index("Artist Name(s)")
            playlist_idx = header.index("Playlist")
            for row in reader:
                entries.append((row[name_idx], row[artist_idx], row[playlist_idx]))
    except ValueError as e:
        print(f"Erreur : colonne manquante dans le CSV : {e}")
        sys.exit(1)

    # Lister les MP3
    available = set(f for f in os.listdir(DOWNLOADS_DIR) if f.lower().endswith('.mp3'))
    if not available:
        print("Aucun fichier MP3 trouvé dans downloads/")
        sys.exit(1)

    print(f"{len(entries)} pistes dans le CSV, {len(available)} fichiers MP3 dans downloads/\n")

    # Matcher et déplacer
    total = len(entries)
    moved = 0
    not_found = []
    invalid_playlists = 0
    claimed = set()

    for i, (track, artist, playlist) in enumerate(entries, 1):
        print(f"[{i}/{total}] {track} — {artist}")
        pool = available - claimed
        match, score = find_best_match(track, artist, pool)

        if match:
            claimed.add(match)
            dest_dir = resolve_playlist_dir(playlist)
            if dest_dir is None:
                invalid_playlists += 1
                print(f"  *** PLAYLIST INVALIDE : {playlist!r}")
                not_found.append((track, artist, score))
                continue
            dest_dir.mkdir(parents=True, exist_ok=True)
            src = DOWNLOADS_DIR / match
            dst = dest_dir / match

            if dst.exists():
                print(f"  *** Déjà présent : {dst.relative_to(SCRIPT_DIR)}")
            else:
                try:
                    shutil.move(str(src), str(dst))
                    moved += 1
                    print(f"  -> {dst.relative_to(SCRIPT_DIR)}  ({score:.2f})")
                except FileNotFoundError:
                    print(f"  *** Fichier disparu : {src.name}")
                    not_found.append((track, artist, score))
        else:
            not_found.append((track, artist, score))
            print(f"  *** PAS DE CORRESPONDANCE (meilleur score : {score:.2f})")

    # Résumé
    print(f"\n{'='*60}")
    print(f"Terminé : {moved}/{total} organisés")
    if not_found:
        print(f"\nNon trouvés ({len(not_found)}) :")
        for track, artist, score in not_found:
            print(f"  - {track} — {artist}  (score {score:.2f})")
    if invalid_playlists:
        print(f"\nPlaylists invalides ignorees : {invalid_playlists}")

    remaining = available - claimed
    if remaining:
        print(f"\nFichiers restants dans downloads/ ({len(remaining)}) :")
        for f in sorted(remaining):
            print(f"  - {f}")


if __name__ == "__main__":
    main()
