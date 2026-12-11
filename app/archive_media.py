"""Reverse lookups for archive media. A filename alone never grants access."""

from pathlib import PurePosixPath
import re

from app.utils import sanitize_stem


def valid_filename(name):
    return (
        isinstance(name, str)
        and name not in {"", ".", ".."}
        and not any(char in name for char in ("/", "\\", "\x00"))
    )


class PhotoFiles:
    """Index original and reverse claims, including those outside the selected archive."""

    def __init__(self, files, aliases, registry, cache):
        self.files = files
        self.originals = {}
        self.registered_backs = set()
        self.back_owners = {}
        self.back_names = {}
        for raw_id, row in registry.items():
            pid = aliases.get(raw_id, raw_id)
            filename = PurePosixPath(row["path"]).name
            self.originals.setdefault(filename, set()).add(pid)
            back = row.get("back_image")
            if valid_filename(back):
                self.registered_backs.add(back)
                self._link(pid, back)
        for pid, row in cache.items():
            back = row.get("back_image")
            if valid_filename(back):
                self._link(pid, back)

    def _link(self, pid, name):
        self.back_owners.setdefault(name, set()).add(pid)
        self.back_names.setdefault(pid, set()).add(name)

    def owner(self, name, *, parent=None, write=False):
        """Return a cache ID for the caller to check against archive membership."""
        if parent is not None and not write and self.back_names.get(parent) != {name}:
            return None

        # A back reference can point at an existing original but cannot reassign it.
        if name in self.files or name in self.originals:
            owners = self.files.get(name)
            if owners and len(owners) == 1 and owners == self.originals.get(name):
                return next(iter(owners))
            return None

        # A cache-only back is descriptive metadata. Serving bytes or accepting a
        # write needs an existing durable attachment, never just the submitted name.
        if (parent is None or write) and name not in self.registered_backs:
            return None
        owners = self.back_owners.get(name, ())
        if len(owners) != 1:
            return None
        owner = next(iter(owners))
        if parent is not None and parent != owner:
            return None
        return owner if self.back_names[owner] == {name} else None


def legacy_crops(faces):
    """Invert resolve_face_image_url's lossy stem normalization before filtering owners."""
    index = {}
    for fid in faces:
        if not isinstance(fid, str) or ":face" not in fid:
            continue
        stem, _, suffix = fid.rpartition(":face")
        try:
            number = int(suffix)
        except ValueError:
            continue
        index.setdefault((sanitize_stem(stem), str(number)), set()).add(fid)
    return index


def legacy_key(filename):
    match = re.fullmatch(r"([a-z0-9_]*)_[0-9]+(?:\.[0-9]+)?_([0-9]+)\.jpg", filename)
    return match.groups() if match else None
