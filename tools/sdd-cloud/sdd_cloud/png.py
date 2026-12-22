"""Reading and writing PNG pictures with Python's own zlib, for the laptop picture check (spec
NFR-14; tasks T071, T072). No image library: implementation-notes.md T071 says why.

Only the form screenshots take is read: 8 bits per channel; grey, grey with alpha, RGB or RGB with
alpha; not interlaced. A picture is kept as rows of RGB bytes (3 bytes a pixel). Alpha is dropped:
screenshots are opaque. The format's rules (chunks, the five row filters) are the PNG
specification's; the comments name them.
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

SIGNATURE = b"\x89PNG\r\n\x1a\n"

# Channels per pixel for each colour type this module reads: grey, RGB, grey with alpha, RGBA.
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}


@dataclass(frozen=True)
class Picture:
    width: int
    height: int
    rows: list   # one bytes object per row: red, green and blue of each pixel in turn

    @property
    def size(self) -> str:
        return f"{self.width}x{self.height}"


def read_png(data: bytes) -> Picture:
    """The picture in a PNG file's bytes. Raises ValueError for any other form."""
    if not data.startswith(SIGNATURE):
        raise ValueError("not a PNG file")
    header, compressed = None, []
    position = len(SIGNATURE)
    while position < len(data):   # chunks: length, name, body, checksum
        length, name = struct.unpack(">I4s", data[position:position + 8])
        body = data[position + 8:position + 8 + length]
        if name == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif name == b"IDAT":
            compressed.append(body)
        elif name == b"IEND":
            break
        position += 12 + length
    if header is None:
        raise ValueError("not a PNG file: no IHDR chunk")
    width, height, depth, colour, _, _, interlace = header
    if depth != 8 or colour not in CHANNELS or interlace:
        raise ValueError(f"cannot read a PNG with bit depth {depth}, colour type {colour} and interlace "
                         f"{interlace}: only 8-bit grey or RGB, with or without alpha, not interlaced")

    step = CHANNELS[colour]
    stride = width * step
    raw = zlib.decompress(b"".join(compressed))
    rows, prior = [], bytearray(stride)
    for y in range(height):   # each row: one filter byte, then the filtered bytes
        start = y * (stride + 1)
        line = unfilter(raw[start], bytearray(raw[start + 1:start + 1 + stride]), prior, step)
        rows.append(as_rgb(line, colour))
        prior = line
    return Picture(width, height, rows)


def unfilter(kind: int, line: bytearray, prior: bytearray, step: int) -> bytearray:
    """Undo one row's filter. Each byte was stored as its difference from a guess made from the byte
    to its left (`step` bytes back), the byte above, or both; filter 4 is Paeth's guess."""
    if kind == 0:
        return line
    if kind == 2:
        return bytearray((value + up) & 255 for value, up in zip(line, prior))
    if kind not in (1, 3, 4):
        raise ValueError(f"unknown PNG row filter {kind}")
    for i in range(len(line)):
        left = line[i - step] if i >= step else 0
        if kind == 1:
            guess = left
        elif kind == 3:
            guess = (left + prior[i]) >> 1
        else:
            guess = paeth(left, prior[i], prior[i - step] if i >= step else 0)
        line[i] = (line[i] + guess) & 255
    return line


def paeth(left: int, up: int, up_left: int) -> int:
    """The neighbour nearest to left + up - up_left; ties go to left, then up."""
    estimate = left + up - up_left
    to_left, to_up, to_up_left = abs(estimate - left), abs(estimate - up), abs(estimate - up_left)
    if to_left <= to_up and to_left <= to_up_left:
        return left
    return up if to_up <= to_up_left else up_left


def as_rgb(line: bytearray, colour: int) -> bytes:
    """One row as RGB bytes, whatever the colour type."""
    if colour == 2:
        return bytes(line)
    if colour in (0, 4):
        grey = line if colour == 0 else line[0::2]   # grey with alpha: every other byte is grey
        rgb = bytearray(len(grey) * 3)
        rgb[0::3] = rgb[1::3] = rgb[2::3] = grey
        return bytes(rgb)
    rgb = bytearray(len(line) // 4 * 3)   # RGB with alpha: drop every fourth byte
    for channel in range(3):
        rgb[channel::3] = line[channel::4]
    return bytes(rgb)


def write_png(picture: Picture) -> bytes:
    """A PNG file of the picture: RGB, 8 bits per channel, no row filter."""
    raw = b"".join(b"\x00" + row for row in picture.rows)
    header = struct.pack(">IIBBBBB", picture.width, picture.height, 8, 2, 0, 0, 0)
    return SIGNATURE + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def chunk(name: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))
