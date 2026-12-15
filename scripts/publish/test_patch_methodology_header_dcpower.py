"""Tests of patch_methodology_header_dcpower.py. Run from the repository root:
    python scripts\\publish\\test_patch_methodology_header_dcpower.py
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_methodology_header_dcpower as P  # noqa: E402

MINI = (
    "# Methodology\n\n**Datasets:** abf-layers, United States, version {version_layers} (DOI: {DOI_layers}) ·\n"
    "abf-index, territory index of the world point layers, version {version:abf-index} (DOI: {DOI:abf-index}). "
    "Each dataset has its own DOI and is cited on its own.\n\n## What this site is\n\nText with abf-index, "
    "territory index of the world point layers, version {version:abf-index} (DOI: {DOI:abf-index}). "
    "Each dataset has its own DOI and is cited on its own.\n"
)


class HeaderPatch(unittest.TestCase):
    def test_mini_text(self):
        new, changed = P.patch(MINI)
        self.assertTrue(changed)
        self.assertEqual(new.count(P.ENTRY), 1)
        self.assertEqual(new.split("## What this site is")[1], MINI.split("## What this site is")[1])

    def test_idempotent(self):
        once, _ = P.patch(MINI)
        twice, changed = P.patch(once)
        self.assertFalse(changed)
        self.assertEqual(once, twice)

    def test_broken_anchor_stops(self):
        with self.assertRaises(ValueError):
            P.patch(MINI.replace("abf-index, territory index", "abf-index, other words"))

    def test_real_file(self):
        text = P.PATH.read_bytes().decode("utf-8")
        new, _ = P.patch(text)
        again, changed = P.patch(new)
        self.assertFalse(changed)
        head = new.split("## What this site is")[0]
        self.assertEqual(head.count("{DOI:abf-dcpower}"), 1)
        self.assertEqual(head.count("{version:abf-dcpower}"), 1)
        self.assertEqual(text.split("## What this site is", 1)[1], new.split("## What this site is", 1)[1])
        self.assertNotIn("\r", new.replace("\r\n", "")) if "\r\n" in text else None

    def test_entry_like_others(self):
        shape = re.compile(r"^abf-[a-z0-9]+, [^()]+, version \{version:abf-[a-z0-9]+\} \(DOI: \{DOI:abf-[a-z0-9]+\}\)$")
        self.assertRegex(P.ENTRY, shape)
        self.assertRegex(P.ANCHOR, shape)

    def test_english_only(self):
        self.assertIsNone(re.search(r"[Ѐ-ӿ]", P.ENTRY))
        for word in ("colour", "analyse", "centre"):
            self.assertNotIn(word, P.ENTRY)


if __name__ == "__main__":
    unittest.main(verbosity=2)
