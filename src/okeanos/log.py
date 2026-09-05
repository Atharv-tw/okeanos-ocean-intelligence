"""Logging setup.

A multi-day ingest is unattended, so the log is the only record of what
happened. Everything goes to both the console and a rotating file, timestamped
in UTC so entries line up with the timestamps the Copernicus toolbox emits.
"""

from __future__ import annotations

import logging
import logging.handlers
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LOG_DIR = REPO_ROOT / "logs"

_FMT = "%(asctime)s %(levelname)-7s %(name)-22s %(message)s"
_configured: set[str] = set()


class _UTCFormatter(logging.Formatter):
    converter = time.gmtime


def setup(name: str = "okeanos", level: int = logging.INFO,
          to_file: bool = True) -> logging.Logger:
    """Configure and return a logger. Safe to call repeatedly."""
    logger = logging.getLogger(name)
    if name in _configured:
        return logger

    logger.setLevel(level)
    logger.propagate = False
    fmt = _UTCFormatter(_FMT, datefmt="%Y-%m-%dT%H:%M:%SZ")

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    logger.addHandler(console)

    if to_file:
        LOG_DIR.mkdir(exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(
            LOG_DIR / f"{name}.log", maxBytes=10_000_000, backupCount=5,
            encoding="utf-8",
        )
        fh.setFormatter(fmt)
        logger.addHandler(fh)

    _configured.add(name)
    return logger


def get(name: str) -> logging.Logger:
    """Child logger under the configured root."""
    setup()
    return logging.getLogger(f"okeanos.{name}")


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024.0:
            return f"{n:,.1f} {unit}"
        n /= 1024.0
    return f"{n:,.1f} PB"


def human_time(seconds: float) -> str:
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"
