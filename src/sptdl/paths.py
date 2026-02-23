"""Path helpers for output directory selection."""

from __future__ import annotations

import re
from pathlib import Path

_TRAILING_INDEX_RE = re.compile(r"^(?P<base>.+)_(?P<index>\d+)$")


def next_output_dir(base_dir: Path, *, allow_existing: bool = False) -> Path:
    """Return a writable output directory path.

    If ``allow_existing`` is False and *base_dir* already exists, return an
    incremented sibling path using ``_<n>`` suffixes (``output``,
    ``output_1``, ``output_2``, ...).
    """
    if allow_existing or not base_dir.exists():
        return base_dir

    match = _TRAILING_INDEX_RE.match(base_dir.name)
    if match:
        root_name = match.group("base")
        next_index = int(match.group("index")) + 1
    else:
        root_name = base_dir.name
        next_index = 1

    while True:
        candidate = base_dir.parent / f"{root_name}_{next_index}"
        if not candidate.exists():
            return candidate
        next_index += 1
