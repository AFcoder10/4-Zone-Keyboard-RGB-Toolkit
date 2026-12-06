"""Utilities package for 4-Zone Keyboard RGB Toolkit."""

from .system_info import get_laptop_model

__all__ = [
    "get_chroma_weighted_zone_colors",
    "HAS_NUMPY",
    "get_laptop_model",
]


def __getattr__(name: str):
    """Lazy-load chroma_utils (and numpy) only when explicitly accessed."""
    if name in ("get_chroma_weighted_zone_colors", "HAS_NUMPY"):
        from . import chroma_utils

        return getattr(chroma_utils, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
