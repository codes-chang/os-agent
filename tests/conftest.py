import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent.parent
ROOT_STR = str(ROOT)
STUBS = Path(__file__).resolve().parent / "stubs"
STUBS_STR = str(STUBS)

if ROOT_STR not in sys.path:
    sys.path.insert(0, ROOT_STR)

if STUBS_STR not in sys.path:
    sys.path.insert(0, STUBS_STR)

# Keep repository tests isolated from the developer's local `.env` while still
# allowing explicit env-var overrides inside individual tests.
os.environ.setdefault("OS_AGENT_IGNORE_DOTENV", "1")
