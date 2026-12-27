"""BlockConsole desktop server manager."""
import platform
import sys
from pathlib import Path

_vendor = Path(__file__).resolve().parent.parent / "vendor"
if sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64") and _vendor.is_dir():
    sys.path.insert(0, str(_vendor))
