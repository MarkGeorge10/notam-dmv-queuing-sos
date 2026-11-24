"""Shared helpers: configuration, paths and time parsing."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_config(path: str | Path | None = None) -> dict:
    path = Path(path) if path else ROOT / "config.yaml"
    with open(path) as f:
        return yaml.safe_load(f)


def p(*parts) -> Path:
    """Path relative to the project root; parent folders are created."""
    out = ROOT.joinpath(*parts)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def hhmm_to_minutes(x) -> pd.Series:
    """Convert BTS HHMM clock values to minutes after local midnight.

    2400 is BTS's convention for midnight at the END of the day and maps to 1440.
    Values whose minute part is >= 60 or that fall outside 0..2400 become NaN.
    """
    v = pd.to_numeric(pd.Series(x), errors="coerce")
    hh, mm = v // 100, v % 100
    out = hh * 60 + mm
    bad = (v < 0) | (v > 2400) | (mm >= 60)
    return out.mask(bad)


def clock_to_minutes(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def circ_diff(a, b, period: int = 1440):
    """Signed circular difference a-b in minutes, folded into [-720, 720)."""
    d = (np.asarray(a, dtype=float) - np.asarray(b, dtype=float) + period / 2) % period - period / 2
    return d
