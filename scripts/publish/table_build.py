"""Release of the kind table: a set of CSV/Parquet tables without geometry (abf-dcpower 0.1.0, SPEC_DCPOWER r6 section 7).
Used by build_release.py.

The tables are made by the data step (scripts/dcpower/build_dcpower.py) into a folder. The release yaml names it:
    kind: table
    tables_dir: 'D:\\GISData\\dcpower\\abf-dcpower-v0.1.0'
    texts: [releases/dcpower_texts/abf_dcpower.yaml]
    files_sha256: {mentions.csv: <sha256>, ...}        # pinned from the delivery of the data step (G6)
    tables:
      - {table_id: mentions, csv: mentions.csv, parquet: mentions.parquet, key: [mention_id]}
      - {table_id: country_summary, csv: country_summary.csv, parquet: country_summary.parquet}
      - {table_id: country_layer, csv: country_layer.csv, key: [iso3]}
    extra_files: [{file: corrections_log.csv, text_key: corrections_log}]
    build_meta: build_meta.json
    frame_iso3_from: ...                              # optional: units.csv of the boundary release, checks iso3 (G14)

What this module does (every failed check is a stop):
  * G6   every file of the folder has the SHA-256 pinned in the yaml and the one in build_meta.json;
  * G14  row counts of the tables equal build_meta.json; the CSV and the Parquet file hold the same rows;
         the columns of each CSV equal the columns of the texts (a column without a text, or a text without a column, stops);
         the key columns have no duplicates; boundary_release of the build equals the yaml;
  * G7   letters outside the Latin alphabet only in the columns named in `verbatim_columns` of mentions.csv, and in `became` of
         those columns in corrections_log.csv (the public log: verbatim columns only);
  * G12  every number that the texts state (`facts`) is recomputed from the data;
  * G5   the licences of the sources by the rules of layer_build.gate_licences, plus: a source without a licence of its own
         (family none_stated) must be derived_facts with facts_only rights;
  * G1   meta.json against schemas/meta.schema.json (done by build_release.py).
It lays the files out in the release folder, builds meta.json from the texts and the data, and returns the plan entry.
"""
from __future__ import annotations

import csv
import logging
import re
import shutil
import unicodedata
from pathlib import Path
from typing import Any

from common import GateError, Report, load_yaml, read_json, resolve_path, sha256_file

log = logging.getLogger("publish.table")

# columns of mentions.csv that quote the documents word for word, in their original language (SPEC_DCPOWER section 3)
VERBATIM_COLUMNS = ("phrase", "value_as_written", "scope_term", "doc_title", "publisher", "attributed_to")
LOG_COLUMNS_VERBATIM = VERBATIM_COLUMNS            # corrections_log.csv: `became` may be non-Latin only for these fields
OFFICIAL = {"statistics_office", "government", "regulator", "system_operator", "parliament"}
ISO3 = re.compile(r"^[A-Z]{3}$")
INT = re.compile(r"^-?\d+$")
NUM = re.compile(r"^-?\d+(\.\d+)?([eE][-+]?\d+)?$")
BUILD_META_KEYS = ("dataset", "version", "status", "boundary_release", "inputs", "rows", "files")


def non_latin(text: str) -> bool:
    """True if the text has a letter outside the Latin alphabet (SPEC_DCPOWER r3: any script, not only Cyrillic)."""
    for ch in text:
        if ch.isalpha() and "LATIN" not in unicodedata.name(ch, "LATIN"):
            return True
    return False


def read_table(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        header = list(reader.fieldnames or [])
        return header, list(reader)


def column_type(values: list[str], override: str | None = None) -> str:
    if override:
        return override
    nonempty = [v for v in values if v != ""]
    if nonempty and all(INT.match(v) for v in nonempty):
        return "integer"
    if nonempty and all(NUM.match(v) for v in nonempty):
        return "number"
    return "string"


def compose_fields(table_id: str, header: list[str], rows: list[dict[str, str]], texts: dict[str, Any], report: Report) -> list[dict[str, Any]]:
    own = texts.get("fields") or {}
    nulls = texts.get("null_meaning") or {}
    types = texts.get("field_types") or {}
    missing = [c for c in header if c not in own]
    extra = [c for c in own if c not in header]
    if missing or extra:
        raise GateError("G14", f"{table_id}: columns without a text {missing}; texts for columns the CSV does not have {extra}")
    out: list[dict[str, Any]] = []
    for col in header:
        values = [r[col] for r in rows]
        nullable = any(v == "" for v in values)
        f: dict[str, Any] = {"name": col, "type": column_type(values, types.get(col)), "description": str(own[col]).strip(),
                             "nullable": nullable}
        if nullable:
            if col not in nulls:
                raise GateError("G14", f"{table_id}.{col}: the column has empty cells but the texts give no null_meaning")
            f["null_meaning"] = str(nulls[col]).strip()
        elif col in nulls:
            report.note(f"{table_id}.{col}: no empty cells, the null_meaning of the texts is not used (the field is not nullable)")
        out.append(f)
    unused = [c for c in nulls if c not in header]
    if unused:
        raise GateError("G14", f"{table_id}: null_meaning names columns that the CSV does not have: {unused}")
    return out


def labels_for(header: list[str], rows: list[dict[str, str]], all_labels: dict[str, dict[str, str]], table_id: str) -> dict[str, dict[str, str]]:
    """value_labels of the columns of this table; every value of the column must have a label (G14)."""
    out: dict[str, dict[str, str]] = {}
    for col in header:
        if col not in all_labels:
            continue
        used = {r[col] for r in rows if r[col] != ""}
        unknown = sorted(used - set(all_labels[col]))
        if unknown:
            raise GateError("G14", f"{table_id}.{col}: values without a label in the texts: {unknown[:6]}")
        out[col] = {k: str(v) for k, v in all_labels[col].items() if k in used}
    return out


def check_files(src: Path, rel: dict[str, Any], build_meta: dict[str, Any]) -> dict[str, str]:
    """G6: every file has the pinned SHA-256 and the one of build_meta.json. Returns name -> sha256."""
    pinned = rel.get("files_sha256") or {}
    if not pinned:
        raise GateError("G6", "the release yaml has no files_sha256 (the hashes of the files of the data step)")
    names = sorted(pinned)
    for t in rel["tables"]:
        for k in ("csv", "parquet"):
            if t.get(k) and t[k] not in pinned:
                raise GateError("G6", f"{t[k]} is not in files_sha256")
    for e in rel.get("extra_files") or []:
        if e["file"] not in pinned:
            raise GateError("G6", f"{e['file']} is not in files_sha256")
    got: dict[str, str] = {}
    for name in names:
        p = src / name
        if not p.exists():
            raise GateError("G6", f"file of the data step not found: {p} (tables_dir of the release yaml)")
        got[name] = sha256_file(p)
        if got[name] != pinned[name]:
            raise GateError("G6", f"{name}: SHA-256 {got[name]} differs from the one pinned in the release yaml {pinned[name]}")
        bm = (build_meta.get("files") or {}).get(name)
        if bm is not None and bm["sha256"] != got[name]:
            raise GateError("G6", f"{name}: SHA-256 differs from build_meta.json")
    on_disk = sorted(p.name for p in src.iterdir() if p.is_file())
    stray = sorted(set(on_disk) - set(names) - {rel.get("build_meta", "build_meta.json")})
    if stray:
        raise GateError("G6", f"files in tables_dir that the release yaml does not list: {stray}")
    return got


def recompute_facts(mentions: list[dict[str, str]], summary: list[dict[str, str]], layer: list[dict[str, str]]) -> dict[str, Any]:
    """The numbers that the texts state, from the data."""
    multi = [r for r in summary if int(r["n_mentions"]) > 1]
    differ = [r for r in multi if float(r["value_min"]) < float(r["value_max"])]
    no_year_g = [r for r in differ if r["period_year"] == "" and r["target_year"] == ""]
    cats: dict[str, list[str]] = {}
    for r in layer:
        cats.setdefault(r["source_category"], []).append(r["iso3"])
    return {
        "rows_mentions": len(mentions),
        "rows_country_summary": len(summary),
        "rows_country_layer": len(layer),
        "countries_with_statements": len({r["iso3"] for r in mentions}),
        "power_basis_unspecified": sum(r["power_basis"] == "unspecified" for r in mentions),
        "groups_with_several_statements": len(multi),
        "groups_with_differing_figures": len(differ),
        "groups_without_year_differing": len(no_year_g),
        "mentions_without_period_year_and_target_year": sum(r["period_year"] == "" and r["target_year"] == "" for r in mentions),
        "mva_statements": sum(r["unit_std"] == "MVA" for r in mentions),
        "official_countries": len(cats.get("official", [])),
        "official_via_media_countries": len(cats.get("official_via_media", [])),
        "not_checked_countries": len(cats.get("not_checked", [])),
        "via_media_iso3": sorted(cats.get("official_via_media", [])),
        **second_collection_facts(mentions, summary, layer),
    }


def second_collection_facts(mentions: list[dict[str, str]], summary: list[dict[str, str]], layer: list[dict[str, str]]) -> dict[str, Any]:
    """Numbers that the texts of 0.2.0 state (RES_texts_DCPOWER_v0_2_0.md section 2)."""
    power = [r for r in mentions if r["dimension"] in ("power", "apparent_power")]
    differ = [r for r in summary if int(r["n_mentions"]) > 1 and float(r["value_min"]) < float(r["value_max"])]
    ver = [r["verification"] for r in mentions]
    return {
        "not_found_iso3": sorted(r["iso3"] for r in layer if r["source_category"] == "not_found"),
        "power_statements": len(power),
        "power_statements_basis_unspecified": sum(r["power_basis"] == "unspecified" for r in power),
        "groups_differing_several_origins": sum(int(r["n_origins"]) > 1 for r in differ),
        "statements_second_collection": sum(r["row_origin"] == "collection_2" for r in mentions),
        "statements_reviewed": ver.count("reviewed"),
        "statements_re_checked": sum(v in ("confirmed", "disputed_fixed", "unclear") for v in ver),
        "statements_script_only": ver.count("not_sampled"),
        "statements_published_2026": sum(r["published_date"].startswith("2026") for r in mentions),
        "statements_published_2025": sum(r["published_date"].startswith("2025") for r in mentions),
        "statements_without_published_date": sum(r["published_date"] == "" for r in mentions),
        "statements_part_of_total": sum("Part of the total of" in r["note_en"] for r in mentions),
    }


def check_facts(texts: dict[str, Any], mentions: list[dict[str, str]], summary: list[dict[str, str]], layer: list[dict[str, str]],
                report: Report) -> None:
    """G12: every number of the texts against the data."""
    want = texts.get("facts") or {}
    if not want:
        raise GateError("G12", "the texts have no facts block (the numbers they state)")
    have = recompute_facts(mentions, summary, layer)
    bad = [f"{k}: texts {want[k]!r}, data {have.get(k)!r}" for k in want if have.get(k) != want[k]]
    unknown = [k for k in want if k not in have]
    if unknown:
        raise GateError("G12", f"facts the code cannot recompute: {unknown}")
    if bad:
        raise GateError("G12", "numbers of the texts differ from the data (RES corrects the texts or CODE-POWER the tables): " + "; ".join(bad))
    report.note(f"G12: {len(want)} numbers of the texts recomputed from the tables, all equal")


def check_language(mentions: list[dict[str, str]], log_rows: list[dict[str, str]], summary: list[dict[str, str]],
                   layer: list[dict[str, str]]) -> None:
    """G7: non-Latin letters only in the quoted columns (SPEC_DCPOWER section 3 and 1)."""
    bad: list[str] = []
    for r in mentions:
        for col, val in r.items():
            if col not in VERBATIM_COLUMNS and non_latin(val):
                bad.append(f"mentions {r['mention_id']}.{col}")
    for r in log_rows:
        if non_latin(r["was"]):
            bad.append(f"corrections_log {r['mention_id']}.was")
        if non_latin(r["became"]) and r["field"] not in LOG_COLUMNS_VERBATIM:
            bad.append(f"corrections_log {r['mention_id']}.became ({r['field']})")
        if non_latin(r["field"]) or non_latin(r["basis"]):
            bad.append(f"corrections_log {r['mention_id']}.field/basis")
    for name, rows in (("country_summary", summary), ("country_layer", layer)):
        for i, r in enumerate(rows):
            for col, val in r.items():
                if non_latin(val):
                    bad.append(f"{name} row {i + 2}.{col}")
    if bad:
        raise GateError("G7", f"{len(bad)} non-Latin values outside the quoted columns, for example {bad[:6]}")


def gate_source(source: dict[str, Any]) -> None:
    """G5 by the rules of layer_build.gate_licences, plus the rule for a source without a licence of its own."""
    import layer_build

    layer_build.gate_licences("abf-dcpower", [source])
    if source["license"]["family"] == "none_stated":
        if source["publication_mode"] != "derived_facts" or source["rights_basis"]["type"] != "facts_only":
            raise GateError("G5", "a source without a licence of its own must be derived_facts with rights_basis facts_only")


def compose_meta(rel: dict[str, Any], texts: dict[str, Any], tables_meta: list[dict[str, Any]], mentions: list[dict[str, str]],
                 doi: str | None, built_at: str, published_at: str) -> dict[str, Any]:
    source = {**texts["source"], "inputs": []}
    gate_source(source)
    iso3 = sorted({r["iso3"] for r in mentions})
    n_records = len(mentions)
    meta: dict[str, Any] = {
        "schema_version": "abf-meta-1.0",
        "kind": "table",
        "layer_id": rel["dataset"],
        "title": str(texts["title"]).strip(),
        "title_ru": str(texts["title_ru"]).strip(),
        "domain": rel.get("domain", "dc"),
        "description": str(texts["description"]).strip(),
        "tables": tables_meta,
        "sources": [source],
        "license": {k: (str(v).strip() if k == "attribution_text" else v) for k, v in texts["license"].items()},
        "rights_note": str(texts["rights_note"]).strip(),
        "boundary_release": str(rel["boundary_release"]),
        "freshness": {"source_current_through": texts["freshness"]["source_current_through"],
                      "source_cadence": texts["freshness"]["source_cadence"], "built_at": built_at,
                      "next_check": texts["freshness"].get("next_check")},
        "coverage": {"geography": texts["coverage_geography"], "iso3": iso3, "frame": None,
                     "n_units_frame": int(rel.get("n_units_frame", 242)), "n_units_covered": len(iso3),
                     "n_records": n_records, "known_gaps": [str(x).strip() for x in texts["known_gaps"]]},
        "download_formats": ["parquet", "csv"],
        "release": {"dataset": rel["dataset"], "version": str(rel["version"]), "tag": rel["tag"], "doi": doi, "published_at": published_at},
        "verification": {"levels": texts["verification"]["levels"], "method": str(texts["verification"]["method"]).strip(),
                         "sample_share": texts["verification"]["sample_share"],
                         "automated_checks": texts["verification"]["automated_checks"]},
        "citation": {k: str(v).strip() for k, v in texts["citation"].items()},
    }
    return meta


def build_tables(rel: dict[str, Any], out: Path, report: Report, doi: str | None, built_at: str, published_at: str
                 ) -> tuple[dict[str, Any], Path, dict[str, Any]] | None:
    """Check the tables of a release yaml (kind table), lay them out in out/, and return (plan entry, meta path, meta)."""
    if rel.get("kind") != "table":
        return None
    for k in ("tables_dir", "texts", "tables", "boundary_release", "files_sha256"):
        if not rel.get(k):
            raise GateError("G14", f"the release yaml of the kind table has no {k}")
    if rel.get("layers"):
        raise GateError("G14", "a release of the kind table must not list layers")
    src = resolve_path(rel["tables_dir"])
    if not src.is_dir():
        raise GateError("G6", f"tables_dir not found: {src}")
    bm_name = rel.get("build_meta", "build_meta.json")
    build_meta = read_json(src / bm_name) if (src / bm_name).exists() else None
    if build_meta is None:
        raise GateError("G6", f"{src / bm_name} not found")
    for k in BUILD_META_KEYS:
        if k not in build_meta:
            raise GateError("G14", f"build_meta.json has no key {k}")
    if build_meta["dataset"] != rel["dataset"] or str(build_meta["version"]) != str(rel["version"]):
        raise GateError("G14", f"build_meta.json is of {build_meta['dataset']} {build_meta['version']}, the release is {rel['dataset']} {rel['version']}")
    if build_meta["status"] != "built":
        raise GateError("G14", f"build_meta.json status is {build_meta['status']!r}, expected 'built' (a draft of the data step is not a release)")
    if build_meta["boundary_release"] != rel["boundary_release"]:
        raise GateError("G14", f"the tables are made on {build_meta['boundary_release']}, the release yaml has boundary_release {rel['boundary_release']}")
    got = check_files(src, rel, build_meta)

    texts: dict[str, Any] = {}
    for p in rel["texts"]:
        data = load_yaml(resolve_path(p))
        for k, v in data.items():
            texts[k] = {**texts[k], **v} if isinstance(v, dict) and isinstance(texts.get(k), dict) else v
    for k in ("title", "title_ru", "description", "license", "rights_note", "source", "citation", "freshness", "coverage_geography",
              "tables", "known_gaps", "verification", "facts", "value_labels", "file_descriptions"):
        if not texts.get(k):
            raise GateError("G14", f"the texts have no {k}")

    dst = out / "tables"
    dst.mkdir(parents=True, exist_ok=True)
    data: dict[str, tuple[list[str], list[dict[str, str]]]] = {}
    tables_meta: list[dict[str, Any]] = []
    plan_tables: list[dict[str, Any]] = []
    for t in rel["tables"]:
        tid = t["table_id"]
        if tid not in (texts["tables"] or {}):
            raise GateError("G14", f"{tid}: the texts have no tables.{tid}")
        header, rows = read_table(src / t["csv"])
        data[tid] = (header, rows)
        expected_rows = build_meta["rows"].get(tid)
        if expected_rows != len(rows):
            raise GateError("G14", f"{tid}: {len(rows)} rows in {t['csv']}, build_meta.json says {expected_rows}")
        if not rows:
            raise GateError("G14", f"{tid}: no rows")
        for kcol in t.get("key") or []:
            if kcol not in header:
                raise GateError("G14", f"{tid}: key column {kcol} is not in the CSV")
        if t.get("key"):
            keys = [tuple(r[c] for c in t["key"]) for r in rows]
            if len(set(keys)) != len(keys):
                raise GateError("G14", f"{tid}: duplicate values of the key {t['key']}")
        if t.get("parquet"):
            import pyarrow.parquet as pq

            pt = pq.read_table(src / t["parquet"])
            if list(pt.column_names) != header or pt.num_rows != len(rows):
                raise GateError("G14", f"{tid}: {t['parquet']} has other columns or rows than {t['csv']}")
        tx = texts["tables"][tid]
        tmeta = {"table_id": tid, "file": f"tables/{t['csv']}", "description": str(tx["description"]).strip(), "rows": len(rows),
                 "fields": compose_fields(tid, header, rows, tx, report)}
        if t.get("parquet"):
            tmeta["parquet_file"] = f"tables/{t['parquet']}"
        lab = labels_for(header, rows, texts["value_labels"], tid)
        if lab:
            tmeta["value_labels"] = lab
        tables_meta.append(tmeta)
        for k in ("csv", "parquet"):
            if t.get(k):
                shutil.copyfile(src / t[k], dst / t[k])
        plan_tables.append({"table_id": tid, "rows": len(rows), "files": {k: f"tables/{t[k]}" for k in ("csv", "parquet") if t.get(k)}})

    mentions = data["mentions"][1] if "mentions" in data else []
    summary = data["country_summary"][1] if "country_summary" in data else []
    layer = data["country_layer"][1] if "country_layer" in data else []
    if not (mentions and summary and layer):
        raise GateError("G14", "the tables mentions, country_summary and country_layer are all needed")
    for r in mentions + layer:
        if not ISO3.match(r["iso3"]):
            raise GateError("G14", f"iso3 {r['iso3']!r} is not three capital letters")
    frame_ids = None
    if rel.get("frame_iso3_from"):
        fh = resolve_path(rel["frame_iso3_from"])
        _, frows = read_table(fh)
        frame_ids = {r["unit_id"] for r in frows if r.get("level", "ADM0") == "ADM0" and ISO3.match(r["unit_id"])}
    else:
        report.warn("frame_iso3_from is not set in the release yaml: iso3 are not checked against units.csv of the boundary release here "
                    "(Promote checks them against the boundaries of its list)")
    if frame_ids is not None:
        unknown = sorted({r["iso3"] for r in mentions + layer} - frame_ids)
        if unknown:
            raise GateError("G14", f"iso3 that are not units of the boundary frame: {unknown}")
        if {r["iso3"] for r in layer} != frame_ids:
            raise GateError("G14", "country_layer does not have exactly one row for each country of the frame")
    log_rows: list[dict[str, str]] = []
    for e in rel.get("extra_files") or []:
        shutil.copyfile(src / e["file"], dst / e["file"])
        if e["file"] == "corrections_log.csv":
            _, log_rows = read_table(src / e["file"])
    check_language(mentions, log_rows, summary, layer)
    check_facts(texts, mentions, summary, layer, report)

    meta = compose_meta(rel, texts, tables_meta, mentions, doi, built_at, published_at)
    shutil.copyfile(src / bm_name, out / "build_meta.json")        # the file of the data step, byte for byte
    meta_path = out / "meta.json"
    extra = [{"path": f"tables/{e['file']}", "description": str(texts["file_descriptions"][e["text_key"]]).strip()}
             for e in rel.get("extra_files") or []]
    report.note(f"table set {rel['dataset']}: {len(plan_tables)} tables, {len(mentions)} statements, {len(summary)} groups, "
                f"{len(layer)} countries of the frame")
    entry = {
        "tables": plan_tables,
        "meta": "meta.json",
        "build_meta": "build_meta.json",
        "extra_files": extra,
        "license": {k: texts["license"][k] for k in ("id", "name", "url", "family")},
    }
    return entry, meta_path, meta


def table_zenodo_names(entry: dict[str, Any]) -> list[str]:
    """Files of the set for zenodo_files.txt: the tables, the extra files, meta.json and build_meta.json (manifest.json is added later)."""
    names: list[str] = []
    for t in entry["tables"]:
        names += [Path(p).name for p in t["files"].values()]
    names += [Path(e["path"]).name for e in entry["extra_files"]]
    names += [entry["meta"], entry["build_meta"]]
    return names
