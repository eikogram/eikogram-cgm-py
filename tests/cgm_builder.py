"""Byte-exact CGM fixture builders, independent of the library under test.

A restatement of the framing rules of ISO/IEC 8632-3 (the 16-bit header word,
the long-form partition words with their continuation bit and padding) so the
suite never builds a fixture with the code it is checking.
"""

from __future__ import annotations


def element(class_: int, id: int, params: bytes = b"") -> bytes:
    """Frame one element: short form, or long form above 30 parameter octets."""
    params = bytes(params)
    if len(params) > 30:
        header = (class_ << 12) | ((id & 0x7F) << 5) | 31
        out = header.to_bytes(2, "big")
        chunks = [params[i : i + 0x7FFF] for i in range(0, len(params), 0x7FFF)]
        for index, chunk in enumerate(chunks):
            word = len(chunk) & 0x7FFF
            if index + 1 < len(chunks):
                word |= 0x8000
            out += word.to_bytes(2, "big") + chunk
            if len(chunk) % 2 == 1:
                out += b"\x00"
        return out
    header = (class_ << 12) | ((id & 0x7F) << 5) | len(params)
    out = header.to_bytes(2, "big") + params
    if len(params) % 2 == 1:
        out += b"\x00"
    return out


def cat(*parts: bytes) -> bytes:
    return b"".join(parts)


def i16s(*values: int) -> bytes:
    out = b""
    for value in values:
        out += (value & 0xFFFF).to_bytes(2, "big")
    return out


def point(x: int, y: int) -> bytes:
    return i16s(x, y)


def extent(x1: int, y1: int, x2: int, y2: int) -> bytes:
    return i16s(x1, y1, x2, y2)


def rgb(r: int, g: int, b: int) -> bytes:
    return bytes([r, g, b])


def string(value: str) -> bytes:
    raw = value.encode()
    assert len(raw) < 255
    return bytes([len(raw)]) + raw


def fixed16_16(value: float) -> bytes:
    return int(round(value * 65536)).to_bytes(4, "big", signed=True)


def minimal_bytes_with(*elements: bytes) -> bytes:
    """BEGIN METAFILE "t", METAFILE VERSION 1, ``elements``, END METAFILE."""
    return cat(
        element(0, 1, string("t")),
        element(1, 1, i16s(1)),
        *elements,
        element(0, 2),
    )


def webcgm_prefix() -> bytes:
    return cat(
        element(0, 1, string("webcgm")),
        element(1, 1, i16s(1)),
        element(1, 2, string("ProfileId:WebCGM ProfileEd:2.1 ColourClass:colour")),
        element(1, 15, string("DRAWINGPLUS")),
        element(1, 12, i16s(1)),
        element(0, 3, string("P")),
        element(2, 1, i16s(1) + fixed16_16(1.0)),
        element(2, 6, i16s(0, 0, 100, 100)),
        element(0, 4),
    )


def webcgm_valid_bytes() -> bytes:
    return cat(
        webcgm_prefix(),
        element(2, 2, i16s(1)),
        element(5, 4, rgb(255, 0, 0)),
        element(4, 1, i16s(1, 1, 10, 10)),
        element(0, 5),
        element(0, 2),
    )
