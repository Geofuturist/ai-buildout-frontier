r"""Add abf-dcpower to the line "Datasets:" at the top of content\methodology.md (idempotent). Decision: ARCH8, 14 December 2026.

Run command (from the repository root, Windows):
    python scripts\publish\patch_methodology_header_dcpower.py             # shows what would change, writes nothing
    python scripts\publish\patch_methodology_header_dcpower.py --apply     # writes the file

One change: after the entry of abf-index, in the same form as the other entries,
    abf-dcpower, statements on data-center power, version {version:abf-dcpower} (DOI: {DOI:abf-dcpower})
The rest of the file is kept byte for byte, line endings too. The tokens are filled by scripts/web/fetch-data.mjs
from manifest/latest.json (final) or manifest/dev.json (preview), like the tokens of the other datasets.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "content" / "methodology.md"

ANCHOR = "abf-index, territory index of the world point layers, version {version:abf-index} (DOI: {DOI:abf-index})"
ENTRY = "abf-dcpower, statements on data-center power, version {version:abf-dcpower} (DOI: {DOI:abf-dcpower})"
TAIL = ". Each dataset has its own DOI and is cited on its own."


def patch(text: str) -> tuple[str, bool]:
    """Return (new text, changed). Stops with ValueError if the line is not as expected."""
    head = text.split("## What this site is", 1)[0]
    if "{DOI:abf-dcpower}" in head:
        return text, False
    if head.count(ANCHOR + TAIL) != 1:
        raise ValueError("STOP: the line 'Datasets:' is not as expected (abf-index entry and the closing sentence "
                         "not found exactly once); nothing is written")
    new_head = head.replace(ANCHOR + TAIL, ANCHOR + " · " + ENTRY + TAIL)
    return new_head + text[len(head):], True


def main(argv: list[str]) -> int:
    apply = "--apply" in argv
    raw = PATH.read_bytes()
    text = raw.decode("utf-8")
    try:
        new, changed = patch(text)
    except ValueError as exc:
        print(exc)
        return 2
    if not changed:
        print("already done: abf-dcpower is in the line 'Datasets:'; nothing to change")
        return 0
    if not apply:
        print("would add to the line 'Datasets:':\n  " + ENTRY + "\n(dry run, file not changed; add --apply to write)")
        return 0
    PATH.write_bytes(new.encode("utf-8"))
    print("written: " + str(PATH))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
