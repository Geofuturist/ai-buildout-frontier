r"""Tests of the abf-boundaries 0.4.0 release code (no network, no real geometry, nothing written to the repository).

Run from the repository root (Windows):
    python scripts\publish\test_release_bnd_v040.py

What is real: the release yaml and the layer yaml of 0.4.0, boundaries\boundary_registry.csv, boundaries\national_sources_v040.csv,
the registry published with v0.3.0 and the units.csv of v0.3.0, schemas\meta.schema.json, content\methodology.md.
What is synthetic: the meta.json of CODE-BND (made from national_sources_v040.csv), the unit rows of the 47 new countries and the
saved pages of the phrase check.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))

import jsonschema  # noqa: E402
import pandas as pd  # noqa: E402

import boundaries_build as BB  # noqa: E402
import check_bnd_phrases_v040 as CP  # noqa: E402
import fill_sha_bnd_v040 as FS  # noqa: E402
import patch_bnd_v040 as PB  # noqa: E402
import patch_methodology_bnd_v040 as PM  # noqa: E402
import scan_meta_texts as SC  # noqa: E402
from common import GateError, load_yaml  # noqa: E402

REL = ROOT / "releases" / "abf-boundaries-v0.4.0.yaml"
# From version 0.5.0 the shared layer yaml and the registry have moved on: these tests read frozen copies of 0.4.0.
LAYER = ROOT / "releases" / "reference" / "abf_boundaries_layer_v0.4.0.yaml"
REGISTRY = ROOT / "releases" / "reference" / "boundary_registry_abf-boundaries-v0.4.0.csv"
SOURCES_CSV = ROOT / "boundaries" / "national_sources_v040.csv"
UNITS_030 = ROOT / "data" / "abf-boundaries" / "v0.3.0" / "units.csv"
SCHEMA = ROOT / "schemas" / "meta.schema.json"
CYR = re.compile("[Ѐ-ӿ]")
NEW15 = ["COL", "EST", "HKG", "IDN", "IRL", "LVA", "LUX", "MEX", "NZL", "PER", "PHL", "KOR", "TWN", "THA", "VNM"]
WB39 = ["AFG", "BGD", "BHS", "BIH", "CIV", "CUB", "CYP", "GHA", "GNQ", "HRV", "IRN", "IRQ", "ISL", "KAZ", "KEN", "KHM", "KIR", "KNA",
        "LAO", "LBN", "LBR", "LCA", "MAR", "MDA", "MMR", "MOZ", "NPL", "OMN", "PNG", "SDN", "SLB", "SLE", "SOM", "SRB", "SYR", "TJK",
        "TUN", "TUV", "YEM"]
HDX7 = ["NAM", "COD", "TZA", "TCD", "MRT", "MLI", "LBY"]
NEW47 = WB39 + ["PAK"] + HDX7
OLD_EXCLUDE = ["USA", "FRA", "GBR", "NOR"]
NEW_SOURCE_IDS = ["wb_official_boundaries", "nam_nsa_via_hdx", "cod_grid3_via_hdx", "tza_nbs_via_hdx", "tcd_inseed_via_hdx",
                  "mrt_ansade_via_hdx", "mli_igm_via_hdx", "lby_unosat_via_hdx"]


class Ctx:
    """The little that compute_verification and the unit-type check need from the build context."""
    def __init__(self, channel: str = "dev", root: Path | None = None) -> None:
        self.channel = channel
        self.warnings: list[str] = []
        self.report = SimpleNamespace(warn=self.warnings.append)
        self.boundaries = SimpleNamespace(root=root)


@contextlib.contextmanager
def in_root():
    old = Path.cwd()
    os.chdir(ROOT)
    try:
        yield
    finally:
        os.chdir(old)


class ReleaseFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rel = load_yaml(REL)
        cls.rel["boundaries"]["registry"] = str(REGISTRY)
        cls.cfg = load_yaml(LAYER)
        cls.registry = pd.read_csv(REGISTRY, dtype=str, keep_default_na=False)

    def test_release_yaml_basics(self) -> None:
        r = self.rel
        self.assertEqual((r["dataset"], r["version"], r["tag"]), ("abf-boundaries", "0.4.0", "abf-boundaries-v0.4.0"))
        self.assertTrue(r["doi"] is None or str(r["doi"]).startswith("10.5281/zenodo."))   # null until V reserves the DOI
        self.assertEqual(r["expected_counts"], {"adm0": 242, "adm1": 2861, "adm2": 3602})
        fm = r["file_map"]
        self.assertEqual(len(fm), 71)                                              # 5 display + 19 analysis of 0.3.0 + 47 new
        self.assertEqual(sum(1 for k in fm if k.startswith("analysis/")), 66)
        self.assertEqual(len(set(fm.values())), len(fm))
        for iso in NEW15 + NEW47:
            self.assertIn(f"analysis_{iso.lower()}_adm1", fm.values())
        self.assertEqual(len(NEW47), 47)
        for iso in NEW47:                                                          # the file names named by V's output folder
            key = [k for k, v in fm.items() if v == f"analysis_{iso.lower()}_adm1"][0]
            self.assertRegex(key, rf"^analysis/{iso}_adm1_(wb_20261021|hdx_\d{{8}})$")
        ver = r["verification_from_registry"]
        self.assertEqual(set(ver["exclude_iso3"]), set(OLD_EXCLUDE + NEW15 + NEW47))
        self.assertEqual((ver["expected_countries"], ver["expected_units"]), (104, 431))
        self.assertEqual(r["registry_unit_types"], {"exclude_iso3": OLD_EXCLUDE, "multi_type": 54, "empty": 21})
        self.assertEqual(r["registry_frozen_rows"]["changed_rows"], [])
        ref030 = ROOT / r["registry_frozen_rows"]["reference"].replace("\\", "/")
        self.assertTrue(ref030.exists(), ref030)
        published = (ROOT / "data/abf-boundaries/v0.3.0/boundary_registry.csv").read_bytes()
        self.assertEqual(ref030.read_bytes().replace(b"\r\n", b"\n"), published.replace(b"\r\n", b"\n"))

    def test_reference_files(self) -> None:
        ref = self.rel["reference_files"]
        for key in ref:
            self.assertIn(key, BB.REFERENCE_DESCRIPTIONS, key)
        for key in ("overlap_whitelist", "national_adm1_units", "national_adm1_report", "diag_outside_adm0", "coverage",
                    "neighbour_losses"):
            self.assertIn(key, ref)
        self.assertFalse([k for k in ref if "txt" in k or k.endswith("_md")])
        for key, value in ref.items():
            if isinstance(value, dict) and "sha256" in value:
                # FILL = taken from release_sha256.txt by fill_sha_bnd_v040.py before the build; a stop in the build otherwise
                self.assertRegex(value["sha256"], r"^([0-9a-f]{64}|FILL)$", key)
        self.assertEqual(ref["national_adm1_units"]["sha256"], "6c04f322ce11d53b0ce90a644c80f2d660a29ba56368f872a56e48a08fd333cc")
        self.assertEqual(ref["validation_report"]["sha256"], "c320a306ba707f4fd4d14aa49122a6c9808caffae9b8ebecd6dd02c8bca7f06e")
        self.assertEqual(ref["unit_hashes"]["sha256"], "97f38373b90ee79ec360f46dc8389bb9687126426918caac6c1f0c0cebc31e18")
        for name in ("national_adm1_units", "national_adm1_report"):
            self.assertTrue(ref[name]["path"].endswith("_v040.csv" if name.endswith("units") else "_v040.json"), name)
        for key, value in ref.items():                                 # files of the repository: they must exist and have no Cyrillic (G7)
            if isinstance(value, str) and value.startswith("boundaries"):
                p = ROOT / value.replace("\\", "/")
                self.assertTrue(p.exists(), p)
                BB.check_reference_text(p)

    def test_registry_numbers(self) -> None:
        reg = self.registry
        adm1 = reg[reg["level"].str.upper() == "ADM1"]
        self.assertEqual(adm1[adm1["verified"].str.lower() == "true"]["iso3"].nunique(), 170)
        self.assertEqual(len(reg), 173)
        ctx = Ctx("final")
        BB.check_registry_unit_types(self.rel, reg, ctx, [])        # raises in final when 54 / 21 are wrong
        self.assertEqual(ctx.warnings, [])
        bad = dict(self.rel, registry_unit_types={"exclude_iso3": OLD_EXCLUDE, "multi_type": 53, "empty": 21})
        with self.assertRaises(GateError):
            BB.check_registry_unit_types(bad, reg, Ctx("final"), [])
        sub = adm1[adm1["iso3"].isin(HDX7)]                          # the seven rows of OCHA: one license spelling
        self.assertEqual(set(sub["license"]), {"CC BY 3.0 IGO"})

    def test_verification_share(self) -> None:
        units = pd.read_csv(UNITS_030, dtype=str, keep_default_na=False)
        rows = {lvl: units[units["level"] == lvl][["unit_id", "iso3"]] for lvl in ("ADM0", "ADM1", "ADM2")}
        self.assertEqual({k: len(v) for k, v in rows.items()}, {"ADM0": 242, "ADM1": 2092, "ADM2": 3602})
        # 769 new first-level units in the 47 countries: the split is of no importance for the shares
        new = pd.DataFrame([{"unit_id": f"{NEW47[i % 47]}-1-{i}", "iso3": NEW47[i % 47]} for i in range(769)])
        levels = {"adm0": rows["ADM0"], "adm1": pd.concat([rows["ADM1"], new]), "adm2": rows["ADM2"]}
        ctx = Ctx("final")
        out = BB.compute_verification(self.cfg, self.rel, self.registry, levels, ctx, [])
        self.assertEqual(ctx.warnings, [])                               # 27 countries, 431 units, verdicts 22 / 3 / 2
        self.assertAlmostEqual(out["verification"]["sample_share"]["adm1_countries_official_list"], 0.260, places=3)
        self.assertAlmostEqual(out["verification"]["levels"]["agent_sample"], 431 / 6705, places=3)

    def test_frozen_rows_against_v030(self) -> None:
        with in_root():
            BB.check_registry_frozen_rows(self.rel, [])

    def test_frozen_rows_catch_a_change(self) -> None:
        with tempfile.TemporaryDirectory() as td, in_root():
            changed = self.registry.copy()
            i = changed.index[(changed["iso3"] == "POL") & (changed["level"].str.upper() == "ADM1")][0]
            changed.loc[i, "notes"] = changed.loc[i, "notes"] + " x"
            p = Path(td) / "reg.csv"
            changed.to_csv(p, index=False, encoding="utf-8")
            rel = dict(self.rel, boundaries={**self.rel["boundaries"], "registry": str(p)})
            with self.assertRaises(GateError):
                BB.check_registry_frozen_rows(rel, [])

    def test_no_cyrillic_and_no_placeholders_in_public_text(self) -> None:
        texts: list[tuple[str, str]] = []

        def walk(o, path=""):
            if isinstance(o, dict):
                for k, v in o.items():
                    walk(v, f"{path}.{k}")
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    walk(v, f"{path}[{i}]")
            elif isinstance(o, str):
                texts.append((path, o))
        walk({k: v for k, v in self.cfg.items() if k not in ("title_ru", "citation")})
        self.assertGreater(len(texts), 100)
        for path, t in texts:
            self.assertFalse(CYR.search(t), path)
            self.assertFalse(re.search(r"\{[^}]*\}", t), f"placeholder in {path}: {t[:80]}")
            self.assertNotIn("[RES]", t, path)

    def test_scan_meta_texts_patterns(self) -> None:
        """The words that scan_meta_texts.py looks for (British spelling, [RES], '0 more', wrong license names)."""
        cfg = {k: v for k, v in self.cfg.items() if k not in ("title_ru", "citation")}
        for path, text in SC.walk(cfg):
            clean = SC.ALLOWED.sub(" ", text)
            for name, rx, _ in SC.CHECKS:
                self.assertFalse(rx.search(clean), f"{name} in {path}")

    def test_sources_against_synthetic_meta(self) -> None:
        table = pd.read_csv(SOURCES_CSV, dtype=str, keep_default_na=False)
        recs = []
        for i, r in enumerate(table.itertuples()):
            # World Bank: one record per country, the same file, so the same hash (40 + 1 records, 2 files)
            sha = ("a" * 63 + ("1" if "NDLSA" in r.product else "0")) if r.publisher == "World Bank" else f"{i:064x}"
            recs.append({"publisher": r.publisher, "product": r.product, "sha256": sha, "retrieved_at": "2026-12-02T16:43:50Z"})
        for s in self.cfg["sources"]:                                    # the four sources of 0.2.0
            if s["source_id"] in ("natural_earth", "census_cb_2023", "kartverket_inndelingsbase", "unicode_cldr"):
                recs.append({"publisher": s["publisher"], "product": ("Unicode CLDR release-48-2: common/subdivisions/en.xml"
                                                                       if s["source_id"] == "unicode_cldr" else s["bnd_match"][0] + " file"),
                             "sha256": f"{len(recs) + 1000:064x}", "retrieved_at": "2026-10-14T10:00:00Z"})
                if s["source_id"] == "unicode_cldr":                     # the file fetched on a second day (6 December build)
                    recs.append({"publisher": s["publisher"], "product": "Unicode CLDR release-48-2: common/supplemental/supplementalData.xml",
                                 "sha256": f"{len(recs) + 1000:064x}", "retrieved_at": "2026-12-05T10:41:36Z"})
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "meta.json").write_text(json.dumps({"sources": recs}), encoding="utf-8")
            sources = BB._boundaries_sources(self.cfg, Ctx("dev", Path(td)))
        self.assertEqual(len(sources), 27)                                 # 4 + 15 + 8
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        sub = {"$ref": "#/$defs/source", "$defs": schema["$defs"]}
        ids = set()
        for s in sources:
            jsonschema.validate(s, sub)                                  # file names without a slash, dates valid, license family known
            self.assertNotIn(s["source_id"], ids)
            ids.add(s["source_id"])
            self.assertTrue(s["inputs"], s["source_id"])
            files = [i["file"] for i in s["inputs"]]
            self.assertEqual(len(files), len(set(files)), s["source_id"])  # no input twice
        by = {s["source_id"]: s for s in sources}
        for sid in NEW_SOURCE_IDS:
            self.assertIn(sid, by)
        self.assertEqual([i["file"] for i in by["wb_official_boundaries"]["inputs"]],
                         ["World Bank Official Boundaries", "World Bank Official Boundaries (NDLSA)"])
        wb = by["wb_official_boundaries"]
        self.assertEqual((wb["publisher"], wb["license"]["id"], wb["license"]["attribution_text"]),
                         ("World Bank", "CC-BY-4.0", "World Bank Official Boundaries (CC BY 4.0)"))
        self.assertEqual((wb["retrieved_at"], wb["edition"]), ("2026-12-02", "version 3, 2026-10-21 (june26 updates)"))
        for sid in NEW_SOURCE_IDS[1:]:
            s = by[sid]
            self.assertEqual(s["license"]["id"], "CC-BY-3.0-IGO", sid)
            self.assertTrue(s["license"]["attribution_text"].startswith("via OCHA (HDX, COD-AB); source: "), sid)
            self.assertEqual(s["rights_basis"]["text"], PB.HDX_NOTE, sid)
            self.assertEqual(len(s["inputs"]), 1, sid)
        self.assertEqual(by["tza_nbs_via_hdx"]["retrieved_at"], "2026-12-05")
        self.assertEqual(by["unicode_cldr"]["retrieved_at"], "2026-12-05")
        self.assertEqual(len(by["unicode_cldr"]["inputs"]), 2)
        self.assertEqual({by[s]["edition"] for s in HDX_ED}, set(HDX_ED.values()))
        self.assertEqual({s["rights_basis"]["checked_by"] for s in sources if s["source_id"] in set(NEW_SOURCE_IDS)},
                         {"script:check_bnd_phrases_v040.py"})

    def test_publisher_strings_equal_the_table(self) -> None:
        table = pd.read_csv(SOURCES_CSV, dtype=str, keep_default_na=False)
        have = {(r["publisher"]) for r in self.cfg["sources"]}
        for pub in set(table["publisher"]):
            self.assertIn(pub, have)
        for r in table.itertuples():                                       # every table product is hit by the match of its source
            src = next(s for s in self.cfg["sources"] if s["publisher"] == r.publisher)
            self.assertTrue(any(m in r.product for m in src["bnd_match"]), (r.iso3, r.product))

    def test_patches_are_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as td:                    # the patch of 0.4.0 against the yaml of 0.4.0
            (Path(td) / "layers").mkdir()
            (Path(td) / "layers" / "abf_boundaries.yaml").write_bytes(LAYER.read_bytes())
            old = Path.cwd()
            os.chdir(td)
            try:
                with contextlib.redirect_stdout(io.StringIO()) as buf:
                    self.assertEqual(PB.main(["x"]), 0)
            finally:
                os.chdir(old)
            self.assertIn("Nothing to change", buf.getvalue())
        if "| 39 countries | 612 units" in (ROOT / "content" / "methodology.md").read_text(encoding="utf-8"):
            with in_root(), contextlib.redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(PM.main(["x"]), 0)
                self.assertIn("Nothing to change", buf.getvalue())

    def test_methodology_numbers(self) -> None:
        text = (ROOT / "content" / "methodology.md").read_text(encoding="utf-8")
        if "| 39 countries | 612 units" not in text:
            self.skipTest("content/methodology.md has moved on to a later boundaries release")
        for needle in ("| 39 countries | 612 units", "| Pakistan | 6:", "| 7 countries | 151 units", "72 countries and territories",
                       "Act No. 21446", "`KAZ-1-43` is Kyzylorda Region", "`PAK-1-XJK`", "**World Bank boundaries.**",
                       "**Islands and lakes.**", "0.056 km² before, 0.00005 km² after", "World Bank Official Boundaries (CC BY",
                       "62 countries with national sources or World Bank"):
            self.assertTrue(needle in re.sub(r"\n  ", " ", text), needle)
        for old in ("the other 115 countries", "119 countries and", "The build was reproduced on a second machine."):
            self.assertNotIn(old, text)
        sec = re.search(r"## Administrative boundaries.*?(?=^## )", text, flags=re.S | re.M).group(0)
        self.assertFalse(CYR.search(sec))
        self.assertTrue(sec.endswith("\n\n"))                              # the blank line before the next section stays

    def test_known_gaps_numbers(self) -> None:
        gaps = self.cfg["coverage"]["known_gaps"]
        self.assertEqual(len(gaps), 31)
        self.assertIn("In 54 countries with more than one type", gaps[10])
        self.assertIn("In 21 countries the types are not filled", gaps[10])
        self.assertIn("(170 in this release)", gaps[4])
        self.assertIn("The other 72 countries and territories have ADM0 only", gaps[4])
        self.assertIn("62 countries whose first level comes from national sources, the World Bank or OCHA", gaps[5])
        self.assertIn("Mali, listed here in version 0.3.0, now has its new first level", gaps[2])
        self.assertTrue(gaps[3].startswith("First-level units built from Natural Earth are cut"))   # item 4 as in 0.3.0
        self.assertEqual(gaps[:2], PB.p30.KNOWN_GAPS[:2])
        self.assertEqual(gaps[6:10], PB.p30.KNOWN_GAPS[6:10])
        self.assertEqual(gaps[12:16], PB.p30.KNOWN_GAPS[12:16])
        self.assertEqual(gaps[17:20], PB.p30.KNOWN_GAPS[17:20])
        self.assertIn("TZA-1-01 is Dodoma, whose ISO 3166-2 code is TZ-03", gaps[30])
        for n in ("57,739", "50,989", "5,038", "2,552", "76,560", "78,431", "6,337", "21.0%", "11.9%"):
            self.assertIn(n, " ".join(gaps), n)
        self.assertIn("Tuvalu 73.4%", gaps[26])
        self.assertEqual(len(re.findall(r"\d+\.\d%", gaps[26])), 17)       # the 17 countries of item 27

    def test_description_and_method(self) -> None:
        self.assertIn("first-level units (ADM1) for 170 countries", self.cfg["description"])
        self.assertIn("769 units", self.cfg["description"])
        self.assertIn("5,936", PB.WHATS_NEW)
        self.assertIn("47 countries", self.cfg["verification"]["method"])
        self.assertEqual(self.cfg["coverage"]["geography"], PB.GEOGRAPHY)
        names = {f["name"]: f for f in self.cfg["fields"]}
        self.assertIn("national_adm1_units_v040.csv", names["name"]["description"])
        self.assertIn("versions 0.2.0 to 0.4.0", names["unit_type_en"]["description"])


HDX_ED = {"nam_nsa_via_hdx": "2020-01-09", "cod_grid3_via_hdx": "2026-11-26", "tza_nbs_via_hdx": "2018-10-19",
          "tcd_inseed_via_hdx": "2025-02-12", "mrt_ansade_via_hdx": "2024-03-27", "mli_igm_via_hdx": "2025-09-04",
          "lby_unosat_via_hdx": "2018-05-07"}


class PhraseCheck(unittest.TestCase):
    def _make_pages(self, t: Path, tcd_license: str = "cc-by-igo", wb_text: str = "<p>License: Creative Commons Attribution 4.0</p>") -> Path:
        pages = t / "pages"
        (pages / "_WB" / "pages").mkdir(parents=True)
        (pages / "_WB" / "pages" / "wb_dataset_page.html").write_text(wb_text, encoding="utf-8")
        words = {"NAM": "Namibia Statistics Agency", "COD": "GRID3 (CIESIN)", "TZA": "Tanzania National Bureau of Statistics",
                 "TCD": "Institut National de la Statistique", "MRT": "ANSADE", "MLI": "Mali Institut Géographique",
                 "LBY": "UNITAR-UNOSAT"}
        for iso, w in words.items():
            (pages / iso).mkdir()
            lic = tcd_license if iso == "TCD" else "cc-by-igo"
            (pages / iso / f"package_show_cod-ab-{iso.lower()}.json").write_text(
                json.dumps({"result": {"license_id": lic, "dataset_source": w}}), encoding="utf-8")
        (pages / "MLI" / "Pages").mkdir()
        (pages / "MLI" / "Pages" / "Atlas_InfrasctructuresSanitairesVF-DNAT-2025.pdf").write_bytes(b"%PDF-1.4 broken")
        return pages

    def _run(self, pages: Path, out: Path) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = CP.main(["x", "--pages", str(pages), "--out", str(out)])
        return code, buf.getvalue()

    def test_variants_decode_escaped_json(self) -> None:
        raw = '{"license":"\\u003cp\\u003eCreative Commons Attribution 4.0 International\\u003c/p\\u003e"}'
        self.assertTrue(any(re.search(CP.WB_RX, v) for v in CP.variants(raw)))
        self.assertTrue(any(re.search(CP.WB_RX, v) for v in CP.variants("Creative%20Commons%20Attribution%204.0%20International")))

    def test_phrases_found_and_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            pages = self._make_pages(t)
            code, out = self._run(pages, t / "out")
            self.assertIn("license phrase CC BY 4.0 found", out)
            self.assertIn("[ok]   COD: license_id cc-by-igo", out)
            if "pypdf is not installed" in out:
                self.assertEqual(code, 0)                                   # without pypdf the atlas is skipped with a warning
            else:
                self.assertIn("FAIL  DNAT atlas: the PDF cannot be read", out)
                self.assertEqual(code, 1)                                   # a broken PDF is a stop

    def test_wrong_license_is_a_stop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            pages = self._make_pages(t, tcd_license="other", wb_text="<p>no license here</p>")
            code, out = self._run(pages, t / "out")
            self.assertIn("FAIL  TCD: license_id is 'other', expected 'cc-by-igo'", out)
            self.assertIn("FAIL  World Bank page: no phrase", out)
            self.assertEqual(code, 1)

    def test_manifest_hash_difference_is_a_stop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            pages = self._make_pages(t)
            (t / "out").mkdir()
            (t / "out" / "sources_manifest.json").write_text(
                json.dumps({"inputs": [{"path": "X\\wb_dataset_page.html", "sha256": "0" * 64}]}), encoding="utf-8")
            code, out = self._run(pages, t / "out")
            self.assertIn("FAIL  wb_dataset_page.html: SHA-256", out)
            self.assertEqual(code, 1)


class FillSha(unittest.TestCase):
    def test_fill_and_stop_on_difference(self) -> None:
        import hashlib
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            names = ["validation_report.json", "unit_hashes.csv", "national_adm1_units_v040.csv", "national_adm1_report_v040.json",
                     "diag_outside_adm0_v030.json", "coverage_v040.csv", "neighbour_losses_v040.csv"]
            lines = [f"{hashlib.sha256(n.encode()).hexdigest()}  1  {n}" for n in names]
            (t / "release_sha256.txt").write_bytes(("\r\n".join(lines) + "\r\n").encode())
            real = hashlib.sha256((t / "release_sha256.txt").read_bytes()).hexdigest()
            old = FS.SHA_OF_LIST
            FS.SHA_OF_LIST = real
            try:
                y = re.sub(r"^  dir: '[^']+'", f"  dir: '{t.as_posix()}'", REL.read_text(encoding="utf-8"), flags=re.M)
                # the values of the release yaml are those of the real build: make them agree with this synthetic list
                for n in names:
                    y = re.sub(rf"(path: '[^']*{re.escape(n)}'\n    sha256: )\w+", rf"\g<1>{hashlib.sha256(n.encode()).hexdigest()}", y)
                p = t / "r.yaml"
                p.write_text(y, encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(FS.main(["x", str(p), "--apply"]), 0)
                filled = p.read_text(encoding="utf-8")
                self.assertNotIn("sha256: FILL", filled)
                self.assertIn(hashlib.sha256(b"coverage_v040.csv").hexdigest(), filled)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(FS.main(["x", str(p)]), 0)                  # a second run: nothing to fill, all equal
                p.write_text(filled.replace(hashlib.sha256(b"coverage_v040.csv").hexdigest(), "0" * 64), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(FS.main(["x", str(p)]), 1)                  # a value that differs from the list: a stop
            finally:
                FS.SHA_OF_LIST = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
