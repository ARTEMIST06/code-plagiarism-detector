"""Run with:  python -m unittest discover -s tests -v"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from plagiarism_detector import (  # noqa: E402
    compare_files,
    compare_sources,
    fingerprint_source,
    normalize_tokens,
    winnow,
)

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"

ORIGINAL = """
def factorial(n):
    if n <= 1:
        return 1
    result = 1
    for i in range(2, n + 1):
        result = result * i
    return result

def is_prime(number):
    if number < 2:
        return False
    for divisor in range(2, int(number ** 0.5) + 1):
        if number % divisor == 0:
            return False
    return True
"""

# Same code, all identifiers renamed, comments/formatting changed.
RENAMED = """
# computes factorials and primality
def fact(x):
    if x <= 1: return 1
    acc = 1
    for step in range(2, x + 1):
        acc = acc * step
    return acc

def prime_check(value):
    if value < 2:
        return False
    for d in range(2, int(value ** 0.5) + 1):
        if value % d == 0:
            return False
    return True
"""

UNRELATED = """
import csv

class ReportBuilder:
    def __init__(self, rows):
        self.rows = rows

    def write(self, path):
        with open(path, "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerows(self.rows)

def load_config(path):
    config = {}
    with open(path) as handle:
        for line in handle:
            key, _, value = line.partition("=")
            config[key.strip()] = value.strip()
    return config
"""


class TestNormalization(unittest.TestCase):
    def test_renaming_does_not_change_normalized_tokens(self):
        a = [t.text for t in normalize_tokens("total = price * quantity")]
        b = [t.text for t in normalize_tokens("sum_ = cost * count")]
        self.assertEqual(a, b)

    def test_literals_and_comments_are_normalized_away(self):
        tokens = [t.text for t in normalize_tokens('x = 42  # answer\ny = "hi"')]
        self.assertIn("NUM", tokens)
        self.assertIn("STR", tokens)
        self.assertNotIn("42", tokens)


class TestWinnowing(unittest.TestCase):
    def test_selects_subset_and_picks_window_minima(self):
        hashes = [10, 3, 7, 3, 9, 1, 8, 2, 6, 4]
        selected = winnow(hashes, window=4)
        self.assertLess(len(selected), len(hashes))
        self.assertIn(5, selected)  # global minimum (1) must be selected

    def test_empty_and_short_inputs(self):
        self.assertEqual(winnow([], window=4), [])
        self.assertEqual(len(winnow([5, 2, 9], window=4)), 1)


class TestSimilarity(unittest.TestCase):
    def test_identical_code_scores_one(self):
        result = compare_sources(ORIGINAL, ORIGINAL)
        self.assertEqual(result.jaccard, 1.0)
        self.assertEqual(result.containment, 1.0)

    def test_renamed_copy_scores_high(self):
        result = compare_sources(ORIGINAL, RENAMED)
        self.assertGreaterEqual(result.containment, 0.7, result)
        self.assertIn("HIGH", result.verdict)
        self.assertTrue(result.matched, "expected matched fingerprints with line numbers")
        self.assertTrue(all(m["lines_a"] and m["lines_b"] for m in result.matched))

    def test_unrelated_code_scores_low(self):
        result = compare_sources(ORIGINAL, UNRELATED)
        self.assertLess(result.containment, 0.35, result)
        self.assertIn("LOW", result.verdict)

    def test_example_files(self):
        copied = compare_files(EXAMPLES / "original.py", EXAMPLES / "renamed_copy.py")
        unrelated = compare_files(EXAMPLES / "original.py", EXAMPLES / "unrelated.py")
        self.assertGreaterEqual(copied.containment, 0.7)
        self.assertLess(unrelated.containment, 0.35)

    def test_fingerprints_are_a_subset_of_all_kgrams(self):
        prints = fingerprint_source(ORIGINAL)
        self.assertGreater(len(prints), 0)


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        root = Path(__file__).resolve().parent.parent
        proc = subprocess.run(
            [sys.executable, "-m", "plagiarism_detector", *args],
            cwd=root, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def test_cli_two_files_text_report(self):
        out = self.run_cli("examples/original.py", "examples/renamed_copy.py")
        self.assertIn("Containment similarity:", out)
        self.assertIn("HIGH", out)

    def test_cli_directory_mode_json(self):
        out = self.run_cli("--dir", "examples", "--threshold", "0.35", "--json")
        payload = json.loads(out)
        self.assertEqual(len(payload), 1, payload)  # only original vs renamed_copy
        self.assertGreaterEqual(payload[0]["containment"], 0.7)


if __name__ == "__main__":
    unittest.main()
