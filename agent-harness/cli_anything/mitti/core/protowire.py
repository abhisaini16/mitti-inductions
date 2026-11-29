"""Tiny schema-less protobuf + gRPC-web helpers.

Mitti's web app talks to most `s12.*` services over gRPC-web with binary protobuf. We don't have the
.proto files, so requests are built from (field number, value) pairs and responses are decoded
generically: every field becomes {field_number: value | [values]}, nested messages are decoded when
they parse cleanly, and printable bytes become strings.
"""
from __future__ import annotations

import struct
from typing import Any, Iterable


# ── encoding ──────────────────────────────────────────────────────────────

def _varint(n: int) -> bytes:
    if n < 0:
        n += 1 << 64
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def encode(fields: Iterable[tuple[int, Any]]) -> bytes:
    """Encode [(field_no, value)] where value is int/bool (varint), str/bytes (len), or a nested list."""
    out = bytearray()
    for no, value in fields:
        if isinstance(value, bool):
            out += _varint(no << 3) + _varint(int(value))
        elif isinstance(value, int):
            out += _varint(no << 3) + _varint(value)
        elif isinstance(value, (str, bytes)):
            data = value.encode() if isinstance(value, str) else value
            out += _varint((no << 3) | 2) + _varint(len(data)) + data
        elif isinstance(value, (list, tuple)):
            data = encode(value)
            out += _varint((no << 3) | 2) + _varint(len(data)) + data
        else:
            raise TypeError(f"cannot encode {type(value).__name__} for field {no}")
    return bytes(out)


def grpc_web_frame(message: bytes) -> bytes:
    return b"\x00" + struct.pack(">I", len(message)) + message


def grpc_web_unframe(body: bytes) -> tuple[bytes, dict[str, str]]:
    """Return (first data message, trailers)."""
    data = b""
    trailers: dict[str, str] = {}
    i = 0
    while i + 5 <= len(body):
        flag = body[i]
        n = struct.unpack(">I", body[i + 1 : i + 5])[0]
        chunk = body[i + 5 : i + 5 + n]
        i += 5 + n
        if flag & 0x80:
            for line in chunk.decode("utf-8", "replace").split("\r\n"):
                if ":" in line:
                    k, v = line.split(":", 1)
                    trailers[k.strip().lower()] = v.strip()
        elif not data:
            data = chunk
    return data, trailers


# ── decoding ──────────────────────────────────────────────────────────────

def _read_varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = 0
    result = 0
    while True:
        if i >= len(buf):
            raise ValueError("truncated varint")
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, i
        shift += 7
        if shift > 70:
            raise ValueError("varint too long")


def _printable(b: bytes) -> str | None:
    try:
        s = b.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if all(c.isprintable() or c in "\n\r\t" for c in s):
        return s
    return None


def decode(buf: bytes, depth: int = 0) -> dict[int, Any]:
    """Decode a protobuf message without a schema. Raises ValueError if it isn't one."""
    out: dict[int, Any] = {}
    i = 0
    while i < len(buf):
        key, i = _read_varint(buf, i)
        no, wt = key >> 3, key & 7
        if no == 0:
            raise ValueError("field 0")
        if wt == 0:
            val, i = _read_varint(buf, i)
            value: Any = val
        elif wt == 1:
            if i + 8 > len(buf):
                raise ValueError("truncated fixed64")
            value = struct.unpack("<d", buf[i : i + 8])[0]
            i += 8
        elif wt == 2:
            n, i = _read_varint(buf, i)
            if i + n > len(buf):
                raise ValueError("truncated bytes")
            chunk = buf[i : i + n]
            i += n
            value = _interpret(chunk, depth)
        elif wt == 5:
            if i + 4 > len(buf):
                raise ValueError("truncated fixed32")
            value = struct.unpack("<f", buf[i : i + 4])[0]
            i += 4
        else:
            raise ValueError(f"wire type {wt}")
        if no in out:
            if not isinstance(out[no], list) or not getattr(out[no], "_repeated", False):
                lst = _Repeated([out[no]])
                out[no] = lst
            out[no].append(value)
        else:
            out[no] = value
    return out


class _Repeated(list):
    _repeated = True


def _interpret(chunk: bytes, depth: int) -> Any:
    if not chunk:
        return ""
    text = _printable(chunk)
    # short printable strings are almost always strings, not messages
    if text is not None and (len(chunk) < 3 or not _looks_like_message(chunk, depth)):
        return text
    if depth < 12:
        try:
            return decode(chunk, depth + 1)
        except ValueError:
            pass
    return text if text is not None else chunk.hex()


def _looks_like_message(chunk: bytes, depth: int) -> bool:
    try:
        decoded = decode(chunk, depth + 1)
    except ValueError:
        return False
    return bool(decoded)


def to_plain(value: Any) -> Any:
    """Make decode() output JSON-friendly (string keys, lists)."""
    if isinstance(value, dict):
        return {str(k): to_plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_plain(v) for v in value]
    return value


def strings(value: Any) -> list[str]:
    """All string leaves, in order (handy for quick human output)."""
    out: list[str] = []
    if isinstance(value, dict):
        for v in value.values():
            out += strings(v)
    elif isinstance(value, list):
        for v in value:
            out += strings(v)
    elif isinstance(value, str):
        out.append(value)
    return out
