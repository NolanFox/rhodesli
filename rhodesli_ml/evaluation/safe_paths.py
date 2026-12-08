"""Write guard for offline research scripts: never overwrite inputs or archive data."""

from __future__ import annotations

from pathlib import Path

PROTECTED_NAMES = {"embeddings.npy", "identities.json", "photo_index.json", "face_alignments.json",
                   "date_labels.json", "gedcom_matches.json", "file_hashes.json"}


def assert_safe_output(out: Path | str, *, inputs: list[Path | str] = (), protected_dirs: list[Path | str] = ()) -> Path:
    """Raise ValueError if ``out`` is an input, a canonical archive file, or inside a protected dir."""
    o = Path(out).expanduser().resolve()
    if o.name in PROTECTED_NAMES:
        raise ValueError(f"refusing to write canonical archive file name: {o}")
    for i in inputs:
        if i and o == Path(i).expanduser().resolve():
            raise ValueError(f"refusing to overwrite an input: {o}")
    for d in protected_dirs:
        if d:
            dd = Path(d).expanduser().resolve()
            if o == dd or dd in o.parents:
                raise ValueError(f"refusing to write inside protected directory {dd}: {o}")
    return o
