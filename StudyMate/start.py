"""Install into a project-local virtual environment once, then open StudyMate."""

import hashlib
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
REQUIREMENTS = ROOT / "requirements.txt"
READY = ENV / ".studymate-ready"


def main():
    if sys.version_info < (3, 10):
        raise SystemExit("StudyMate needs Python 3.10 or newer. Python 3.12 is recommended.")
    if not PYTHON.exists():
        print("Preparing the StudyMate environment...", flush=True)
        venv.EnvBuilder(with_pip=True).create(ENV)
    fingerprint = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    if not READY.exists() or READY.read_text().strip() != fingerprint:
        print("Installing Python packages. This step needs internet access.", flush=True)
        subprocess.run(
            [str(PYTHON), "-m", "pip", "install", "-r", str(REQUIREMENTS)], check=True, cwd=ROOT
        )
        READY.write_text(fingerprint)
    print(
        "Starting StudyMate. Keep this window open while studying. Press Ctrl+C to quit.",
        flush=True,
    )
    try:
        return subprocess.call([str(PYTHON), "app.py"], cwd=ROOT)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
