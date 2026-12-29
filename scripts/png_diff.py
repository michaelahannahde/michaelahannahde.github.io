"""Pixel comparison of two PNG screenshots, using only the Python standard library.

Why this exists: two screenshots of an unchanged page are not always
byte-identical (Chrome dithers colours by one level now and then, measured
2026-12-29), so check_angel.py compares decoded pixels with a tolerance
instead of comparing bytes.

Supports what Chrome's screenshots use: 8-bit RGB or RGBA, not interlaced.
"""

from __future__ import annotations

import struct
import zlib

PNG_SIGNATURE_LENGTH = 8
CHUNK_HEADER_LENGTH = 8
CHUNK_OVERHEAD = 12  # length + type + CRC
BIT_DEPTH = 8
CHANNELS_BY_COLOR_TYPE = {2: 3, 6: 4}  # RGB, RGBA
COLOR_CHANNELS = 3  # alpha is ignored when comparing
# Differences up to this many levels (of 255) count as equal: the measured
# noise between two screenshots of an unchanged page (1 level) plus a small
# margin. Kept low so even a faint angel character behind a card would count.
NOISE_LEVELS = 4


def changed_pixels(first: bytes, second: bytes) -> int:
    """Count pixels whose colour differs by more than NOISE_LEVELS in any channel.

    Raises ValueError when the images differ in size or use an unsupported format.
    """
    width, height, channels_a, rows_a = _decode(first)
    width_b, height_b, channels_b, rows_b = _decode(second)
    if (width, height) != (width_b, height_b):
        raise ValueError(f"size differs: {width}x{height} vs {width_b}x{height_b}")
    count = 0
    for row_a, row_b in zip(rows_a, rows_b):
        for x in range(width):
            if any(
                abs(row_a[x * channels_a + k] - row_b[x * channels_b + k]) > NOISE_LEVELS
                for k in range(COLOR_CHANNELS)
            ):
                count += 1
    return count


def _decode(png: bytes) -> tuple[int, int, int, list[bytearray]]:
    """Return width, height, channels and the unfiltered pixel rows."""
    position = PNG_SIGNATURE_LENGTH
    compressed = b""
    width = height = channels = 0
    while position < len(png):
        length, kind = struct.unpack(">I4s", png[position : position + CHUNK_HEADER_LENGTH])
        data = png[position + CHUNK_HEADER_LENGTH : position + CHUNK_HEADER_LENGTH + length]
        if kind == b"IHDR":
            width, height, depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", data)
            if depth != BIT_DEPTH or color_type not in CHANNELS_BY_COLOR_TYPE or interlace:
                raise ValueError(f"unsupported PNG: depth {depth}, colour type {color_type}, interlace {interlace}")
            channels = CHANNELS_BY_COLOR_TYPE[color_type]
        elif kind == b"IDAT":
            compressed += data
        position += CHUNK_OVERHEAD + length
    return width, height, channels, _unfilter(zlib.decompress(compressed), width * channels, height, channels)


def _unfilter(raw: bytes, stride: int, height: int, channels: int) -> list[bytearray]:
    """Undo the per-row PNG filters (None, Sub, Up, Average, Paeth)."""
    rows: list[bytearray] = []
    previous = bytearray(stride)
    offset = 0
    for _ in range(height):
        filter_type = raw[offset]
        row = bytearray(raw[offset + 1 : offset + 1 + stride])
        offset += 1 + stride
        for x in range(stride):
            left = row[x - channels] if x >= channels else 0
            up = previous[x]
            up_left = previous[x - channels] if x >= channels else 0
            row[x] = (row[x] + _predict(filter_type, left, up, up_left)) & 0xFF
        rows.append(row)
        previous = row
    return rows


def _predict(filter_type: int, left: int, up: int, up_left: int) -> int:
    """The predictor a PNG filter adds back to each byte."""
    if filter_type == 1:
        return left
    if filter_type == 2:
        return up
    if filter_type == 3:
        return (left + up) // 2
    if filter_type == 4:
        estimate = left + up - up_left
        distance_left, distance_up, distance_up_left = abs(estimate - left), abs(estimate - up), abs(estimate - up_left)
        if distance_left <= distance_up and distance_left <= distance_up_left:
            return left
        return up if distance_up <= distance_up_left else up_left
    return 0
