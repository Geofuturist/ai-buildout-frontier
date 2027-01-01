r"""Tests of the abf-boundaries 0.5.0 release code (no network, no real geometry, nothing written to the repository).

Run from the repository root (Windows):
    python scripts\publish\test_release_bnd_v050.py

What is real: the release yaml and the layer yaml of 0.5.0, boundaries\boundary_registry.csv, the registry of 0.4.0, the tables
national_sources_v050.csv, adm1_documents_v050.csv, adm1_status.csv, unit_changes_v050.csv and contested_areas.csv of the repository, schemas\manifest.schema.json.
What is synthetic: a small world of squares as the output of CODE-BND, its meta.json and reference files, What the synthetic world cannot
give: the share of confirmed units of verification.sample_share (the test of a final build lets the code count it).
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import io
import json
import logging
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))

import geopandas as gpd  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from shapely.geometry import LineString, box  # noqa: E402

import boundaries_build as BB  # noqa: E402
import build_release as BR  # noqa: E402
import finalize_release as FR  # noqa: E402
import make_zenodo_folder as MZ  # noqa: E402
import tilesio  # noqa: E402
from common import GateError, Report, load_yaml  # noqa: E402
from layer_build import Boundaries  # noqa: E402

REL = ROOT / "releases" / "abf-boundaries-v0.5.0.yaml"
LAYER = ROOT / "layers" / "abf_boundaries.yaml"
DOI = "10.5281/zenodo.99999999"

# the synthetic world: squares of one degree; PSE has two units that do not fill it (a whole-country contested row)
ADM0 = {"AFG": box(0, 0, 2, 1), "POL": box(2, 0, 3, 1), "PSE": box(3, 0, 4, 1), "IDN": box(10, 0, 11, 1), "USA": box(20, 0, 21, 1)}
ADM1 = {"AFG-1-A": box(0, 0, 1, 1), "AFG-1-B": box(1, 0, 2, 1), "POL-1-A": box(2, 0, 3, 1), "PSE-1-A": box(3, 0, 3.4, 1),
        "PSE-1-B": box(3.4, 0, 3.9, 1), "IDN-1-11": box(10, 0, 10.5001, 1), "USA-1-01": box(20, 0, 21, 1)}
ADM2 = {"USA-2-01001": box(20, 0, 21, 1)}
ANALYSIS = ["AFG_adm1_wb_20261021", "IDN_adm1_big_provinsi_20260612", "USA_adm1_cb2023_500k", "USA_adm2_cb2023_500k"]
CONTESTED_CSV = (
    "area_id,name,controlled_by,claimed_by,control_since,label,frame_unit_ids,source_control,source_claim,checked_at,checked_by,extent\n"
    "CA-0001,Area one,,POL,,Held by a party without a code,AFG-1-B,https://a.example,https://b.example,2027-01-01,human:V,whole\n"
    "CA-0002,Area two,PSE,AFG;POL,1967,Claimed by two,PSE;PSE-1-A;PSE-1-B,https://a.example,https://b.example,2027-01-01,human:V,whole\n"
    "CA-0003,Area three,AFG,POL,1990,A part of a unit,AFG-1-A,https://a.example,https://b.example,2027-01-01,human:V,part\n")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def units_frame(units: dict, level: str) -> gpd.GeoDataFrame:
    rows = []
    for uid, geom in units.items():
        iso3 = uid.split("-")[0]
        row = {"unit_id": uid, "iso3": iso3, "level": level, "parent_id": None if level == "ADM0" else iso3, "name": f"Unit {uid}",
               "unit_type_local": "region", "unit_type_en": "region", "method": "as_is", "source": "Synthetic",
               "source_vintage": "2026", "license": "CC0", "boundary_vintage": "2026", "src_ref": uid, "geometry": geom}
        if level == "ADM0":
            row.update(adm0_status="sovereign", ne_type="Sovereign country")
        rows.append(row)
    return gpd.GeoDataFrame(rows, crs=4326)


def contested_layer() -> gpd.GeoDataFrame:
    rows = [dict(area_id="CA-0001", name="Area one", controlled_by="", claimed_by="POL", control_since="",
                 label="Held by a party without a code", geometry=ADM1["AFG-1-B"]),
            dict(area_id="CA-0002", name="Area two", controlled_by="PSE", claimed_by="AFG;POL", control_since="1967",
                 label="Claimed by two", geometry=ADM0["PSE"])]
    return gpd.GeoDataFrame(rows, crs=4326)


def lines_layer() -> gpd.GeoDataFrame:
    rows = [("L0:AFG|POL", "ADM0", "AFG", "POL", "AFG", "POL", False, LineString([(2, 0), (2, 1)])),
            ("L1:AFG-1-A|AFG-1-B:d", "ADM1", "AFG-1-A", "AFG-1-B", "AFG", "AFG", True, LineString([(1, 0), (1, 1)]))]
    cols = ["line_id", "level", "unit_a", "unit_b", "iso3_a", "iso3_b", "disputed", "geometry"]
    return gpd.GeoDataFrame([dict(zip(cols, r)) for r in rows], crs=4326)


def source_records(cfg: dict) -> list[dict]:
    recs = [{"publisher": "geoBoundaries", "product": "geoBoundariesOpen-meta", "sha256": "f" * 64}]
    for i, s in enumerate(cfg["sources"]):
        for j, match in enumerate(s["bnd_match"]):
            product = f"Unicode CLDR release-48-2: common/{match}.xml" if s["source_id"] == "unicode_cldr" else f"{match} file {j}"
            recs.append({"publisher": s["publisher"], "product": product, "sha256": f"{i * 100 + j:064x}",
                         "retrieved_at": "2026-12-30T10:00:00Z"})
    return recs


def make_world(root: Path, cfg: dict) -> None:
    (root / "display").mkdir(parents=True)
    (root / "analysis").mkdir()
    for name, frame in (("adm0", units_frame(ADM0, "ADM0")), ("adm1", units_frame(ADM1, "ADM1")), ("adm2", units_frame(ADM2, "ADM2")),
                        ("contested_areas", contested_layer()), ("land_borders", lines_layer())):
        tilesio.write_parquet(frame, root / "display" / f"{name}.parquet")
    disputed = gpd.GeoDataFrame([{"unit_id": "XXX-0-1", "label": "Unassigned area", "area_km2": 1.0, "pov": "USA",
                                  "geometry": box(30, 0, 31, 1)}], crs=4326)
    tilesio.write_parquet(disputed, root / "display" / "adm0_disputed_unassigned.parquet")
    every = {**ADM1, **ADM2}
    for name in ANALYSIS:
        iso3, level = name.split("_")[0], name.split("_")[1].upper()
        ids = [u for u in every if u.startswith(f"{iso3}-{level[-1]}-")]
        frame = gpd.GeoDataFrame([{"unit_id": u, "iso3": iso3, "level": level, "parent_id": iso3, "geometry": every[u]}
                                  for u in ids], crs=4326)
        tilesio.write_parquet(frame, root / "analysis" / f"{name}.parquet")
    (root / "meta.json").write_text(json.dumps({"sources": source_records(cfg)}), encoding="utf-8")


def release_for_test(td: Path, final: bool, todo: bool = False) -> tuple[Path, dict, dict]:
    """The real 0.5.0 settings and texts on the synthetic world. final: a DOI is set. todo: one text is still [RES]."""
    rel = load_yaml(REL)
    cfg = load_yaml(LAYER)
    world = td / "bnd"
    make_world(world, cfg)
    if todo:
        cfg["coverage"]["known_gaps"][0] = BB.TODO_TEXT
    if final:
        cfg["verification"]["sample_share"] = {}
        rel.update(doi=DOI, published_at="2027-01-02")
    layer_path = td / "abf_boundaries.yaml"
    layer_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
    rel["layers"] = [str(layer_path)]
    rel["boundaries"]["dir"] = str(world)
    rel["file_map"] = {k: v for k, v in rel["file_map"].items() if k.startswith("display/") or k.split("/")[1] in ANALYSIS}
    rel["expected_counts"] = {"adm0": len(ADM0), "adm1": len(ADM1), "adm2": len(ADM2)}
    refs = rel["reference_files"]
    (td / "contested_areas.csv").write_bytes(CONTESTED_CSV.replace("\n", "\r\n").encode())       # as Git on Windows may give it
    refs["contested_areas"] = {"path": str(td / "contested_areas.csv"), "sha256": sha(CONTESTED_CSV.encode()), "lf": True}
    for key, value in refs.items():
        if isinstance(value, dict) and str(value.get("path", "")).startswith("D:"):
            name = value["path"].split("\\")[-1]
            data = b'{"ok": true}\n' if name.endswith(".json") else b"a,b\n1,2\n"
            (td / name).write_bytes(data)
            refs[key] = {"path": str(td / name), "sha256": sha(data)}
    notice = b"UNICODE LICENSE V3\n"
    (td / "unicode").mkdir()
    (td / "unicode" / "LICENSE.txt").write_bytes(notice)
    refs["license_unicode"] = {"find": str(td / "unicode"), "name": "*LICENSE*", "sha256": sha(notice),
                               "publish_as": "LICENSE_Unicode-3.0.txt"}
    rel_path = td / "release.yaml"
    rel_path.write_text(yaml.safe_dump(rel, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
    return rel_path, rel, cfg


@contextlib.contextmanager
def in_root():
    old = Path.cwd()
    os.chdir(ROOT)
    try:
        yield
    finally:
        os.chdir(old)


class Ctx:
    def __init__(self, channel: str = "final", root: Path | None = None) -> None:
        self.channel = channel
        self.warnings: list[str] = []
        self.report = SimpleNamespace(warn=self.warnings.append)
        self.boundaries = SimpleNamespace(root=root)


class WholeBuild(unittest.TestCase):
    """The whole release on the synthetic world: build, manifest, files for Zenodo."""

    def build(self, td: Path, channel: str, todo: bool = False) -> tuple[Path, str]:
        rel_path, _, _ = release_for_test(td, final=channel == "final", todo=todo)
        args = argparse.Namespace(release=str(rel_path), out=str(td / "out"), channel=channel, override=None,
                                  built_at=None, verbose=False)
        with in_root():
            self.assertEqual(BR.run(args), 0)
        out = td / "out" / "abf-boundaries-v0.5.0"
        return out, (out / "release_report.md").read_text(encoding="utf-8")

    def test_dev_build(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            out, report = self.build(Path(d), "dev")
            for name in ("land_borders.parquet", "land_borders.geojson.gz", "adm1_status.csv", "unit_changes_v050.csv",
                         "analysis_idn_adm1.parquet", "analysis_adm1_adm2.zip", "contested_areas.csv", "units.csv"):
                self.assertTrue((out / name).exists(), name)
            self.assertNotIn("[RES]", report)
            contested = tilesio.read_geo(out / "contested_areas.parquet")
            self.assertEqual(list(contested["area_id"]), ["CA-0001", "CA-0002"])
            self.assertEqual(list(contested["extent"]), ["whole", "whole"])
            self.assertTrue(pd.isna(contested["controlled_by"].iloc[0]))
            table = (out / "contested_areas.csv").read_bytes()
            self.assertNotIn(b"\r", table)                                     # published with LF, the pinned form
            self.assertEqual(sha(table), sha(CONTESTED_CSV.encode()))
            lines = tilesio.read_geo(out / "land_borders.parquet")
            self.assertEqual(str(lines["disputed"].dtype), "bool")
            self.assertEqual(list(lines["line_id"]), sorted(lines["line_id"]))
            plan = json.loads((out / "build_plan.json").read_text(encoding="utf-8"))
            self.assertIn("boundaries_land_borders", [x["layer_id"] for x in plan["layers"]])
            meta = json.loads((out / "abf_boundaries.meta.json").read_text(encoding="utf-8"))
            ids = [c["id"] for c in meta["verification"]["automated_checks"]]
            self.assertIn("registry_published", ids)
            self.assertNotIn("registry_verified", ids)
            contested_check = [c for c in meta["verification"]["automated_checks"] if c["id"] == "contested_areas_valid"][0]
            self.assertIn("in the 3 rows of contested_areas.csv", contested_check["description"])
            self.assertIn("holds the 2 areas", contested_check["description"])
            fields = {f["name"]: f for f in meta["fields"]}
            self.assertTrue(fields["controlled_by"]["nullable"])
            self.assertIn("extent", fields)
            share = meta["verification"]["sample_share"]
            self.assertEqual(sorted(share), ["adm1_countries_official_document", "adm1_units_official_document"])
            self.assertEqual(share["adm1_countries_official_document"], 0.889)  # 193 of 217 countries of the real registry

    def test_final_build_archive_manifest_zenodo(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            out, _ = self.build(Path(d), "final")
            singles = sorted(p.name for p in out.glob("analysis_*.parquet"))
            self.assertEqual(len(singles), len(ANALYSIS))
            with zipfile.ZipFile(out / "analysis_adm1_adm2.zip") as z:
                self.assertEqual(z.namelist(), singles)
                for name in singles:
                    self.assertEqual(z.read(name), (out / name).read_bytes())
                self.assertEqual({i.compress_type for i in z.infolist()}, {zipfile.ZIP_STORED})
            listed = (out / "zenodo_files.txt").read_text(encoding="utf-8").splitlines()
            self.assertIn("analysis_adm1_adm2.zip", listed)
            self.assertFalse([n for n in listed if n.startswith("analysis_") and n.endswith(".parquet")])

            plan = json.loads((out / "build_plan.json").read_text(encoding="utf-8"))
            for layer in plan["layers"]:
                (out / layer["tiles"]["file"]).write_bytes(b"PMTiles\x03")
            manifest = FR.compose_manifest(plan, out)
            FR.validate_manifest(manifest)
            extra = {e["path"]: e for e in manifest["extra_files"]}
            self.assertEqual(extra["analysis_adm1_adm2.zip"]["members"], singles)
            for name in singles:                                               # each file has its own SHA-256
                self.assertEqual(extra[name]["sha256"], sha((out / name).read_bytes()))
            (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            _, copies = MZ.plan_copies(out)
            names = [n for _, n in copies]
            self.assertIn("analysis_adm1_adm2.zip", names)
            self.assertFalse([n for n in names if n.startswith("analysis_") and n.endswith(".parquet")])
            self.assertLessEqual(len(names), 100)

    def test_text_not_filled_stops_a_final_build(self) -> None:
        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(GateError, "are still"):
            self.build(Path(d), "final", todo=True)

    def test_archive_is_the_same_twice(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            for n in ("analysis_b.parquet", "analysis_a.parquet"):
                (t / n).write_bytes(n.encode())
            extra = [{"file": t / "analysis_b.parquet"}, {"file": t / "analysis_a.parquet"}]
            out = []
            for i in range(2):
                (t / str(i)).mkdir()
                e = BB.build_analysis_archive({"file": "x.zip", "prefix": "analysis_"}, t / str(i), extra, [])
                out.append(e["file"].read_bytes())
                self.assertEqual(e["members"], ["analysis_a.parquet", "analysis_b.parquet"])
            self.assertEqual(out[0], out[1])


class Gates(unittest.TestCase):
    def test_published_column(self) -> None:
        reg = pd.DataFrame([{"iso3": "AFG", "level": "ADM1", "verified": "false", "published": "true"},
                            {"iso3": "POL", "level": "ADM1", "verified": "true", "published": "false"}])
        b = Boundaries(root=Path("."), registry=reg)
        self.assertTrue(b.published("AFG", "ADM1"))
        self.assertFalse(b.published("POL", "ADM1"))
        old = Boundaries(root=Path("."), registry=reg.drop(columns="published"))
        self.assertEqual((old.gate_column(), old.published("AFG", "ADM1"), old.published("POL", "ADM1")), ("verified", False, True))

    def test_registry_kept_columns(self) -> None:
        rel = load_yaml(REL)
        with in_root():
            lines: list[str] = []
            BB.check_registry_kept_columns(rel, lines)
            self.assertIn("173 rows", lines[0])
            with tempfile.TemporaryDirectory() as d:
                reg = pd.read_csv(ROOT / "boundaries" / "boundary_registry.csv", dtype=str, keep_default_na=False)
                reg.loc[(reg["iso3"] == "POL") & (reg["level"] == "ADM1"), "license"] = "other"
                reg.to_csv(Path(d) / "r.csv", index=False)
                with self.assertRaisesRegex(GateError, "POL\\|ADM1: license"):
                    BB.check_registry_kept_columns(dict(rel, boundaries={**rel["boundaries"], "registry": str(Path(d) / "r.csv")}), [])

    def test_release_settings_and_tables(self) -> None:
        rel = load_yaml(REL)
        fm = rel["file_map"]
        analysis = [k for k in fm if k.startswith("analysis/")]
        self.assertEqual((len(analysis), len(set(fm.values())) == len(fm)), (118, True))
        self.assertEqual(fm["analysis/IDN_adm1_big_provinsi_20260612"], "analysis_idn_adm1")
        for key in rel["reference_files"]:
            self.assertIn(key, BB.REFERENCE_DESCRIPTIONS, key)
        for key, value in rel["reference_files"].items():
            if isinstance(value, dict) and value.get("lf"):                 # the pinned tables of the repository
                data = (ROOT / value["path"].replace("\\", "/")).read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(sha(data), value["sha256"], key)
        self.assertNotIn(BB.TODO_TEXT, REL.read_text(encoding="utf-8") + LAYER.read_text(encoding="utf-8"))
        for mark in ("{n_rows}", "{n_whole}"):
            self.assertIn(mark, rel["check_texts"]["contested_areas"])
        table = BB._read_contested_csv(ROOT / "boundaries" / "contested_areas.csv")
        self.assertEqual(table["extent"].value_counts().to_dict(), {"whole": 23, "part": 12})

    def test_contested_outline_of_a_whole_country(self) -> None:
        ids = ["PSE", "PSE-1-A", "PSE-1-B", "ISR-1-Z"]
        self.assertEqual(BB.contested_outline_ids(ids, {"PSE", "ISR"}), ["PSE", "ISR-1-Z"])

    def test_lines_layer_checks(self) -> None:
        levels = {"adm0": units_frame(ADM0, "ADM0"), "adm1": units_frame(ADM1, "ADM1")}
        BB.check_land_borders_input(lines_layer(), levels, [])
        for change, message in ((lambda g: g.assign(disputed=["no", "yes"]), "true or false"),
                                (lambda g: g.assign(level=[0, 1]), "ADM0 or ADM1"),
                                (lambda g: g.assign(unit_b=["POL", "AFG-1-Z"]), "not in the release"),
                                (lambda g: g.assign(line_id=["x", "x"]), "not unique")):
            with self.assertRaisesRegex(GateError, message):
                BB.check_land_borders_input(change(lines_layer()), levels, [])

    def test_source_coverage(self) -> None:
        cfg = load_yaml(LAYER)
        rel = load_yaml(REL)
        with tempfile.TemporaryDirectory() as d:
            recs = source_records(cfg)
            (Path(d) / "meta.json").write_text(json.dumps({"sources": recs}), encoding="utf-8")
            BB.check_source_coverage(cfg, rel, Ctx(root=Path(d)), [])
            recs.append({"publisher": "New Publisher", "product": "New file", "sha256": "e" * 64})
            (Path(d) / "meta.json").write_text(json.dumps({"sources": recs}), encoding="utf-8")
            with self.assertRaisesRegex(GateError, "New Publisher"):
                BB.check_source_coverage(cfg, rel, Ctx(root=Path(d)), [])

    def test_inputs_with_one_name_stay_apart(self) -> None:
        rows = [({"file": "P", "sha256": "a" * 64}, {"iso3": "COK"}), ({"file": "P", "sha256": "b" * 64}, {"iso3": "MDV"}),
                ({"file": "Q", "sha256": "c" * 64}, {})]
        self.assertEqual([i["file"] for i in BB._distinct_input_names(rows)], ["P (COK)", "P (MDV)", "Q"])

    def test_decimals(self) -> None:
        rel = {"coordinate_decimals": {"IDN": 4}, "file_map": {}}
        levels = {"adm1": units_frame({"IDN-1-11": box(10, 0, 10.50001, 1)}, "ADM1")}
        with self.assertRaisesRegex(GateError, "more than 4 decimals"):
            BB.check_coordinate_decimals(Ctx("final"), rel, levels, [])
        dev = Ctx("dev")
        BB.check_coordinate_decimals(dev, rel, levels, [])
        self.assertEqual(len(dev.warnings), 1)

    def idn(self, ends: float = 2e-6):
        """Two units of Indonesia with a common edge; the line has ends a fraction of a meter beyond the two junctions,
        as the shared edge of the build does. The country line is not on the grid and must stay as it is."""
        units = units_frame({"IDN-1-11": box(10, 0, 10.5, 1), "IDN-1-12": box(10.5, 0, 11, 1)}, "ADM1")
        rows = [("L0:IDN|MYS", "ADM0", "IDN", "MYS", "IDN", "MYS", False, LineString([(10, 1.0000012), (11, 1)])),
                ("L1:IDN-1-11|IDN-1-12", "ADM1", "IDN-1-11", "IDN-1-12", "IDN", "IDN", False,
                 LineString([(10.5 - ends, 0), (10.5, 0), (10.5, 1), (10.5 + ends, 1)]))]
        cols = ["line_id", "level", "unit_a", "unit_b", "iso3_a", "iso3_b", "disputed", "geometry"]
        return units, gpd.GeoDataFrame([dict(zip(cols, r)) for r in rows], crs=4326)

    def test_lines_are_rounded(self) -> None:
        table = ROOT / load_yaml(REL)["line_rounding_sources"].replace("\\", "/")
        self.assertEqual(BB._decimals_by_country(table), {"IDN": 4})
        units, lines = self.idn()
        report: list[str] = []
        out = BB.round_lines(lines, units, table, report)
        self.assertEqual(len(out), 2)
        self.assertEqual(list(out.geometry.iloc[1].coords), [(10.5, 0.0), (10.5, 1.0)])
        self.assertEqual(out.geometry.iloc[1].geom_type, "LineString")
        self.assertTrue(out.geometry.iloc[0].equals_exact(lines.geometry.iloc[0], 0))       # ADM0: not touched
        self.assertIn("2 vertices had more, 2 repeated points removed", report[0])
        rel = {"coordinate_decimals": {"IDN": 4}, "file_map": {"display/land_borders": "land_borders"}}
        checked: list[str] = []
        BB.check_coordinate_decimals(Ctx("final"), rel, {"adm1": units}, checked, out)
        self.assertIn("2 vertices in display/land_borders have at most 4", checked[-1])

    def test_lines_rounding_stops(self) -> None:
        table = ROOT / "boundaries" / "national_sources_v050.csv"
        units, lines = self.idn()
        for geom, message in ((LineString([(10.5, 0), (10.5003, 0.5), (10.5, 1)]), "not vertices of IDN-1-11"),
                              (LineString([(10.5, 0), (10.5, 0.000002)]), "shorter than 1e-5")):
            with self.assertRaisesRegex(GateError, message):
                BB.round_lines(lines.assign(geometry=gpd.GeoSeries([lines.geometry.iloc[0], geom], crs=4326)), units, table, [])

    def test_mali_document_address(self) -> None:
        url = "https://dnat.gouv.ml/wp-content/uploads/2026/01/Atlas_InfrasctructuresSanitairesVF-DNAT-2025.pdf"
        reg = pd.read_csv(ROOT / "boundaries" / "boundary_registry.csv", dtype=str, keep_default_na=False)
        cell = reg.loc[(reg["iso3"] == "MLI") & (reg["level"] == "ADM1"), "verified_against"].iloc[0]
        self.assertIn(f"; {url}; ", cell)
        docs = pd.read_csv(ROOT / "boundaries" / "adm1_documents_v050.csv", dtype=str, keep_default_na=False)
        self.assertEqual(docs.loc[docs["iso3"] == "MLI", "document_url"].iloc[0], url)

    def test_local_paths(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            good = Path(d) / "a.json"
            good.write_text('{"u": "https://example.org/x", "p": "downloads:MANUAL_050/IDN"}', encoding="utf-8")
            BR.check_no_local_paths([good], Report("t"))
            for i, text in enumerate(('{"folder": "D:\\\\GISData\\\\x"}', "see C:/Users/x")):
                bad = Path(d) / f"b{i}.json"
                bad.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(GateError, "local paths"):
                    BR.check_no_local_paths([good, bad], Report("t"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    unittest.main(verbosity=2)
