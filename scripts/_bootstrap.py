"""Make `backend/` importable when running scripts from anywhere."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "backend", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

# Plan B settings and keys (see .env.example). Real environment variables win.
if (ROOT / ".env").exists():
    for _line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        _k, _eq, _v = _line.partition("=")
        if _eq and _v.strip() and not _k.lstrip().startswith("#"):
            os.environ.setdefault(_k.strip(), _v.strip().strip("\"'"))

# Windows consoles default to a legacy code page; Telugu/Hindi text and emoji need UTF-8.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
