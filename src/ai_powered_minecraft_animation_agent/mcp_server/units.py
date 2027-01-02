"""Block-unit <-> Mine-imator-unit conversion. The LLM works in blocks; the engine stores units (16 = 1 block)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

UNITS_PER_BLOCK = 16.0
POS_KEYS = ("POS_X", "POS_Y", "POS_Z")
ROT_KEYS = ("ROT_X", "ROT_Y", "ROT_Z")
SCA_KEYS = ("SCA_X", "SCA_Y", "SCA_Z")


def vec3(value: Sequence[float] | None, default: tuple[float, float, float], label: str) -> tuple[float, float, float]:
    """Validate an [x, y, z] list and return a float tuple."""
    if value is None:
        return default
    if len(value) != 3:
        raise ValueError(f"{label} must be [x, y, z], got {list(value)}")
    return (float(value[0]), float(value[1]), float(value[2]))


def blocks_to_units(v: tuple[float, float, float]) -> tuple[float, float, float]:
    return (v[0] * UNITS_PER_BLOCK, v[1] * UNITS_PER_BLOCK, v[2] * UNITS_PER_BLOCK)


def units_to_blocks(v: float) -> float:
    return round(float(v) / UNITS_PER_BLOCK, 4)


def build_values(
    pos: Sequence[float] | None = None,
    rot: Sequence[float] | None = None,
    scale: Sequence[float] | None = None,
    values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Merge friendly pos/rot/scale with raw Mine-imator values into engine values.

    pos (and any raw POS_X/Y/Z) is in blocks and converted to units; rot is degrees; scale is a multiplier.
    """
    out: dict[str, Any] = dict(values or {})
    for key in POS_KEYS:
        if key in out:
            out[key] = float(out[key]) * UNITS_PER_BLOCK
    if pos is not None:
        out.update(zip(POS_KEYS, blocks_to_units(vec3(pos, (0, 0, 0), "pos"))))
    if rot is not None:
        out.update(zip(ROT_KEYS, vec3(rot, (0, 0, 0), "rot")))
    if scale is not None:
        out.update(zip(SCA_KEYS, vec3(scale, (1, 1, 1), "scale")))
    return out
