#!/usr/bin/env python3
from pathlib import Path
import sys

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from app.server import main


if __name__ == "__main__":
    raise SystemExit(main())
