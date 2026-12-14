"""Command-line interface.

Usage:
    python -m plagiarism_detector FILE_A FILE_B [--json] [--matches N]
    python -m plagiarism_detector --dir DIRECTORY [--threshold 0.35] [--json]
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .detector import DEFAULT_K, DEFAULT_WINDOW, ComparisonResult, compare_files


def format_report(result: ComparisonResult, max_matches: int = 10) -> str:
    lines = [
        f"A: {result.file_a}  ({result.fingerprints_a} fingerprints)",
        f"B: {result.file_b}  ({result.fingerprints_b} fingerprints)",
        f"Jaccard similarity:     {result.jaccard:.1%}",
        f"Containment similarity: {result.containment:.1%}",
        f"Verdict: {result.verdict}",
    ]
    if result.matched:
        lines.append(f"Matched fingerprints ({len(result.matched)}), showing up to {max_matches}:")
        for m in result.matched[:max_matches]:
            lines.append(
                f"  #{m['hash']}  A lines {m['lines_a']}  <->  B lines {m['lines_b']}"
                f"   tokens: {' '.join(m['kgram'])}"
            )
    else:
        lines.append("Matched fingerprints: none")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="plagiarism_detector",
        description="Detect copied Python code via normalized token fingerprinting (winnowing).",
    )
    parser.add_argument("files", nargs="*", help="Two Python files to compare")
    parser.add_argument("--dir", help="Compare every .py file pair in this directory")
    parser.add_argument("--threshold", type=float, default=0.35,
                        help="In --dir mode, only report pairs with containment >= this (default 0.35)")
    parser.add_argument("-k", type=int, default=DEFAULT_K, help="Tokens per k-gram (default 5)")
    parser.add_argument("-w", "--window", type=int, default=DEFAULT_WINDOW,
                        help="Winnowing window size (default 4)")
    parser.add_argument("--matches", type=int, default=10,
                        help="Max matched fingerprints to print per pair (default 10)")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of text")
    args = parser.parse_args(argv)

    kwargs = {"k": args.k, "window": args.window}
    results: list[ComparisonResult] = []

    if args.dir:
        directory = Path(args.dir)
        if not directory.is_dir():
            parser.error(f"Not a directory: {directory}")
        py_files = sorted(directory.rglob("*.py"))
        for a, b in itertools.combinations(py_files, 2):
            results.append(compare_files(a, b, **kwargs))
        results = [r for r in results if r.containment >= args.threshold]
        results.sort(key=lambda r: r.containment, reverse=True)
    elif len(args.files) == 2:
        for f in args.files:
            if not Path(f).is_file():
                parser.error(f"Not a file: {f}")
        results = [compare_files(args.files[0], args.files[1], **kwargs)]
    else:
        parser.error("Give exactly two files, or use --dir DIRECTORY")

    if args.json:
        payload = []
        for r in results:
            entry = asdict(r)
            entry["verdict"] = r.verdict
            payload.append(entry)
        print(json.dumps(payload, indent=2))
    elif not results:
        print(f"No pairs at or above containment threshold {args.threshold:.0%}.")
    else:
        for i, r in enumerate(results):
            if i:
                print("\n" + "-" * 60 + "\n")
            print(format_report(r, max_matches=args.matches))
    return 0


if __name__ == "__main__":
    sys.exit(main())
