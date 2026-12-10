"""All parameters live in config_v4.json; results go to results/<date>_<config hash>/."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config_v4.json"


def load_config(path: Path = CONFIG_FILE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def config_hash(cfg: dict) -> str:
    """Short hash of the canonical JSON of the configuration (same parameters = same hash)."""
    text = json.dumps(cfg, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def results_dir(cfg: dict, day: date | None = None) -> Path:
    day = day or date.today()
    return ROOT / "results" / f"{day:%Y-%m-%d}_{config_hash(cfg)}"
