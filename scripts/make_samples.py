#!/usr/bin/env python3
"""Write two tiny review images for the inspector. No external imaging library."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "public" / "samples"


def chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png(path: Path, width: int, height: int, pixel) -> None:
    raw = b""
    for y in range(height):
        raw += b"\x00"
        for x in range(width):
            raw += bytes(pixel(x, y))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def gate_pixel(x: int, y: int) -> tuple[int, int, int]:
    if y > 150:
        return (42, 48, 40)
    if 70 < x < 250 and 40 < y < 150:
        return (28, 32, 38)
    if 140 < x < 175 and 95 < y < 150:
        return (18, 18, 20)
    return (18, 28, 48)


def yard_pixel(x: int, y: int) -> tuple[int, int, int]:
    if y > 120:
        return (56, 52, 44)
    if 40 < x < 130 and 70 < y < 130:
        return (36, 78, 122)
    return (24, 36, 58)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    write_png(OUT / "main-gate.png", 320, 180, gate_pixel)
    write_png(OUT / "garage-apron.png", 320, 180, yard_pixel)
    (OUT / "manifest.json").write_text(
        """[
  {"id": "main-gate", "file": "/samples/main-gate.png", "caption": "person in dark clothing standing at the main gate"},
  {"id": "garage-apron", "file": "/samples/garage-apron.png", "caption": "blue Ford F150 spotted at garage"}
]
"""
    )


if __name__ == "__main__":
    main()
