"""Literal filename signal and content-blind selection from an already grouped frame."""

from pathlib import Path
import re

_LETTER = re.compile(r"(?<=[0-9])_[A-Za-z]\Z")


def suffix(name: str) -> bool:
    """Flag only an underscore and one ASCII letter immediately after a digit."""
    return _LETTER.search(Path(name).stem) is not None


def family(name: str) -> str:
    """Return the basename stem with only the qualifying final marker removed."""
    return _LETTER.sub("", Path(name).stem)


def representatives(catalog: dict) -> list[str]:
    """Return present target keys, one per duplicate component, in (sha, base) order.

    Components must already include links through excluded records. The marker
    has no role in choosing the representative.
    """
    selected = {}
    seen = set()
    for key, row in catalog.items():
        if not all(isinstance(row.get(field), bool) for field in ("target", "present")):
            raise ValueError("Expected explicit target and present flags")
        if not (row["target"] and row["present"]):
            continue
        sha, base, component = row["sha"], row["base"], row["component"]
        if not sha or not base or component is None or base in seen:
            raise ValueError("Incomplete or repeated target record")
        seen.add(base)
        order = (sha, base)
        if component not in selected or order < selected[component][0]:
            selected[component] = (order, key)
    return [key for _, key in sorted(selected.values())]
