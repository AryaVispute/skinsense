"""SkinSense API: serves the prebuilt ML artifacts (no training at runtime)."""
import sys
from pathlib import Path

# The app reuses the `ml` package (ingredient parser, similarity engine). Locally it
# lives in the repo root (backend/..); in the Docker image it sits next to app/.
for _candidate in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parents[2]):
    if (_candidate / "ml" / "__init__.py").exists():
        if str(_candidate) not in sys.path:
            sys.path.insert(0, str(_candidate))
        break
