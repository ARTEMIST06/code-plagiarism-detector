"""Code plagiarism detector: normalized token fingerprinting with winnowing."""

from .detector import (
    ComparisonResult,
    Fingerprint,
    compare_files,
    compare_sources,
    fingerprint_source,
    normalize_tokens,
    winnow,
)

__all__ = [
    "ComparisonResult",
    "Fingerprint",
    "compare_files",
    "compare_sources",
    "fingerprint_source",
    "normalize_tokens",
    "winnow",
]
__version__ = "1.0.0"
