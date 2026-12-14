"""Plagiarism detection for Python source via winnowing fingerprints.

Pipeline (the classic Schleimer/Wilkerson/Aiken winnowing approach,
implemented from scratch here):

1. Tokenize with Python's own ``tokenize`` module.
2. Normalize tokens so cosmetic changes do not hide copying:
   identifiers -> ``ID``, string literals -> ``STR``, numbers -> ``NUM``;
   keywords, operators and punctuation keep their literal text.
   Comments, whitespace, indentation and blank lines are dropped.
   (Renaming every variable therefore leaves the token stream unchanged.)
3. Slide a window of ``k`` consecutive normalized tokens (a k-gram) over
   the stream and hash each k-gram (SHA-1, truncated to an int).
4. Winnowing: in every window of ``w`` consecutive hashes, select the
   minimum hash (rightmost on ties). The selected hashes are the
   document's fingerprints. This keeps only a small subset while
   guaranteeing that any shared run of at least ``k + w - 1`` tokens
   produces at least one shared fingerprint.
5. Similarity between two fingerprint sets:
   - Jaccard     = |A n B| / |A u B|          (overall overlap)
   - Containment = |A n B| / min(|A|, |B|)    (is the smaller file
     largely contained in the bigger one? better for copied snippets)

This detects token-level copying with renaming/reformatting. It does not
understand semantics: reordering statements, rewriting loops as
comprehensions, or translating to another language will lower the score.
"""

from __future__ import annotations

import ast
import hashlib
import io
import keyword
import token
import tokenize
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_K = 5  # tokens per k-gram
DEFAULT_WINDOW = 4  # hashes per winnowing window

_DROPPED = {
    token.COMMENT,
    token.NL,
    token.NEWLINE,
    token.INDENT,
    token.DEDENT,
    token.ENCODING,
    token.ENDMARKER,
}


@dataclass
class NormalizedToken:
    text: str
    line: int


@dataclass
class Fingerprint:
    hash_value: int
    line: int  # line where the selected k-gram starts
    kgram: tuple[str, ...]


@dataclass
class ComparisonResult:
    file_a: str
    file_b: str
    jaccard: float
    containment: float
    fingerprints_a: int
    fingerprints_b: int
    matched: list[dict] = field(default_factory=list)  # {hash, lines_a, lines_b, kgram}

    @property
    def verdict(self) -> str:
        if self.containment >= 0.7:
            return "HIGH similarity - likely copied"
        if self.containment >= 0.35:
            return "MODERATE similarity - review manually"
        return "LOW similarity"


def normalize_tokens(source: str) -> list[NormalizedToken]:
    """Tokenize Python source and normalize away names/literals/layout."""
    tokens: list[NormalizedToken] = []
    readline = io.BytesIO(source.encode("utf-8")).readline
    try:
        stream = list(tokenize.tokenize(readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        # Fall back to a whitespace split so a syntactically broken file
        # still gets a (rougher) fingerprint instead of crashing.
        return [
            NormalizedToken(word, source[: source.find(word)].count("\n") + 1)
            for word in source.split()
        ]
    for tok in stream:
        if tok.type in _DROPPED:
            continue
        if tok.type == token.NAME:
            text = tok.string if keyword.iskeyword(tok.string) else "ID"
        elif tok.type == token.STRING:
            text = "STR"
        elif tok.type == token.NUMBER:
            text = "NUM"
        else:  # operators / punctuation keep their literal text
            text = tok.string
        tokens.append(NormalizedToken(text, tok.start[0]))
    return tokens


def ast_node_sequence(source: str) -> list[str]:
    """Pre-order AST node type names — a structure-only view of the code.

    Exposed for inspection/teaching: two files with renamed variables
    have identical AST node sequences. The similarity score itself uses
    the token fingerprints, which also capture operator/keyword order.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    return [type(node).__name__ for node in ast.walk(tree)]


def _hash_kgram(kgram: tuple[str, ...]) -> int:
    digest = hashlib.sha1("\x1f".join(kgram).encode("utf-8")).hexdigest()
    return int(digest[:12], 16)  # 48-bit fingerprint hash


def winnow(hashes: list[int], window: int = DEFAULT_WINDOW) -> list[int]:
    """Return indices of hashes selected by winnowing.

    In each window of ``window`` consecutive hashes pick the minimum;
    on ties pick the rightmost occurrence (the standard rule, which
    makes selection stable as the window slides).
    """
    if not hashes:
        return []
    if len(hashes) <= window:
        # Too short for a full window: the single global minimum.
        return [min(range(len(hashes)), key=lambda i: (hashes[i], -i))]
    selected: list[int] = []
    last_selected = -1
    for start in range(len(hashes) - window + 1):
        window_hashes = hashes[start : start + window]
        min_value = min(window_hashes)
        # Rightmost index of the minimum inside this window.
        idx = start + (window - 1 - window_hashes[::-1].index(min_value))
        if idx != last_selected:
            selected.append(idx)
            last_selected = idx
    return selected


def fingerprint_source(
    source: str, k: int = DEFAULT_K, window: int = DEFAULT_WINDOW
) -> list[Fingerprint]:
    """Compute the winnowing fingerprints of one source string."""
    tokens = normalize_tokens(source)
    if len(tokens) < k:
        # Very short file: one fingerprint over whatever tokens exist,
        # so identical tiny files still match instead of scoring 0/0.
        if not tokens:
            return []
        kgram = tuple(t.text for t in tokens)
        return [Fingerprint(_hash_kgram(kgram), tokens[0].line, kgram)]
    kgrams = [tuple(t.text for t in tokens[i : i + k]) for i in range(len(tokens) - k + 1)]
    hashes = [_hash_kgram(kg) for kg in kgrams]
    return [
        Fingerprint(hashes[i], tokens[i].line, kgrams[i]) for i in winnow(hashes, window)
    ]


def compare_sources(
    source_a: str,
    source_b: str,
    name_a: str = "<a>",
    name_b: str = "<b>",
    k: int = DEFAULT_K,
    window: int = DEFAULT_WINDOW,
) -> ComparisonResult:
    """Compare two source strings and return scores + matched fingerprints."""
    prints_a = fingerprint_source(source_a, k, window)
    prints_b = fingerprint_source(source_b, k, window)
    set_a = {p.hash_value for p in prints_a}
    set_b = {p.hash_value for p in prints_b}
    shared = set_a & set_b

    if not set_a and not set_b:
        jaccard = containment = 1.0  # two empty files are trivially identical
    elif not set_a or not set_b:
        jaccard = containment = 0.0
    else:
        jaccard = len(shared) / len(set_a | set_b)
        containment = len(shared) / min(len(set_a), len(set_b))

    def lines_by_hash(prints: list[Fingerprint]) -> dict[int, list[int]]:
        out: dict[int, list[int]] = {}
        for p in prints:
            out.setdefault(p.hash_value, []).append(p.line)
        return out

    lines_a, lines_b = lines_by_hash(prints_a), lines_by_hash(prints_b)
    kgram_by_hash = {p.hash_value: p.kgram for p in prints_a}
    matched = [
        {
            "hash": format(h, "012x"),
            "lines_a": sorted(set(lines_a[h])),
            "lines_b": sorted(set(lines_b[h])),
            "kgram": list(kgram_by_hash[h]),
        }
        for h in sorted(shared)
    ]
    return ComparisonResult(
        file_a=name_a,
        file_b=name_b,
        jaccard=jaccard,
        containment=containment,
        fingerprints_a=len(set_a),
        fingerprints_b=len(set_b),
        matched=matched,
    )


def compare_files(path_a: str | Path, path_b: str | Path, **kwargs) -> ComparisonResult:
    a, b = Path(path_a), Path(path_b)
    return compare_sources(
        a.read_text(encoding="utf-8", errors="replace"),
        b.read_text(encoding="utf-8", errors="replace"),
        name_a=str(a),
        name_b=str(b),
        **kwargs,
    )
