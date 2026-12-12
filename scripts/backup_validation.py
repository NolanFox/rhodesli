"""Structural checks shared by volume backup and restore. No object deserialization."""

import ast
import json
import math
import pickletools
import re
from dataclasses import dataclass
from enum import Enum
from io import BytesIO
from struct import error as StructError

_JSON_NAMES = {"identities.json", "photo_index.json", "date_labels.json", "photo_locations.json"}


def _require(condition):
    if not condition:
        raise ValueError("Invalid backup structure")


def _finite_number(text):
    value = float(text)
    _require(math.isfinite(value))
    return value


def _unique_keys(pairs):
    mapping = dict(pairs)
    _require(len(mapping) == len(pairs))
    return mapping


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and "\x00" not in value


def _records(value):
    return isinstance(value, dict) and all(_text(key) and isinstance(row, dict) for key, row in value.items())


def _versioned_registry(root):
    # Only unversioned wrappers may omit fields required by v1. An invalid
    # version must never select that compatibility path (True also equals 1).
    if "schema_version" not in root:
        return False
    version = root["schema_version"]
    _require(type(version) is int and version == 1)
    return True


def _validate_photo_index(root):
    versioned = _versioned_registry(root)
    photos = root.get("photos")
    _require(_records(photos))
    links = root.get("face_to_photo")
    if versioned or "face_to_photo" in root:
        _require(isinstance(links, dict))
        _require(all(_text(face) and _text(pid) and pid in photos for face, pid in links.items()))

    for pid, photo in photos.items():
        # PhotoRegistry.load indexes path and face_ids directly. Unversioned
        # rows can be path-only. Collection and source have reader defaults.
        _require(_text(photo.get("path")))
        # The reader hashes UTF-8 filenames. JSON escapes can hide a lone surrogate.
        photo["path"].encode("utf-8")
        for field in ("source", "collection", "source_url"):
            _require(photo.get(field) is None or isinstance(photo[field], str))
        if versioned or "face_ids" in photo:
            faces = photo.get("face_ids")
            _require(isinstance(faces, list) and all(_text(face) for face in faces))
            if links is not None:
                # Some indexes have sparse reverse maps. Reject contradictions.
                _require(all(links[face] == pid for face in faces if face in links))


def _validate_face_entries(entries):
    # IdentityRegistry accepts both bare references and structured entries.
    _require(isinstance(entries, list))
    for entry in entries:
        _require(_text(entry.get("face_id") if isinstance(entry, dict) else entry))


def _validate_identities(root):
    versioned = _versioned_registry(root)
    identities = root.get("identities")
    _require(_records(identities))
    for key, row in identities.items():
        _require(row.get("identity_id", key) == key)
        _require("state" not in row or _text(row["state"]))
        _require(row.get("name") is None or isinstance(row["name"], str))
        _require(row.get("merged_into") is None or _text(row["merged_into"]))
        for field in ("anchor_ids", "candidate_ids"):
            if field in row:
                _validate_face_entries(row[field])
        if "negative_ids" in row:
            negatives = row["negative_ids"]
            _require(isinstance(negatives, list) and all(_text(ref) for ref in negatives))

    if not versioned and "history" not in root:
        return
    history = root.get("history")
    _require(isinstance(history, list))
    for event in history:
        _require(isinstance(event, dict))
        # get_history and undo index these event fields after loading.
        if versioned:
            _require(all(_text(event.get(field)) for field in ("identity_id", "event_id", "action")))
        if "face_ids" in event:
            _validate_face_entries(event["face_ids"])
        if "metadata" in event:
            _require(isinstance(event["metadata"], dict))


def _validate_json(name, data):
    root = json.loads(
        data.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_finite_number, parse_float=_finite_number
    )
    _require(isinstance(root, dict) and root)
    if name == "identities.json":
        _validate_identities(root)
    elif name == "photo_index.json":
        _validate_photo_index(root)
    elif name == "date_labels.json" and "labels" in root:
        labels = root["labels"]
        _require(isinstance(labels, list) and all(isinstance(row, dict) for row in labels))
    elif name == "photo_locations.json" and ("photos" in root or "locations" in root):
        _require(("photos" in root) != ("locations" in root))
        _require(_records(root.get("photos", root.get("locations"))))
    else:
        # Earlier label and location files were keyed directly by photo.
        _require(not root.keys() & {"identities", "photos", "locations", "labels"} and _records(root))


def _valid_shape(shape):
    return isinstance(shape, tuple) and all(type(n) is int and n > 0 for n in shape)


def _validate_npy(data):
    stream = BytesIO(data)
    _require(stream.read(6) == b"\x93NUMPY")
    version = stream.read(2)
    _require(version in (b"\x01\x00", b"\x02\x00", b"\x03\x00"))
    length = int.from_bytes(stream.read(2 if version[0] == 1 else 4), "little")
    _require(0 < length <= 10_000)
    header = stream.read(length)
    _require(len(header) == length and header.endswith(b"\n") and stream.tell() % 16 == 0)
    # Primitive numeric and object descriptors are ASCII in all three versions.
    node = ast.parse(header.decode("ascii").strip(), mode="eval").body
    _require(isinstance(node, ast.Dict) and len(node.keys) == 3)
    fields = ast.literal_eval(node)
    _require(fields.keys() == {"descr", "shape", "fortran_order"})
    shape, order, descr = fields["shape"], fields["fortran_order"], fields["descr"]
    _require(_valid_shape(shape) and type(order) is bool and isinstance(descr, str))
    if descr == "|O":
        _require(len(shape) == 1)
        _validate_object_stream(stream, len(data), shape, order)
    else:
        _require(1 <= len(shape) <= 2 and re.fullmatch(r"[<>][iuf][248]|\|[iu]1", descr))
        _require(len(data) - stream.tell() == math.prod(shape) * int(descr[-1]))


# Old embeddings are a vector of records, sometimes containing numeric NumPy
# arrays and scalars. Inspect opcode arguments and stack shapes only. Never
# import a referenced global, call a reducer or construct a record from bytes.
class _Global(Enum):
    RECONSTRUCT = "numpy.core.multiarray _reconstruct"
    NDARRAY = "numpy ndarray"
    DTYPE = "numpy dtype"
    SCALAR = "numpy.core.multiarray scalar"
    FROM_BUFFER = "numpy.core.numeric _frombuffer"


@dataclass
class _Dtype:
    code: str
    built: bool = False


@dataclass
class _Array:
    record_shape: tuple | None = None
    built: bool = False


@dataclass
class _List:
    count: int = 0
    records: bool = True


@dataclass
class _Buffer:
    size: int
    type_marker: bool


_DICT = object()
_NUMBER = object()


def _numeric_buffer(dtype, shape, raw):
    _require(isinstance(dtype, _Dtype) and dtype.built and dtype.code[0] != "O")
    _require(_valid_shape(shape) and len(shape) <= 32 and isinstance(raw, _Buffer))
    _require(raw.size == math.prod(shape) * int(dtype.code[1:]))


def _reduction(symbol, args):
    _require(isinstance(args, tuple))
    if symbol is _Global.RECONSTRUCT:
        array_type, shape, marker = args
        _require(array_type is _Global.NDARRAY and shape == (0,))
        _require(isinstance(marker, _Buffer) and marker.type_marker)
        return _Array()
    if symbol is _Global.DTYPE:
        code, align, copy = args
        _require(isinstance(code, str) and re.fullmatch(r"O[48]|[iuf][248]|[iub]1", code))
        _require(align is False and copy is True)
        return _Dtype(code)
    if symbol is _Global.SCALAR:
        dtype, raw = args
        _numeric_buffer(dtype, (), raw)
        return _NUMBER
    if symbol is _Global.FROM_BUFFER:
        raw, dtype, shape, order = args
        _require(order in ("C", "F"))
        _numeric_buffer(dtype, shape, raw)
        return _Array(built=True)
    raise ValueError("Unexpected reduction")


def _check_build(target, state):
    _require(isinstance(state, tuple))
    if isinstance(target, _Dtype):
        _require(not target.built and len(state) == 8 and state[0] == 3 and state[1] in ("|", "<", ">", "="))
        _require(state[2:7] == (None, None, None, -1, -1) and type(state[7]) is int)
    else:
        _require(isinstance(target, _Array) and not target.built)
        version, shape, dtype, order, payload = state
        _require(version == 1 and _valid_shape(shape) and type(order) is bool)
        _require(isinstance(dtype, _Dtype) and dtype.built)
        if dtype.code.startswith("O"):
            _require(isinstance(payload, _List) and payload.records and shape == (payload.count,))
            target.record_shape = (shape, order)
        else:
            _numeric_buffer(dtype, shape, payload)
    target.built = True


def _check_items(target, items, append):
    if append:
        _require(isinstance(target, _List))
        target.count += len(items)
        target.records &= all(item is _DICT for item in items)
    else:
        _require(target is _DICT and len(items) % 2 == 0)
        _require(all(isinstance(key, (str, int)) for key in items[::2]))


def _validate_object_stream(stream, end, shape, order):
    start = stream.tell()
    protocol = frame_end = 0
    stack, marks, memo = [], [], []
    for opcode, arg, pos in pickletools.genops(stream):
        op = opcode.name
        if pos == start:
            _require(op == "PROTO" and arg in (3, 4, 5))
            protocol = arg
            continue
        _require(opcode.proto <= protocol)
        if pos < frame_end:
            _require(op != "FRAME" and stream.tell() <= frame_end)
        if op == "FRAME":
            frame_end = stream.tell() + arg
            _require(frame_end <= end)
        elif op in ("BINPUT", "LONG_BINPUT", "MEMOIZE"):
            _require(arg is None or arg == len(memo))
            memo.append(stack[-1])
        elif op in ("BINGET", "LONG_BINGET"):
            stack.append(memo[arg])
        elif op == "GLOBAL":
            stack.append(_Global(arg.replace("numpy._core.", "numpy.core.")))
        elif op == "STACK_GLOBAL":
            name, module = stack.pop(), stack.pop()
            _require(isinstance(module, str) and isinstance(name, str))
            stack.append(_Global(module.replace("numpy._core.", "numpy.core.") + " " + name))
        elif op in ("SHORT_BINBYTES", "BINBYTES", "BINBYTES8", "BYTEARRAY8"):
            # Do not keep every nested array's bytes alive in the memo.
            stack.append(_Buffer(len(arg), arg == b"b"))
        elif op in ("BININT", "BININT1", "BININT2", "LONG1", "LONG4", "BINFLOAT"):
            stack.append(arg)
        elif op in ("BINUNICODE", "SHORT_BINUNICODE", "BINUNICODE8"):
            stack.append(arg)
        elif op in ("NONE", "NEWTRUE", "NEWFALSE"):
            stack.append({"NONE": None, "NEWTRUE": True, "NEWFALSE": False}[op])
        elif op == "MARK":
            marks.append(stack)
            stack = []
        elif op in ("TUPLE", "APPENDS", "SETITEMS"):
            items, stack = stack, marks.pop()
            if op == "TUPLE":
                stack.append(tuple(items))
            else:
                _check_items(stack[-1], items, op == "APPENDS")
        elif op == "EMPTY_TUPLE":
            stack.append(())
        elif op in ("TUPLE1", "TUPLE2", "TUPLE3"):
            count = int(op[-1])
            _require(len(stack) >= count)
            stack[-count:] = [tuple(stack[-count:])]
        elif op == "EMPTY_LIST":
            stack.append(_List())
        elif op == "EMPTY_DICT":
            stack.append(_DICT)
        elif op in ("APPEND", "SETITEM"):
            count = 1 if op == "APPEND" else 2
            _require(len(stack) > count)
            _check_items(stack[-count - 1], stack[-count:], op == "APPEND")
            del stack[-count:]
        elif op == "REDUCE":
            args = stack.pop()
            stack[-1] = _reduction(stack[-1], args)
        elif op == "BUILD":
            state = stack.pop()
            _check_build(stack[-1], state)
        elif op == "STOP":
            _require(stream.tell() == end and not marks and len(stack) == 1)
            _require(isinstance(stack[0], _Array) and stack[0].record_shape == (shape, order))
            return
        else:
            raise ValueError("Unexpected object array opcode")
    raise ValueError("Missing object array terminator")


def validate_member(name: str, data: bytes) -> None:
    """Reject malformed or unsupported members, even if their manifest hashes match."""
    if not isinstance(name, str):
        raise ValueError("Missing backup member name")
    if not isinstance(data, bytes) or not data:
        raise ValueError(f"Missing backup member bytes: {name}")
    if name != "embeddings.npy" and name not in _JSON_NAMES:
        raise ValueError("Unknown backup member")
    try:
        if name == "embeddings.npy":
            _validate_npy(data)
        else:
            _validate_json(name, data)
    except (ValueError, TypeError, IndexError, OverflowError, SyntaxError, RecursionError, StructError) as exc:
        raise ValueError(f"Invalid backup member: {name}") from exc
