"""Minimal, dependency-free text extraction for text-based PDFs.

This is deliberately narrow: it reads content streams, decompresses FlateDecode
data, and reconstructs text from the operators that simple, non-scanned invoices
use (`Tj`, `TJ`, `Td`, `TD`, `T*`). Scanned PDFs and exotic CID fonts are out of
scope and are reported as empty rather than guessed at.
"""

from __future__ import annotations

import re
import zlib

_TOKEN = re.compile(
    rb"(\((?:\\.|[^\\()])*\))"  # 1: literal string
    rb"|(<[0-9A-Fa-f\s]*>)"       # 2: hex string
    rb"|(\[)"                      # 3: array open
    rb"|(\])"                      # 4: array close
    rb"|([-+]?\d*\.?\d+)"          # 5: number
    rb"|(/[^\s/\[\]<>()]+)"        # 6: name
    rb"|([A-Za-z'\"*]+)"           # 7: operator
    rb"|(\s+)"                     # 8: whitespace
)

_LINE_OPERATORS = {b"Td", b"TD", b"T*", b"ET", b"'", b'"'}


def extract_text(pdf_bytes: bytes) -> str:
    """Return the text content of a simple PDF, or '' when none is found."""
    chunks: list[str] = []
    for match in re.finditer(rb"stream\r?\n", pdf_bytes):
        start = match.end()
        end = pdf_bytes.find(b"endstream", start)
        if end == -1:
            continue

        raw = pdf_bytes[start:end].rstrip(b"\r\n")
        data = _inflate(raw)
        if b"BT" in data and (b"Tj" in data or b"TJ" in data):
            chunks.append(_content_to_text(data))

    text = "\n".join(chunk for chunk in chunks if chunk.strip())
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def is_probably_scanned(pdf_bytes: bytes) -> bool:
    """True when the PDF has no extractable text operators at all."""
    return b"BT" not in pdf_bytes and b"/Image" in pdf_bytes


def _inflate(raw: bytes) -> bytes:
    if not raw:
        return raw
    try:
        return zlib.decompress(raw)
    except zlib.error:
        return raw


def _content_to_text(data: bytes) -> str:
    out: list[str] = []
    for match in _TOKEN.finditer(data):
        if match.group(1):
            out.append(_decode_literal(match.group(1)))
        elif match.group(2):
            out.append(_decode_hex(match.group(2)))
        elif match.group(7):
            if match.group(7) in _LINE_OPERATORS and out and not out[-1].endswith("\n"):
                out.append("\n")
    return "".join(out)


def _decode_literal(raw: bytes) -> str:
    body = raw[1:-1]
    out = bytearray()
    i = 0
    escapes = {
        0x6E: 0x0A,  # n
        0x72: 0x0D,  # r
        0x74: 0x09,  # t
        0x62: 0x08,  # b
        0x66: 0x0C,  # f
        0x28: 0x28,  # (
        0x29: 0x29,  # )
        0x5C: 0x5C,  # backslash
    }
    while i < len(body):
        char = body[i]
        if char != 0x5C:
            out.append(char)
            i += 1
            continue

        i += 1
        if i >= len(body):
            break
        nxt = body[i]
        if nxt in escapes:
            out.append(escapes[nxt])
            i += 1
        elif 0x30 <= nxt <= 0x37:  # octal escape, up to three digits
            value = 0
            digits = 0
            while i < len(body) and digits < 3 and 0x30 <= body[i] <= 0x37:
                value = value * 8 + (body[i] - 0x30)
                i += 1
                digits += 1
            out.append(value & 0xFF)
        elif nxt in (0x0A, 0x0D):  # line continuation
            i += 1
            if nxt == 0x0D and i < len(body) and body[i] == 0x0A:
                i += 1
        else:
            out.append(nxt)
            i += 1

    return out.decode("latin-1", errors="replace")


def _decode_hex(raw: bytes) -> str:
    digits = re.sub(rb"[^0-9A-Fa-f]", b"", raw[1:-1])
    if len(digits) % 2:
        digits += b"0"
    try:
        data = bytes.fromhex(digits.decode("ascii"))
    except ValueError:
        return ""
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", errors="replace")
    return data.decode("latin-1", errors="replace")
