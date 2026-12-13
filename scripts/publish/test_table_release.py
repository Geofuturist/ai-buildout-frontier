r"""Tests of the release code of the kind table (abf-dcpower 0.1.0): table_build, schemas, manifest with tables, git copy, verify and
Promote helpers, check_branch.

Run from the repository root (Windows):
    python scripts\publish\test_table_release.py

What is real: the schemas, the code, the texts of the release (releases/dcpower_texts/abf_dcpower.yaml, with its column lists).
What is synthetic: the tables (a few rows in the real columns), made here with the same file names and build_meta.json keys as
scripts/dcpower/build_dcpower.py.
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_release as BR  # noqa: E402
import check_branch as CB  # noqa: E402
import finalize_release as FR  # noqa: E402
import make_zenodo_folder as MZ  # noqa: E402
import promote_release as PR  # noqa: E402
import scan_meta_texts as SM  # noqa: E402
import table_build as TB  # noqa: E402
import verify_release as VR  # noqa: E402
from common import GateError, load_yaml  # noqa: E402

ROOT = HERE.parent.parent
REAL_YAML = ROOT / "releases" / "abf-dcpower-v0.1.0.yaml"
REAL_TEXTS = ROOT / "releases" / "dcpower_texts" / "abf_dcpower.yaml"
FRAME = ["IRL", "RUS", "JPN", "FRA", "DEU"]
H64 = "a" * 64


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def write_csv(path: Path, header: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write_parquet(path: Path, header: list[str], rows: list[dict[str, str]]) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    pq.write_table(pa.table({c: [r[c] for r in rows] for c in header}), path)


def mention(i: int, iso: str, **kw: str) -> dict[str, str]:
    base = {"mention_id": f"{iso}-{i:03d}", "row_origin": "collection", "iso3": iso, "geo_scope": "country", "region": "",
            "dc_scope": "all_dc", "scope_term": "data centres", "quantity": "operating_capacity", "power_basis": "unspecified",
            "value_as_written": "1 GW", "value_low_std": "1000.0", "value_high_std": "1000.0", "unit_std": "MW", "dimension": "power",
            "ref_period": "2025", "period_year": "2025", "target_year": "", "publisher": "Example Grid", "publisher_type": "system_operator",
            "attributed_to": "", "origin_key": "Example Grid", "origin_type": "system_operator", "doc_title": "Report",
            "url": "https://example.org/a.pdf", "published_date": "2025-09", "published_precision": "month", "language": "en",
            "retrieved_at": "2026-10-25", "doc_sha256": H64, "phrase": "Data centres use 1 GW.", "phrase_check": "FOUND",
            "copies_seen": "1", "verification": "not_sampled", "note_en": ""}
    base.update(kw)
    return base


class TableReleaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="abf_table_test_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.src = self.tmp / "tables"
        self.src.mkdir()
        self.texts = load_yaml(REAL_TEXTS)
        cols = {t: list(self.texts["tables"][t]["fields"]) for t in ("mentions", "country_summary", "country_layer")}
        self.cols = cols
        self.mentions = [
            mention(1, "IRL", value_low_std="1000.0", value_high_std="1000.0"),
            mention(2, "IRL", value_as_written="1,2 GW", value_low_std="1200.0", value_high_std="1200.0", publisher_type="news",
                    origin_key="Press", origin_type="news", publisher="Press", verification="confirmed"),
            mention(1, "RUS", language="ru", value_as_written="1 ГВт", phrase="ЦОД потребляют 1 ГВт.", publisher="Минэнерго",
                    ref_period="unspecified", period_year="", note_en="Figure of the ministry, via a media report.",
                    publisher_type="news", origin_key="Ministry of Energy", origin_type="government", attributed_to="Минэнерго"),
            mention(1, "JPN", unit_std="MVA", dimension="apparent_power", value_low_std="500.0", value_high_std="500.0",
                    value_as_written="500 MVA", doc_title="", publisher_type="research", origin_type="research", origin_key="OCCTO"),
        ]
        sm = {"iso3": "IRL", "geo_scope": "country", "region": "", "dc_scope": "all_dc", "quantity": "operating_capacity",
              "dimension": "power", "period_year": "2025", "target_year": "", "ref_period": "", "n_mentions": "2", "n_origins": "2",
              "value_min": "1000.0", "value_max": "1200.0", "min_ids": "IRL-001", "max_ids": "IRL-002", "unit_std": "MW",
              "n_official": "1", "official_min": "1000.0", "official_max": "1000.0", "latest_published": "2025-09",
              "latest_published_precision": "month", "status": "found"}
        self.summary = [sm,
                        {**sm, "iso3": "RUS", "period_year": "", "n_mentions": "1", "n_origins": "1", "value_min": "1000.0",
                         "value_max": "1000.0", "min_ids": "RUS-001", "max_ids": "RUS-001", "n_official": "0", "official_min": "",
                         "official_max": ""},
                        {**sm, "iso3": "JPN", "dimension": "apparent_power", "n_mentions": "1", "n_origins": "1", "value_min": "500.0",
                         "value_max": "500.0", "min_ids": "JPN-001", "max_ids": "JPN-001", "unit_std": "MVA", "n_official": "0",
                         "official_min": "", "official_max": ""}]
        lay = {"iso3": "", "source_category": "official", "n_mentions": "2", "n_origins": "2", "n_official": "1",
               "latest_published": "2025-09", "latest_published_precision": "month"}
        self.layer = [{**lay, "iso3": "IRL"},
                      {**lay, "iso3": "RUS", "source_category": "official_via_media", "n_mentions": "1", "n_origins": "1", "n_official": "0"},
                      {**lay, "iso3": "JPN", "source_category": "non_official_only", "n_mentions": "1", "n_origins": "1", "n_official": "0"},
                      {**lay, "iso3": "FRA", "source_category": "not_checked", "n_mentions": "0", "n_origins": "0", "n_official": "0",
                       "latest_published": "", "latest_published_precision": ""},
                      {**lay, "iso3": "DEU", "source_category": "not_checked", "n_mentions": "0", "n_origins": "0", "n_official": "0",
                       "latest_published": "", "latest_published_precision": ""}]
        self.log = [{"mention_id": "IRL-002", "field": "value_low", "was": "1,2", "became": "1.2", "basis": "number format"},
                    {"mention_id": "RUS-001", "field": "attributed_to", "was": "Ministry (agent note)", "became": "Минэнерго", "basis": "R2"}]
        self.write_tables()
        self.make_frame()
        self.make_texts()
        self.rel = {
            "dataset": "abf-dcpower", "version": "0.1.0", "tag": "abf-dcpower-v0.1.0", "doi": None, "published_at": None,
            "boundary_release": "abf-boundaries-v0.3.0", "kind": "table", "domain": "dc", "n_units_frame": 5,
            "frame_iso3_from": str(self.tmp / "units.csv"), "tables_dir": str(self.src), "build_meta": "build_meta.json",
            "texts": [str(self.tmp / "texts.yaml")], "files_sha256": self.pins(),
            "tables": [{"table_id": "mentions", "csv": "mentions.csv", "parquet": "mentions.parquet", "key": ["mention_id"]},
                       {"table_id": "country_summary", "csv": "country_summary.csv", "parquet": "country_summary.parquet"},
                       {"table_id": "country_layer", "csv": "country_layer.csv", "key": ["iso3"]}],
            "extra_files": [{"file": "corrections_log.csv", "text_key": "corrections_log"}],
        }

    # ---- synthetic inputs
    def write_tables(self, status: str = "built") -> None:
        for name, rows in (("mentions", self.mentions), ("country_summary", self.summary), ("country_layer", self.layer)):
            write_csv(self.src / f"{name}.csv", self.cols[name], rows)
        write_parquet(self.src / "mentions.parquet", self.cols["mentions"], getattr(self, "parquet_mentions", None) or self.mentions)
        write_parquet(self.src / "country_summary.parquet", self.cols["country_summary"], self.summary)
        write_csv(self.src / "corrections_log.csv", ["mention_id", "field", "was", "became", "basis"], self.log)
        files = {p.name: {"bytes": p.stat().st_size, "sha256": sha(p.read_bytes())} for p in sorted(self.src.iterdir())
                 if p.name != "build_meta.json"}
        bm = {"dataset": "abf-dcpower", "version": "0.1.0", "status": status, "boundary_release": "abf-boundaries-v0.3.0",
              "tools": {"python": "3.13"}, "inputs": [], "rows": {"mentions": len(self.mentions), "country_summary": len(self.summary),
                                                                    "country_layer": len(self.layer)}, "files": files}
        (self.src / "build_meta.json").write_text(json.dumps(bm, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")

    def pins(self) -> dict[str, str]:
        return {p.name: sha(p.read_bytes()) for p in sorted(self.src.iterdir())}

    def make_frame(self) -> None:
        rows = [{"unit_id": i, "iso3": i, "level": "ADM0", "name": i} for i in FRAME] + [{"unit_id": "IRL-1-X", "iso3": "IRL", "level": "ADM1", "name": "x"}]
        write_csv(self.tmp / "units.csv", ["unit_id", "iso3", "level", "name"], rows)

    def make_texts(self, mutate=None) -> None:
        t = copy.deepcopy(self.texts)
        t["facts"] = TB.recompute_facts(self.mentions, self.summary, self.layer)
        t["known_gaps"] = ["Synthetic gap."]
        if mutate:
            mutate(t)
        (self.tmp / "texts.yaml").write_text(yaml.safe_dump(t, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def run_release(self, rel: dict | None = None, channel: str = "dev") -> Path:
        rel = rel or self.rel
        rp = self.tmp / "release.yaml"
        rp.write_text(yaml.safe_dump(rel, sort_keys=False, allow_unicode=True), encoding="utf-8")
        args = argparse.Namespace(release=str(rp), out=str(self.tmp / "out"), channel=channel, override=None,
                                  built_at="2026-12-14T12:00:00Z", verbose=False)
        self.assertEqual(BR.run(args), 0)
        return self.tmp / "out" / rel["tag"]

    def rebuild(self, status: str = "built") -> None:
        self.write_tables(status)
        self.rel["files_sha256"] = self.pins()

    # ---- tests
    def test_full_chain(self) -> None:
        out = self.run_release()
        plan = json.loads((out / "build_plan.json").read_text(encoding="utf-8"))
        self.assertEqual((plan["kind"], plan["layers"], plan["tile_builds"]), ("table", [], []))
        self.assertEqual([t["table_id"] for t in plan["tables"]], ["mentions", "country_summary", "country_layer"])
        for name in ("meta.json", "build_meta.json", "tables/mentions.csv", "tables/mentions.parquet", "tables/country_layer.csv",
                     "tables/corrections_log.csv"):
            self.assertTrue((out / name).exists(), name)
        self.assertEqual((out / "build_meta.json").read_bytes(), (self.src / "build_meta.json").read_bytes())
        manifest = FR.compose_manifest(plan, out)
        FR.validate_manifest(manifest)
        self.assertEqual(manifest["kind"], "table")
        self.assertEqual([t["rows"] for t in manifest["tables"]], [4, 3, 5])
        self.assertNotIn("parquet", manifest["tables"][2]["files"])
        files = FR.manifest_files(manifest, out)
        self.assertEqual(set(files), {"meta.json", "build_meta.json", "tables/mentions.csv", "tables/mentions.parquet",
                                      "tables/country_summary.csv", "tables/country_summary.parquet", "tables/country_layer.csv",
                                      "tables/corrections_log.csv"})
        for rel, ref in files.items():
            self.assertEqual(sha((out / rel).read_bytes()), ref["sha256"], rel)
        self.assertEqual(set(VR.files_of(manifest)), set(files))
        git = FR.files_for_git(manifest, plan)
        self.assertEqual(sorted(git), sorted(["meta.json", "build_meta.json", "tables/mentions.csv", "tables/country_summary.csv",
                                              "tables/country_layer.csv", "tables/corrections_log.csv", "manifest.json"]))
        z = (out / "zenodo_files.txt").read_text(encoding="utf-8").split("\n")
        for n in ("mentions.csv", "mentions.parquet", "country_summary.csv", "country_summary.parquet", "country_layer.csv",
                  "corrections_log.csv", "meta.json", "build_meta.json"):
            self.assertIn(n, z)
        self.assertTrue(any(x.startswith("manifest.json") for x in z))

    def test_public_meta(self) -> None:
        out = self.run_release()
        meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["kind"], meta["layer_id"], meta["domain"]), ("table", "abf-dcpower", "dc"))
        self.assertNotIn("fields", meta)
        self.assertEqual([t["table_id"] for t in meta["tables"]], ["mentions", "country_summary", "country_layer"])
        self.assertEqual([f["name"] for f in meta["tables"][0]["fields"]], self.cols["mentions"])
        self.assertEqual(meta["license"]["family"], "attribution")
        src = meta["sources"][0]
        self.assertEqual((src["publication_mode"], src["rights_basis"]["type"], src["license"]["family"]),
                         ("derived_facts", "facts_only", "none_stated"))
        self.assertEqual(meta["release"]["doi"], None)
        self.assertEqual(meta["coverage"]["n_units_frame"], 5)
        self.assertEqual(meta["coverage"]["iso3"], ["IRL", "JPN", "RUS"])
        self.assertEqual(meta["boundary_release"], "abf-boundaries-v0.3.0")
        self.assertIn("rights_note", meta)
        # nullable only where the data has empty cells; null_meaning only there
        m = {f["name"]: f for f in meta["tables"][0]["fields"]}
        self.assertTrue(m["region"]["nullable"] and "null_meaning" in m["region"])
        self.assertFalse(m["mention_id"]["nullable"] or "null_meaning" in m["mention_id"])
        self.assertEqual(m["value_low_std"]["type"], "number")
        self.assertEqual(m["copies_seen"]["type"], "integer")
        self.assertEqual(m["url"]["type"], "string")
        # value labels only for the values used
        self.assertEqual(set(meta["tables"][0]["value_labels"]["dimension"]), {"power", "apparent_power"})
        self.assertEqual(set(meta["tables"][2]["value_labels"]["source_category"]),
                         {"official", "official_via_media", "non_official_only", "not_checked"})

    def test_repeat_build_is_identical_and_final_has_doi(self) -> None:
        out = self.run_release()
        first = {p.relative_to(out).as_posix(): sha(p.read_bytes()) for p in out.rglob("*") if p.is_file() and p.name != "build_log.json"}
        shutil.rmtree(self.tmp / "out")
        out2 = self.run_release()
        second = {p.relative_to(out2).as_posix(): sha(p.read_bytes()) for p in out2.rglob("*") if p.is_file() and p.name != "build_log.json"}
        self.assertEqual(first, second)
        shutil.rmtree(self.tmp / "out")
        rel = copy.deepcopy(self.rel)
        rel["doi"] = "10.5281/zenodo.24999999"
        rel["published_at"] = "2026-12-14"
        out3 = self.run_release(rel, "final")
        meta = json.loads((out3 / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["release"]["doi"], meta["release"]["published_at"]), ("10.5281/zenodo.24999999", "2026-12-14"))

    def test_zenodo_folder_of_a_table_set(self) -> None:
        rel = copy.deepcopy(self.rel)
        rel["doi"] = "10.5281/zenodo.24999999"
        rel["published_at"] = "2026-12-14"
        out = self.run_release(rel, "final")
        plan = json.loads((out / "build_plan.json").read_text(encoding="utf-8"))
        manifest = FR.compose_manifest(plan, out)
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        _, copies = MZ.plan_copies(out)
        self.assertEqual(sorted(name for _, name in copies),
                         sorted(["mentions.csv", "mentions.parquet", "country_summary.csv", "country_summary.parquet",
                                 "country_layer.csv", "corrections_log.csv", "meta.json", "build_meta.json", "manifest.json"]))
        self.assertTrue(all(src.is_file() for src, _ in copies))
        (out / "tables" / "mentions.csv").write_bytes((out / "tables" / "mentions.csv").read_bytes() + b"x")
        with self.assertRaises(SystemExit):
            MZ.plan_copies(out)

    def stops(self, gate: str, mutate_rel=None) -> None:
        shutil.rmtree(self.tmp / "out", ignore_errors=True)
        rel = copy.deepcopy(self.rel)
        if mutate_rel:
            mutate_rel(rel)
        with self.assertRaises(GateError) as cm:
            self.run_release(rel)
        self.assertEqual(cm.exception.gate, gate, str(cm.exception))

    def test_g6_files(self) -> None:
        p = self.src / "mentions.csv"
        p.write_bytes(p.read_bytes() + b"\n")
        self.stops("G6")

    def test_g6_stray_file_and_missing_pin(self) -> None:
        (self.src / "extra.csv").write_text("a\n1\n", encoding="utf-8")
        self.stops("G6")
        (self.src / "extra.csv").unlink()
        self.stops("G6", lambda r: r["files_sha256"].pop("mentions.parquet"))

    def test_draft_build_is_a_stop(self) -> None:
        self.rebuild("draft: stop checks failed")
        self.stops("G14")

    def test_boundary_release_must_match(self) -> None:
        self.stops("G14", lambda r: r.update(boundary_release="abf-boundaries-v0.4.0"))

    def test_g12_numbers_of_the_texts(self) -> None:
        self.make_texts(lambda t: t["facts"].update(rows_mentions=999))
        self.stops("G12")
        self.make_texts(lambda t: t["facts"].update(official_countries=7))
        self.stops("G12")

    def test_g7_language(self) -> None:
        self.mentions[3]["note_en"] = "Заметка"            # not a quoted column
        self.rebuild()
        self.make_texts()
        self.stops("G7")
        self.mentions[3]["note_en"] = ""
        self.log[1]["became"] = "Минэнерго"               # a quoted column: allowed
        self.rebuild()
        self.make_texts()
        self.run_release()
        shutil.rmtree(self.tmp / "out")
        self.log.append({"mention_id": "RUS-001", "field": "region", "was": "x", "became": "Москва", "basis": "R"})
        self.rebuild()
        self.make_texts()
        self.stops("G7")

    def test_g14_columns_and_keys(self) -> None:
        self.make_texts(lambda t: t["tables"]["mentions"]["fields"].pop("note_en"))
        self.stops("G14")
        self.make_texts(lambda t: t["tables"]["mentions"]["fields"].update(extra_col="x"))
        self.stops("G14")
        self.make_texts(lambda t: t["tables"]["mentions"]["null_meaning"].pop("region"))
        self.stops("G14")
        self.make_texts()
        self.mentions[1]["mention_id"] = "IRL-001"          # duplicate key
        self.rebuild()
        self.make_texts()
        self.stops("G14")

    def test_g14_frame_and_labels(self) -> None:
        self.mentions[0]["iso3"] = "ZZZ"
        self.rebuild()
        self.make_texts()
        self.stops("G14")
        self.mentions[0]["iso3"] = "IRL"
        self.layer.pop()                                    # country_layer without one row of the frame
        self.rebuild()
        self.make_texts()
        self.stops("G14")
        self.layer.append({**self.layer[0], "iso3": "DEU", "source_category": "not_checked"})
        self.mentions[0]["quantity"] = "unlabeled_quantity"  # a value with no label in the texts
        self.rebuild()
        self.make_texts()
        self.stops("G14")

    def test_parquet_must_match_csv(self) -> None:
        self.parquet_mentions = self.mentions[:2]
        self.rebuild()
        self.make_texts()
        self.stops("G14")

    def test_g5_source_rules(self) -> None:
        self.make_texts(lambda t: t["source"]["license"].update(family="not_publishable"))
        self.stops("G5")
        self.make_texts(lambda t: t["source"].update(publication_mode="open_licence"))
        self.stops("G5")
        self.make_texts(lambda t: t["source"]["rights_basis"].update(type="license"))
        self.stops("G5")

    def test_g14_release_yaml(self) -> None:
        self.stops("G14", lambda r: r.update(layers=["layers\\x.yaml"]))
        self.stops("G14", lambda r: r.pop("texts"))

    def test_manifest_schema_rules(self) -> None:
        out = self.run_release()
        plan = json.loads((out / "build_plan.json").read_text(encoding="utf-8"))
        good = FR.compose_manifest(plan, out)
        for key in ("tables", "meta", "build_meta", "license"):
            bad = copy.deepcopy(good)
            del bad[key]
            with self.assertRaises(GateError, msg=key):
                FR.validate_manifest(bad)
        bad = copy.deepcopy(good)
        bad["layers"] = [{"layer_id": "x"}]
        with self.assertRaises(GateError):
            FR.validate_manifest(bad)
        bad = copy.deepcopy(good)
        del bad["kind"]                                     # without kind a manifest needs layers
        with self.assertRaises(GateError):
            FR.validate_manifest(bad)

    def test_meta_schema_rules(self) -> None:
        import jsonschema

        out = self.run_release()
        meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
        schema = json.loads((ROOT / "schemas" / "meta.schema.json").read_text(encoding="utf-8"))
        v = jsonschema.Draft202012Validator(schema)
        self.assertEqual(list(v.iter_errors(meta)), [])
        for mutate in (lambda m: m.pop("tables"), lambda m: m.pop("rights_note"), lambda m: m.update(fields=[]),
                       lambda m: m.update(layer_id="abf_dcpower"), lambda m: m.update(level="ADM0")):
            bad = copy.deepcopy(meta)
            mutate(bad)
            self.assertTrue(list(v.iter_errors(bad)))
        # a layer meta is as strict as before: layer_id with a hyphen, no fields
        layer = {"kind": "layer", "layer_id": "abf-x", "level": "ADM0"}
        self.assertTrue(any("layer_id" in "/".join(map(str, e.absolute_path)) for e in v.iter_errors({**meta, **layer, "tables": meta["tables"]})))

    def test_promote_reads_iso3_of_the_tables(self) -> None:
        out = self.run_release()
        plan = json.loads((out / "build_plan.json").read_text(encoding="utf-8"))
        manifest = FR.compose_manifest(plan, out)

        class Store:
            def get_bytes(self, key: str) -> bytes | None:
                rel = key[len(manifest["base_path"]):]
                return (out / rel).read_bytes() if (out / rel).exists() else None

        self.assertEqual(PR.table_unit_ids(Store(), manifest), {"IRL", "RUS", "JPN", "FRA", "DEU"})

    def test_check_branch_on_the_real_release(self) -> None:
        self.assertEqual(CB.check("abf-dcpower", "0.1.0", "dev"), [])
        # Before the DOI is set, final must stop on it; once it is set, final must not mention it.
        has_doi = load_yaml(REAL_YAML).get("doi") is not None
        doi_problems = [p for p in CB.check("abf-dcpower", "0.1.0", "final") if "doi" in p]
        self.assertEqual(bool(doi_problems), not has_doi)

    def test_real_yaml_and_texts(self) -> None:
        r = load_yaml(REAL_YAML)
        self.assertEqual((r["dataset"], r["version"], r["tag"], r["kind"]), ("abf-dcpower", "0.1.0", "abf-dcpower-v0.1.0", "table"))
        self.assertEqual(r["boundary_release"], "abf-boundaries-v0.3.0")
        self.assertTrue(r["doi"] is None or r["doi"].startswith("10.5281/zenodo."))
        self.assertTrue((r["doi"] is None) == (r["published_at"] is None))
        self.assertEqual(sorted(r["files_sha256"]), sorted(["mentions.csv", "mentions.parquet", "country_summary.csv", "country_summary.parquet",
                                                           "country_layer.csv", "corrections_log.csv", "build_meta.json"]))
        self.assertTrue(all(len(v) == 64 for v in r["files_sha256"].values()))
        self.assertTrue((ROOT / r["frame_iso3_from"]).exists())
        self.assertTrue((ROOT / r["texts"][0]).exists())
        t = load_yaml(REAL_TEXTS)
        self.assertEqual([len(t["tables"][k]["fields"]) for k in ("mentions", "country_summary", "country_layer")], [34, 22, 7])
        self.assertNotIn("unit", t["tables"]["mentions"]["fields"])             # SPEC section 3: unit, value_low, value_high are not published
        self.assertNotIn("value_low", t["tables"]["mentions"]["fields"])
        self.assertEqual(t["source"]["license"]["family"], "none_stated")
        self.assertEqual(t["license"]["family"], "attribution")
        import re
        for k in ("description", "rights_note"):
            self.assertIsNone(re.search(r"\[RES\]", str(t[k])))

    def test_scan_meta_texts_skips_the_data_tables_but_reads_meta(self) -> None:
        out = self.run_release()
        names = {f.relative_to(out).as_posix() for f in SM.public_text_files(out)}
        self.assertIn("meta.json", names)
        self.assertIn("build_meta.json", names)
        self.assertFalse(any(n.startswith("tables/") for n in names))
        self.assertEqual(SM.cyrillic_problems(out)[1], 0)         # the quoted Cyrillic of mentions.csv is not a problem
        self.assertEqual(SM.main(["scan_meta_texts.py", str(out)]), 0)
        meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
        meta["description"] += " Licence of the data."
        (out / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        self.assertEqual(SM.main(["scan_meta_texts.py", str(out)]), 1)   # British spelling in the meta.json of the root is found

    def test_non_latin(self) -> None:
        self.assertTrue(TB.non_latin("ЦОД"))
        self.assertTrue(TB.non_latin("数据中心"))
        self.assertFalse(TB.non_latin("Données: 5 MW, 12 % — Ørsted ß"))


if __name__ == "__main__":
    unittest.main()
