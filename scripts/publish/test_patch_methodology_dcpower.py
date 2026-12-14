"""Tests of patch_methodology_dcpower.py (RES_texts_DCPOWER r8 section 13). Run from the repository root:
    python scripts\\publish\\test_patch_methodology_dcpower.py
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_methodology_dcpower as P  # noqa: E402

ROOT = P.ROOT
META = ROOT / "data" / "abf-dcpower" / "v0.1.0" / "meta.json"

MINI = """# Methodology

## World · Power plants

Text.

## Territory index

Text.

## Downloading and citing

- **Formats.** Every layer comes as GeoParquet and CSV. Map tiles are for display only.
- **Joining.** Join on `unit_id`.
- **Citing.** Cite the layer: {DOI:abf-fra} for France, {DOI:abf-dc} for the data centers of the world,
  {DOI_boundaries} for the boundaries.

## What we checked

Text.

## Known limitations

- **World power plants:** GEM's thresholds leave out small plants.
- **Boundaries** are generalized.

## What we do not publish
"""


class PatchTest(unittest.TestCase):
    def test_mini_text_gets_three_changes_then_none(self) -> None:
        text, changed = P.patch(MINI)
        self.assertEqual(len(changed), 4)
        again, changed2 = P.patch(text)
        self.assertEqual(changed2, [])
        self.assertEqual(again, text)
        self.assertLess(text.index(P.SECTION_HEADING), text.index("## Territory index"))
        self.assertGreater(text.index(P.SECTION_HEADING), text.index("## World · Power plants"))
        self.assertIn("{DOI:abf-dcpower} for the data-center power statements, {DOI_boundaries}", re.sub(r"\n  ", " ", text))
        self.assertIn("The data-center power statements come as tables in CSV and Parquet.", re.sub(r"\n  ", " ", text))
        lim = text.index("- **Data-center power statements**")
        self.assertGreater(lim, text.index("- **World power plants:**"))
        self.assertLess(lim, text.index("- **Boundaries**"))

    def test_a_broken_anchor_stops(self) -> None:
        with self.assertRaises(SystemExit):
            P.patch(MINI.replace("## Territory index", "## Something else"))

    def test_real_methodology_is_patched_or_would_get_exactly_these_changes(self) -> None:
        raw = P.PATH.read_text(encoding="utf-8").replace("\r\n", "\n")
        text, changed = P.patch(raw)
        self.assertEqual(P.patch(text)[1], [])
        self.assertEqual(text.count(P.SECTION_HEADING), 1)

    def test_numbers_of_the_section_equal_meta_json(self) -> None:
        meta = json.loads(META.read_text(encoding="utf-8"))
        rows = {t["table_id"]: t["rows"] for t in meta["tables"]}
        sec = re.sub(r"\s+", " ", P.make_section() + P.LIMITATION)
        self.assertEqual(rows, {"mentions": 322, "country_summary": 254, "country_layer": 242})
        for needle in ("322 statements in 23 countries", "254 groups", "the 242 countries"):
            self.assertIn(needle, sec)
        self.assertEqual(meta["coverage"]["n_records"], 322)
        self.assertEqual(meta["coverage"]["n_units_covered"], 23)
        gaps = " ".join(meta["coverage"]["known_gaps"])
        for needle in ("It confirmed 78, corrected 9 and left 3 unclear", "covered 90 of the collected statements",
                       "In 8 countries"):
            self.assertIn(needle, gaps)
        for needle in ("90 statements", "78 confirmed, 9 corrected, 3 left unclear", "In 8 of the 23 countries"):
            self.assertIn(needle, sec)

    def test_tokens_match_the_site_pattern(self) -> None:
        pattern = re.compile(r"\{(?:DOI|version):abf-[a-z0-9]+\}")
        sec = P.make_section() + P.CITING_NEW
        found = re.findall(r"\{[^}]*\}", sec)
        self.assertTrue(found)
        for tok in found:
            self.assertRegex(tok, pattern)

    def test_no_cyrillic_and_us_spelling(self) -> None:
        sec = P.make_section() + P.LIMITATION
        self.assertIsNone(re.search(r"[Ѐ-ӿ]", sec))
        self.assertNotIn("licence", sec)


if __name__ == "__main__":
    unittest.main()
