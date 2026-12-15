"""Loads config/rewear.toml (solver weights, time limits, seeds, model list).

Values are read once and cached. Set REWEAR_CONFIG to use another file (e.g. for an experiment variant).
"""
from __future__ import annotations

import os
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path(__file__).parent / 'config' / 'rewear.toml'


@lru_cache(maxsize=None)
def load(path: str | None = None) -> dict[str, Any]:
    p = Path(path or os.getenv('REWEAR_CONFIG') or DEFAULT_PATH)
    with p.open('rb') as f:
        return tomllib.load(f)


def solver() -> dict[str, Any]:
    return dict(load().get('solver', {}))


def weights() -> dict[str, float]:
    return {k: float(v) for k, v in load().get('solver', {}).get('weights', {}).items()}


def benchmark() -> dict[str, Any]:
    return dict(load().get('benchmark', {}))


def models() -> list[dict[str, Any]]:
    return [dict(m) for m in load().get('models', [])]


def model(label: str) -> dict[str, Any]:
    """Model entry by label or by server name."""
    for m in models():
        if label in (m['label'], m['name']):
            return m
    return dict(label=label.replace(':', '-'), name=label, family='unknown')
