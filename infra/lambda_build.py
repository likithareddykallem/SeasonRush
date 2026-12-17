"""Builds the Lambda dependency layer with pip, no Docker needed (works on Windows too).

pip downloads Linux x86_64 wheels for Python 3.12 into infra/.build/layer/python. The build is
cached: it only re-runs when lambda_requirements.txt changes.
"""

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REQS = HERE / "lambda_requirements.txt"
OUT = HERE / ".build" / "layer"


def build_layer() -> str:
    digest = hashlib.sha256(REQS.read_bytes()).hexdigest()[:16]
    stamp = OUT / ".stamp"
    if stamp.exists() and stamp.read_text() == digest:
        return str(OUT)
    shutil.rmtree(OUT, ignore_errors=True)
    target = OUT / "python"
    target.mkdir(parents=True)
    print("Building Lambda layer (pip, manylinux x86_64, py3.12)…", file=sys.stderr)
    subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "--quiet",
            "-r", str(REQS),
            "--target", str(target),
            "--platform", "manylinux2014_x86_64",
            "--implementation", "cp",
            "--python-version", "3.12",
            "--only-binary=:all:",
            "--upgrade",
        ],
        check=True,
    )  # fmt: skip
    for junk in target.rglob("__pycache__"):
        shutil.rmtree(junk, ignore_errors=True)
    stamp.write_text(digest)
    return str(OUT)


if __name__ == "__main__":
    print(build_layer())
