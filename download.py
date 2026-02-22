import csv
import subprocess
import sys
import os

CSV_FILE = os.path.join(os.path.dirname(__file__), "borissss.csv")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "downloads")

os.makedirs(OUTPUT_DIR, exist_ok=True)

tracks = []
with open(CSV_FILE, newline="", encoding="utf-8") as f:
    reader = csv.reader(f)
    header = next(reader)
    name_idx = header.index("Track Name")
    artist_idx = header.index("Artist Name(s)")
    for row in reader:
        tracks.append((row[name_idx], row[artist_idx]))

total = len(tracks)
failed = []

for i, (name, artist) in enumerate(tracks, 1):
    query = f"{name} {artist}"
    print(f"\n[{i}/{total}] {name} — {artist}")
    cmd = [
        "yt-dlp",
        "--extract-audio",
        "--audio-quality", "0",
        "--no-playlist",
        "--embed-metadata",
        "--embed-thumbnail",
        "--convert-thumbnails", "jpg",
        "-o", os.path.join(OUTPUT_DIR, "%(title)s.%(ext)s"),
        f"ytmsearch1:{query}",
    ]
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError:
        print(f"  *** ERREUR sur : {name} — {artist}")
        failed.append((name, artist))

print(f"\n{'='*60}")
print(f"Terminé : {total - len(failed)}/{total} téléchargés")
if failed:
    print("Échecs :")
    for name, artist in failed:
        print(f"  - {name} — {artist}")
