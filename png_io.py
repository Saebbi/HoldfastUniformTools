# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes 8-bit PNGs with numpy and the standard library alone."""
import struct
import zlib

import numpy as np


def write_png(path, img):
    """Writes img (rows from the top; h x w grey, or h x w x 1, 3 or 4 channels; clipped to 0..255)."""
    img = np.ascontiguousarray(np.clip(img, 0, 255).astype(np.uint8))
    if img.ndim == 2:
        img = img[..., None]
    h, w, channels = img.shape
    colour_type = {1: 0, 3: 2, 4: 6}[channels]
    raw = b''.join(b'\x00' + img[y].tobytes() for y in range(h))

    def chunk(t, b):
        return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, colour_type, 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
