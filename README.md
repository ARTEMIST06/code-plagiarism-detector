# Code Plagiarism Detector

Detects copied Python code — even when every variable has been renamed
and the formatting changed — using **normalized token fingerprinting
with winnowing**, the classic approach behind tools like MOSS.
Pure Python 3.10+ standard library, no dependencies.

## What it does

- Compares two Python files, or every pair of `.py` files in a
  directory (recursively), and reports similarity per pair.
- Prints a readable report: Jaccard + containment scores, a verdict,
  and the matched fingerprints with the **line numbers** they occur on
  in both files.
- Optional `--json` output for scripting.

Example (included in `examples/`): `renamed_copy.py` is
`original.py` with all names changed and comments added — it scores
**100% containment**. `unrelated.py` scores **9.5% containment**.

## Quick start

```bash
# Compare two files
python3 -m plagiarism_detector examples/original.py examples/renamed_copy.py

# Scan a directory, report pairs with containment >= 35% (default)
python3 -m plagiarism_detector --dir examples

# Tune sensitivity / machine-readable output
python3 -m plagiarism_detector --dir submissions/ --threshold 0.5 --json
python3 -m plagiarism_detector a.py b.py -k 5 -w 4 --matches 20
```

No installation step: run it from the repository root. (Python 3.10+
for the `X | Y` type syntax.)

## Run the tests

```bash
python3 -m unittest discover -s tests -v
```

11 tests covering: normalization erasing renames/literals/comments,
winnowing selection, identical code scoring 1.0, renamed copy scoring
high (≥ 0.7 containment), unrelated code scoring low (< 0.35), the
bundled example files, and the CLI in both two-file and `--dir --json`
modes.

## How it works (explain-it-in-viva version)

The pipeline is the winnowing algorithm of Schleimer, Wilkerson &
Aiken (2003), implemented from scratch:

1. **Tokenize** with Python's own `tokenize` module, so the analysis
   sees the same tokens the interpreter does.
2. **Normalize** the token stream so cosmetic changes don't hide
   copying: identifiers → `ID`, strings → `STR`, numbers → `NUM`;
   keywords, operators and punctuation keep their literal text;
   comments, indentation and blank lines are dropped. Renaming every
   variable therefore produces the *identical* normalized stream.
   (`detector.ast_node_sequence()` also exposes the AST node-type
   sequence as a structure-only view; the score itself uses tokens,
   which additionally capture keyword/operator order.)
3. **k-grams + hashing:** slide a window of `k = 5` consecutive
   normalized tokens over the stream; hash each k-gram with SHA-1
   (truncated to 48 bits).
4. **Winnowing:** in every window of `w = 4` consecutive hashes, select
   the minimum hash (rightmost on ties). Only selected hashes become
   the file's **fingerprints**. This keeps a small subset (roughly
   `2/(w+1)` of all hashes) while guaranteeing that any shared run of
   at least `k + w - 1 = 8` normalized tokens yields at least one
   shared fingerprint — so a copied block cannot slip between samples.
5. **Similarity** between fingerprint sets `A` and `B`:
   - **Jaccard** `|A ∩ B| / |A ∪ B|` — overall overlap of the two files.
   - **Containment** `|A ∩ B| / min(|A|, |B|)` — is the smaller file
     largely inside the bigger one? This is the headline score,
     because copying one function into a larger file should still flag.
   - Verdict: containment ≥ 70% → HIGH, ≥ 35% → MODERATE (review
     manually), otherwise LOW. These thresholds are heuristics, not
     proof — see Limitations.
6. **Report:** matched fingerprints are mapped back to the source
   lines where their k-grams start in each file, so a human can open
   both files at those lines and judge.

### Why these parameters?

- `k = 5`: smaller k matches tiny idioms (`for ID in range (`) that
  every program shares, inflating false positives; larger k misses
  short copied blocks. 5 tokens is a reasonable middle.
- `w = 4`: trades fingerprint count against the guaranteed detection
  length `k + w - 1`. Both are CLI-tunable (`-k`, `-w`).

## Project structure

```
plagiarism_detector/
  detector.py   # normalization, k-grams, winnowing, similarity, AST view
  cli.py        # argparse CLI: two-file mode, --dir mode, text/JSON reports
  __main__.py   # enables `python -m plagiarism_detector`
examples/
  original.py       # bubble sort + average
  renamed_copy.py   # same code, all names changed  -> 100% containment
  unrelated.py      # word counter / file reading   -> 9.5% containment
tests/
  test_detector.py  # unittest suite (11 tests)
```

## Limitations (honest)

- **Token-level, not semantic.** Reordering independent statements,
  rewriting a loop as a comprehension, extracting helper functions, or
  translating to another language all lower the score. It catches
  copy-and-rename, not rewrite-from-understanding.
- **Python only.** Normalization relies on Python's tokenizer/keywords.
  The winnowing core is language-agnostic, but a new tokenizer +
  keyword set would be needed per language.
- **Scores are evidence, not proof.** Common boilerplate (imports,
  `if __name__ == "__main__":`, textbook idioms) creates some shared
  fingerprints between honest programs — hence the MODERATE band and
  the line-level report for manual review. Never accuse on a number
  alone.
- **Very small files** have few fingerprints, so scores are coarse;
  files shorter than `k` tokens fall back to a single whole-file
  fingerprint.
- **Directory mode is O(n²) pairs** — fine for a class set of
  submissions, not for scanning a monorepo. A production version would
  index fingerprints in an inverted index and only compare files that
  share at least one fingerprint.
- No handling of copied *logic* with changed constants/operators
  beyond what normalization already erases (numbers/strings yes,
  operators no — changing `>` to `>=` changes those k-grams).

## Possible extensions

- Inverted-index candidate generation for large corpora.
- AST-subtree hashing as a second, structure-based score.
- Ignore-list for instructor-provided starter code (subtract its
  fingerprints before comparing students).
- HTML report with side-by-side highlighted matches.
