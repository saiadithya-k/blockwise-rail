"""Entry point of the backend on Vercel. It serves the same FastAPI app as `blockwise serve`."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blockwise.api import app  # noqa: E402,F401
