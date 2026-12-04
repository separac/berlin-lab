"""Minimal SPZ v2 writer for Gaussian splats (Niantic's compressed splat format).

CesiumJS loads splats only as glTF with ``KHR_gaussian_splatting`` and
``KHR_gaussian_splatting_compression_spz_2``, so the pipeline has to write SPZ.
Layout (all little-endian, the whole stream gzip-compressed):

  header   magic "NGSP" (0x5053474E), version 2, point count, SH degree,
           fractional bits, flags, reserved
  positions  3 x int24 fixed point per splat
  alphas     1 byte per splat, sigmoid(opacity) * 255
  colors     3 bytes, SH DC coefficient * 0.15 * 255 + 127.5
  scales     3 bytes, (ln(scale) + 10) * 16
  rotations  3 bytes, quaternion xyz * 127.5 + 127.5 (w >= 0, derived on load)

Only SH degree 0 is written: the splats come from a texture, not from training.
"""

from __future__ import annotations

import gzip
import struct

import numpy as np

MAGIC = 0x5053474E
VERSION = 2
SH_C0 = 0.28209479177387814
COLOR_SCALE = 0.15


def _u8(x: np.ndarray) -> np.ndarray:
    return np.clip(np.round(x), 0, 255).astype(np.uint8)


def encode(
    positions: np.ndarray,
    colors: np.ndarray,
    alphas: np.ndarray,
    scales: np.ndarray,
    rotations: np.ndarray,
    fractional_bits: int = 12,
    antialiased: bool = False,
) -> bytes:
    """Pack splats into a gzipped SPZ v2 stream.

    positions (N,3) metres, colors (N,3) linear 0..1 display colour, alphas (N,)
    opacity 0..1, scales (N,3) standard deviations in metres, rotations (N,4)
    unit quaternions as (x, y, z, w).
    """
    n = len(positions)
    if not all(len(a) == n for a in (colors, alphas, scales, rotations)):
        raise ValueError("all splat arrays need the same length")
    limit = 2 ** (23 - fractional_bits)
    if n and np.abs(positions).max() >= limit:
        raise ValueError(
            f"positions must stay within +-{limit} m for {fractional_bits} fractional bits"
        )

    header = struct.pack(
        "<IIIBBBB", MAGIC, VERSION, n, 0, fractional_bits, 1 if antialiased else 0, 0
    )

    fixed = np.round(np.asarray(positions, dtype=np.float64) * (1 << fractional_bits)).astype(
        np.int32
    )
    pos = fixed.astype("<i4").view(np.uint8).reshape(n, 3, 4)[:, :, :3].reshape(-1)

    alpha = _u8(np.clip(alphas, 0.0, 1.0) * 255.0)
    dc = (np.asarray(colors, dtype=np.float64) - 0.5) / SH_C0
    col = _u8(dc * (COLOR_SCALE * 255.0) + 127.5).reshape(-1)
    scl = _u8((np.log(np.maximum(scales, 1e-6)) + 10.0) * 16.0).reshape(-1)

    q = np.asarray(rotations, dtype=np.float64)
    q = q / np.linalg.norm(q, axis=1, keepdims=True)
    q = np.where(q[:, 3:4] < 0, -q, q)
    rot = _u8(q[:, :3] * 127.5 + 127.5).reshape(-1)

    raw = b"".join(
        [header, pos.tobytes(), alpha.tobytes(), col.tobytes(), scl.tobytes(), rot.tobytes()]
    )
    return gzip.compress(raw, compresslevel=9, mtime=0)


def decode(data: bytes) -> dict[str, np.ndarray]:
    """Inverse of :func:`encode` for tests (SH degree 0, version 2 only)."""
    raw = gzip.decompress(data)
    magic, version, n, sh, frac, _flags, _ = struct.unpack_from("<IIIBBBB", raw, 0)
    if magic != MAGIC or version != VERSION or sh != 0:
        raise ValueError("not an SPZ v2 stream with SH degree 0")
    o = 16
    p = np.frombuffer(raw, np.uint8, n * 9, o).reshape(n, 3, 3).astype(np.int32)
    o += n * 9
    v = p[:, :, 0] | (p[:, :, 1] << 8) | (p[:, :, 2] << 16)
    v = np.where(v & 0x800000, v - (1 << 24), v)
    positions = v / float(1 << frac)
    alphas = np.frombuffer(raw, np.uint8, n, o) / 255.0
    o += n
    c = np.frombuffer(raw, np.uint8, n * 3, o).reshape(n, 3).astype(np.float64)
    o += n * 3
    colors = ((c - 127.5) / (COLOR_SCALE * 255.0)) * SH_C0 + 0.5
    s = np.frombuffer(raw, np.uint8, n * 3, o).reshape(n, 3).astype(np.float64)
    o += n * 3
    scales = np.exp(s / 16.0 - 10.0)
    r = np.frombuffer(raw, np.uint8, n * 3, o).reshape(n, 3).astype(np.float64)
    xyz = r / 127.5 - 1.0
    w = np.sqrt(np.maximum(0.0, 1.0 - (xyz**2).sum(axis=1)))
    return {
        "positions": positions,
        "alphas": alphas,
        "colors": colors,
        "scales": scales,
        "rotations": np.column_stack([xyz, w]),
    }
