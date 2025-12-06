"""Browser automation modules for Career Wingman."""

from .manager import BrowserManager
from .stealth import apply_stealth, get_stealth_args

__all__ = [
    "BrowserManager",
    "apply_stealth",
    "get_stealth_args",
]
