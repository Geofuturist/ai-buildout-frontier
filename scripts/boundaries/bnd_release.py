#!/usr/bin/env python3
"""
bnd_release.py -- what abf-boundaries 0.5.0 adds on top of the unit layers (SPEC_BND_v0_5_0.md r10 S4.5, S5, S6, S11).
Not run directly: build_boundaries.py writes the outputs, validate_boundaries.py checks them.

    display/land_borders      shared edges: ADM0 between two frame countries, ADM1 between two units of one country
    adm1_status.csv           242 rows: every ADM0 unit either has units or has a documented reason
    unit_changes_v050.csv     ADM1 units that differ from abf-boundaries 0.4.0

Inputs (committed): boundaries/adm1_reasons_v050.csv, boundaries/adm1_documents_v050.csv, and the previous release folder.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import Geod

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bnd_common as c  # noqa: E402

REASONS_NAME = "adm1_reasons_v050.csv"
DOCUMENTS_NAME = "adm1_documents_v050.csv"
STATUS_NAME = "adm1_status.csv"
CHANGES_NAME = "unit_changes_v050.csv"
LINES_NAME = "land_borders"

STATUS_COLUMNS = ["iso3", "name_en", "adm1_status", "n_units", "reason_en", "source_en", "source_url", "checked_at"]
CHANGE_COLUMNS = ["unit_id", "change", "from_unit_ids", "basis_en", "document_url", "effective_date", "area_diff_pct"]
DIFF_CHANGES = ("territory_changed", "source_changed")   # area_diff_pct is filled for these two only
REASON_STATUSES = ("no_first_level", "none_found", "no_agreed_sovereign", "no_open_boundary")

# SPEC S2.2 and S2.3: the countries whose units may differ from 0.4.0 in code, territory or source file
FIXED_COUNTRIES = ("AGO", "COG", "TLS", "LBN", "SSD", "DNK", "GIN", "IRQ", "CIV")
REPLACED_SOURCE_COUNTRIES = ("IDN",)

LINE_TOL_DEG = 2e-6    # two boundaries closer than this are one shared edge (~0.2 m)
MIN_LINE_DEG = 1e-5    # shorter pieces are corner stubs, not an edge (~1 m)
MIN_DISPUTED_DEG = 1e-4  # a stretch along a contested territory that reaches less than this is a touch (~10 m)
# SPEC S5 p.4: whose territory changed is decided by the documents on the division, not by the area
TERRITORY_CHANGED_UNITS = ("AGO-1-LUA", "AGO-1-MOX", "AGO-1-BGO", "AGO-1-CNO", "COG-1-5", "COG-1-7", "COG-1-8", "COG-1-12", "COG-1-14",
                           "COG-1-16", "TLS-1-DI", "LBN-1-JL", "SSD-1-UY", "SSD-1-JG", "GIN-1-K", "GIN-1-N")
# reforms of 2011 that the Natural Earth lines of 0.4.0 did not show: their own basis, no effective_date (SPEC S5 p.4)
_COG_2011 = ("Law No. 18-2011 of May 17, 2011: the district of Tchiamba-Nzassi was attached to Pointe-Noire; "
             "version 0.4.0 still showed it in Kouilou", "https://www.sgg.cg/JO/2011/congo-jo-2011-21.pdf")
_AGO_18_16 = "https://lex.ao/docs/assembleia-nacional/2016/lei-n-o-18-16-de-17-de-outubro/"
TERRITORY_BASIS = {
    "AGO-1-BGO": ("Law No. 13/84 of June 16, 1984: Bula Atumba, Dembos (Quibaxe) and Pango Aluqu\u00e9m were attached to Bengo; "
                  "Law No. 29/11 of September 1, 2011, art. 2: Icolo e Bengo and Qui\u00e7ama were detached from it; "
                  "version 0.4.0 showed neither change",
                  _AGO_18_16 + ";https://lex.ao/docs/assembleia-nacional/2011/lei-n-o-29-11-de-01-de-setembro/"),
    "AGO-1-CNO": ("Law No. 13/84 of June 16, 1984, as cited in Law No. 18/16 of October 17, 2016: Bula Atumba, Dembos (Quibaxe) "
                  "and Pango Aluqu\u00e9m were moved from Cuanza Norte to Bengo; version 0.4.0 still showed them in Cuanza Norte",
                  _AGO_18_16),
    "COG-1-16": _COG_2011,
    "COG-1-5": _COG_2011,
}
# parents named by the law although the 0.4.0 outline covers less than FROM_UNIT_MIN_SHARE of the new unit
FROM_UNIT_BY_DOCUMENT = {"AGO-1-XIB": ("AGO-1-LUA",)}
TERRITORY_CROSS_CHECK = 0.10   # cross-check only: another unit of these countries whose area differs by more is reported
# SPEC S5 p.8: in these countries the type is written per unit by the build; elsewhere the registry gives one value per country
OWN_TYPE_COUNTRIES = ("USA", "NOR")
ADM2_LEVEL_NAMES = ("USA", "FRA", "NOR")   # registry rows of level ADM2, each with a level_name_en
FROM_UNIT_MIN_SHARE = 0.05     # an old unit is listed in from_unit_ids if it covers this share of the new unit


def _read(path: Path) -> pd.DataFrame:
    if not Path(path).exists():
        raise c.BuildError(f"{path} not found. Stop.")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


# --------------------------------------------------------------------------
# land borders
# --------------------------------------------------------------------------

def _line_parts(geom) -> list:
    out = []
    stack = [geom]
    while stack:
        g = stack.pop()
        if g is None or g.is_empty:
            continue
        kind = shapely.get_type_id(g)
        if kind in (1, 2):        # LineString, LinearRing
            out.append(g)
        elif kind in (5, 7):      # MultiLineString, GeometryCollection
            stack.extend(shapely.get_parts(g))
    return out


def shared_edge(bound_a, bound_b):
    """The part of boundary `bound_a` that runs along boundary `bound_b`, or None."""
    a0, a1, a2, a3 = bound_a.bounds
    b0, b1, b2, b3 = bound_b.bounds
    pad = 10 * LINE_TOL_DEG
    x0, y0, x1, y1 = max(a0, b0) - pad, max(a1, b1) - pad, min(a2, b2) + pad, min(a3, b3) + pad
    if x0 >= x1 or y0 >= y1:
        return None
    near_a = shapely.clip_by_rect(bound_a, x0, y0, x1, y1)
    near_b = shapely.clip_by_rect(bound_b, x0, y0, x1, y1)
    if near_a.is_empty or near_b.is_empty:
        return None
    zone = shapely.buffer(near_b, LINE_TOL_DEG, quad_segs=1)
    parts = _line_parts(shapely.intersection(near_a, zone))
    if not parts:
        return None
    merged = shapely.line_merge(shapely.multilinestrings(parts))
    kept = [p for p in _line_parts(merged) if p.length >= MIN_LINE_DEG]
    if not kept:
        return None
    kept.sort(key=lambda g: (g.bounds, g.length))
    return kept[0] if len(kept) == 1 else shapely.multilinestrings(kept)


def _pairs(gdf: gpd.GeoDataFrame):
    """(unit_a, unit_b, boundary_a, boundary_b, iso3_a, iso3_b) for units whose envelopes come together."""
    g = gdf.sort_values("unit_id").reset_index(drop=True)
    geoms = g.geometry.values
    bounds = shapely.boundary(geoms)
    tree = shapely.STRtree(geoms)
    left, right = tree.query(geoms, predicate="dwithin", distance=LINE_TOL_DEG)
    for i, j in sorted(zip(left.tolist(), right.tolist())):
        if i < j:
            yield g["unit_id"].iat[i], g["unit_id"].iat[j], bounds[i], bounds[j], g["iso3"].iat[i], g["iso3"].iat[j]


def _as_line(parts: list):
    parts = sorted(parts, key=lambda g: (g.bounds, g.length))
    return parts[0] if len(parts) == 1 else shapely.multilinestrings(parts)


def _merged(parts: list) -> list:
    return _line_parts(shapely.line_merge(shapely.multilinestrings(parts))) if parts else []


def contested_edges(contested):
    """The outlines of the contested territories, widened by LINE_TOL_DEG, or None. Territories with the same controlled_by
    and claimed_by are united first: the line between them is not disputed."""
    if contested is None or not len(contested):
        return None
    edges = []
    for _, group in contested.groupby(["controlled_by", "claimed_by"], sort=True):
        geoms = list(group.geometry.values)
        if len(geoms) > 1:   # close slivers narrower than the line tolerance, so they do not count as an edge
            area = shapely.union_all(shapely.buffer(geoms, LINE_TOL_DEG, quad_segs=1))
            area = shapely.buffer(area, -LINE_TOL_DEG, quad_segs=1)
        else:
            area = geoms[0]
        edges.append(shapely.buffer(shapely.boundary(area), LINE_TOL_DEG, quad_segs=1))
    zone = shapely.union_all(edges)
    shapely.prepare(zone)
    return zone


def _reach(line) -> float:
    """Diagonal of the bounding box: how far a stretch goes, whatever its zigzags."""
    x0, y0, x1, y1 = line.bounds
    return float(np.hypot(x1 - x0, y1 - y0))


def split_by_zone(line, zone) -> tuple:
    """(disputed part or None, rest or None). A stretch inside the zone that reaches less than MIN_DISPUTED_DEG (a line that
    only touches the territory) goes with the rest; a leftover of the rest shorter than MIN_LINE_DEG goes with the disputed part."""
    if zone is None or not shapely.intersects(zone, line):
        return None, line
    inside = _merged(_line_parts(shapely.intersection(line, zone)))
    on = [p for p in inside if _reach(p) >= MIN_DISPUTED_DEG]
    if not on:
        return None, line
    outside = _merged(_line_parts(shapely.difference(line, zone)) + [p for p in inside if _reach(p) < MIN_DISPUTED_DEG])
    rest = [p for p in outside if p.length >= MIN_LINE_DEG]
    if not rest:
        return line, None
    on = _merged(on + [p for p in outside if p.length < MIN_LINE_DEG])
    return _as_line(on), _as_line(rest)


def build_land_borders(adm0: gpd.GeoDataFrame, adm1: gpd.GeoDataFrame, contested, log=None) -> gpd.GeoDataFrame:
    """`contested`: the layer contested_areas (territories with extent = whole). A pair of units gives one line, or two where
    only a stretch of the border is disputed: the second has the suffix ':d'. Other disputed layers do not count."""
    zone = contested_edges(contested)
    rows = []

    def add(number, a, b, ba, bb, ia, ib):
        line = shared_edge(ba, bb)
        if line is None:
            return
        on, rest = split_by_zone(line, zone)
        for part, disputed in ((rest, False), (on, True)):
            if part is not None:
                rows.append(dict(line_id=f"L{number}:{a}|{b}" + (":d" if disputed else ""), level=f"ADM{number}",
                                 unit_a=a, unit_b=b, iso3_a=ia, iso3_b=ib, disputed=disputed, geometry=part))

    for pair in _pairs(adm0):
        add(0, *pair)
    if log:
        log(f"  land borders: {len(rows)} lines between countries")
    n0 = len(rows)
    for iso3, group in adm1.groupby("iso3"):
        if len(group) > 1:
            for pair in _pairs(group):
                add(1, *pair)
    if log:
        log(f"  land borders: {len(rows) - n0} lines between ADM1 units, {sum(r['disputed'] for r in rows)} disputed line(s) in all")
    return gpd.GeoDataFrame(rows, crs=c.CRS_WGS84)


# --------------------------------------------------------------------------
# adm1_status
# --------------------------------------------------------------------------

def build_adm1_status(adm0: gpd.GeoDataFrame, adm1: gpd.GeoDataFrame, reasons_path: Path) -> pd.DataFrame:
    counts = adm1.groupby("iso3").size().to_dict()
    reasons = _read(reasons_path)
    if reasons["iso3"].duplicated().any():
        raise c.BuildError(f"{reasons_path}: duplicate iso3. Stop.")
    by_iso = {r["iso3"]: r for r in reasons.to_dict("records")}
    names = dict(zip(adm0["iso3"], adm0["name"]))
    problems = [f"{i}: has units and a reason" for i in sorted(set(by_iso) & set(counts))]
    problems += [f"{i}: no units and no reason" for i in sorted(set(names) - set(counts) - set(by_iso))]
    problems += [f"{i}: reason for a territory that is not in ADM0" for i in sorted(set(by_iso) - set(names))]
    problems += [f"{i}: unknown adm1_status {r['adm1_status']!r}" for i, r in sorted(by_iso.items())
                 if r["adm1_status"] not in REASON_STATUSES]
    if problems:
        raise c.BuildError(f"adm1_status: {problems}. Stop.")
    rows = []
    for iso3 in sorted(names):
        if iso3 in counts:
            rows.append(dict(iso3=iso3, name_en=names[iso3], adm1_status="units", n_units=int(counts[iso3]),
                             reason_en="", source_en="", source_url="", checked_at=""))
        else:
            r = by_iso[iso3]
            rows.append(dict(iso3=iso3, name_en=names[iso3], adm1_status=r["adm1_status"], n_units=0,
                             **{k: r.get(k, "") for k in ("reason_en", "source_en", "source_url", "checked_at")}))
    return pd.DataFrame(rows, columns=STATUS_COLUMNS)


# --------------------------------------------------------------------------
# unit_changes
# --------------------------------------------------------------------------

def load_previous(prev_dir: Path, level: str) -> gpd.GeoDataFrame:
    path = Path(prev_dir) / "display" / f"{level}.parquet"
    if not path.exists():
        raise c.BuildError(f"previous release: {path} not found (--prev-dir). Stop.")
    return gpd.read_parquet(path)


def _diff_share(before, after) -> float:
    """Area on which the two outlines do not coincide, as a share of the area of the unit in 0.4.0."""
    a, b = c.clean(before), c.clean(after)
    area = c.area_km2(a)
    return c.area_km2(c.clean(shapely.symmetric_difference(a, b))) / area if area else 0.0


def build_unit_changes(prev_adm1: gpd.GeoDataFrame, adm1: gpd.GeoDataFrame, documents_path: Path,
                       overrides_path: Path) -> tuple[pd.DataFrame, list]:
    """The table of changed ADM1 units and, for the hand-off, the units outside TERRITORY_CHANGED_UNITS whose area differs
    by more than TERRITORY_CROSS_CHECK. A change of the unit type alone is not listed (SPEC S5 p.4)."""
    docs = {r["iso3"]: r for r in _read(documents_path).to_dict("records")}
    over = {r["unit_id"]: r for r in _read(overrides_path).to_dict("records")}
    old = prev_adm1.set_index("unit_id")
    new = adm1.set_index("unit_id")
    rows = []

    def row(uid, iso3, change, from_ids="", basis=None, url=None):
        d = docs.get(iso3, {})
        rows.append(dict(unit_id=uid, change=change, from_unit_ids=from_ids,
                         basis_en=d.get("document_en", "") if basis is None else basis,
                         document_url=d.get("document_url", "") if url is None else url,
                         effective_date=d.get("effective_date", ""), area_diff_pct=""))

    old_by_iso = {iso3: g for iso3, g in prev_adm1.groupby("iso3")}
    over_threshold = []
    for uid in sorted(set(new.index) - set(old.index)):
        geom, iso3 = new.at[uid, "geometry"], new.at[uid, "iso3"]
        parents = []
        if iso3 in old_by_iso:
            area = c.area_km2(geom)
            for r in old_by_iso[iso3].itertuples():
                if shapely.intersects(r.geometry, geom):
                    part = c.area_km2(c.clean(shapely.intersection(c.clean(r.geometry), c.clean(geom))))
                    if area and part / area >= FROM_UNIT_MIN_SHARE:
                        parents.append(r.unit_id)
        parents += [u for u in FROM_UNIT_BY_DOCUMENT.get(uid, ()) if u in old.index and u not in parents]
        row(uid, iso3, "added", ";".join(sorted(parents)))
    for uid in sorted(set(old.index) - set(new.index)):
        row(uid, old.at[uid, "iso3"], "removed")
    for uid in sorted(set(old.index) & set(new.index)):
        iso3 = new.at[uid, "iso3"]
        renamed = old.at[uid, "name"] != new.at[uid, "name"]
        new_source = old.at[uid, "source"] != new.at[uid, "source"]
        change = None
        if uid in TERRITORY_CHANGED_UNITS:
            change = "territory_changed"
        elif new_source:
            change = "source_changed"
        share = None
        if change in DIFF_CHANGES:
            share = _diff_share(old.at[uid, "geometry"], new.at[uid, "geometry"])
            if change == "source_changed" and iso3 in FIXED_COUNTRIES and share > TERRITORY_CROSS_CHECK:
                over_threshold.append(dict(unit_id=uid, share=round(share, 4)))
        if change is None and renamed:
            change = "renamed"
        if change == "renamed" and uid in over:
            row(uid, iso3, change, basis="name corrected: " + old.at[uid, "name"] + " -> " + new.at[uid, "name"],
                url=over[uid].get("source", ""))
        elif change == "territory_changed" and uid in TERRITORY_BASIS:
            row(uid, iso3, change, basis=TERRITORY_BASIS[uid][0], url=TERRITORY_BASIS[uid][1])
            rows[-1]["effective_date"] = ""
        elif change == "source_changed":  # the lines changed, not the division: the basis is the source
            row(uid, iso3, change, basis="new source or edition of the lines: " + new.at[uid, "source"],
                url=docs.get(iso3, {}).get("source_url", ""))
            rows[-1]["effective_date"] = ""
        elif change:
            row(uid, iso3, change)
        if share is not None:
            rows[-1]["area_diff_pct"] = f"{100 * share:.1f}"
    return pd.DataFrame(rows, columns=CHANGE_COLUMNS).sort_values("unit_id").reset_index(drop=True), over_threshold


def write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


# --------------------------------------------------------------------------
# checks 14-18 and check 9 against 0.4.0 (SPEC S6)
# --------------------------------------------------------------------------

def check_registry_table(registry: pd.DataFrame, table: pd.DataFrame, expected: dict) -> dict:
    """14: boundary_registry.csv and the country table say the same."""
    registry = registry.fillna("")
    reg = registry[registry["level"] == "ADM1"].set_index("iso3")
    problems = []
    for iso3, rows in table.groupby("iso3"):
        if iso3 not in reg.index:
            problems.append(f"{iso3}: no ADM1 row in the registry")
            continue
        for col in ("unit_type_local", "unit_type_en", "license", "attribution"):
            vals = list(dict.fromkeys(v for v in rows[col] if v))
            have = str(reg.at[iso3, col])
            allowed = [" / ".join(vals)] if col in TYPE_COLUMNS else vals + ["; ".join(vals), " / ".join(vals), "/".join(vals)]
            if vals and have not in allowed:
                problems.append(f"{iso3}: {col}: registry {have[:60]!r}, table {vals}"[:300])
        if int(reg.at[iso3, "expected_units"]) != int(expected[iso3]):
            problems.append(f"{iso3}: expected_units registry {reg.at[iso3, 'expected_units']}, table {expected[iso3]}")
    for iso3, row in reg.iterrows():
        empty = [col for col in ("unit_type_local", "unit_type_en", "level_name_en") if not str(row.get(col, "") or "").strip()]
        if empty:
            problems.append(f"{iso3}: ADM1 row without {empty}")
    adm2 = registry[registry["level"] == "ADM2"].set_index("iso3")
    for iso3 in ADM2_LEVEL_NAMES:
        if iso3 not in adm2.index or not str(adm2.at[iso3, "level_name_en"] if "level_name_en" in adm2.columns else "").strip():
            problems.append(f"{iso3}: ADM2 row without level_name_en")
    return {"passed": not problems, "problems": problems, "n_countries": int(table["iso3"].nunique())}


def check_status(status_path: Path, adm0, adm1) -> dict:
    """15: 242 rows; `units` exactly where there are units; a reason everywhere else."""
    df = _read(status_path)
    counts = adm1.groupby("iso3").size().to_dict()
    problems = []
    if len(df) != len(adm0) or set(df["iso3"]) != set(adm0["iso3"]):
        problems.append(f"{len(df)} rows for {len(adm0)} ADM0 units")
    for r in df.to_dict("records"):
        n = int(counts.get(r["iso3"], 0))
        if int(r["n_units"]) != n:
            problems.append(f"{r['iso3']}: n_units {r['n_units']}, built {n}")
        if (r["adm1_status"] == "units") != (n > 0):
            problems.append(f"{r['iso3']}: status {r['adm1_status']} with {n} units")
        if n == 0 and not (r["reason_en"] and r["adm1_status"] in REASON_STATUSES):
            problems.append(f"{r['iso3']}: no reason")
    return {"passed": not problems, "problems": problems,
            "by_status": df["adm1_status"].value_counts().to_dict()}


def check_composition(names_path: Path, units_path: Path, table: pd.DataFrame, expected: dict) -> dict:
    """16: each source unit is in exactly one group, the number of groups is the expected one.
    (A source unit without a group stops the build itself: bnd_national.py.)"""
    names = _read(names_path)
    built = _read(units_path)
    problems = []
    countries = sorted(set(table.loc[table["unit_source"] == "names", "iso3"]))
    for iso3 in countries:
        rows = names[names["iso3"] == iso3]
        keys = rows[["source_code", "source_name"]].apply(tuple, axis=1)
        for key in sorted(set(keys[keys.duplicated()])):
            ids = sorted(set(rows.loc[keys == key, "unit_id"]))
            if len(ids) > 1:
                problems.append(f"{iso3}: source unit {key} in groups {ids}")
        ids = set(rows["unit_id"])
        have = set(built.loc[built["unit_id"].str.startswith(iso3 + "-1-"), "unit_id"])
        extra = sorted(have - ids)
        if extra:
            problems.append(f"{iso3}: built units not in the names table: {extra}")
        if iso3 != "MDV" and (len(ids) != expected[iso3] or ids != have):
            problems.append(f"{iso3}: groups in table {len(ids)}, built {len(have)}, expected {expected[iso3]}")
    return {"passed": not problems, "problems": problems, "n_countries": len(countries)}


def check_unit_changes(changes_path: Path, prev_adm1, adm1) -> dict:
    """17: the difference between the attribute lists of 0.4.0 and of this release equals unit_changes."""
    df = _read(changes_path)
    old, new = prev_adm1.set_index("unit_id"), adm1.set_index("unit_id")
    listed = dict(zip(df["unit_id"], df["change"]))
    common = sorted(set(old.index) & set(new.index))
    added, removed = set(new.index) - set(old.index), set(old.index) - set(new.index)
    problems = []
    if df["unit_id"].duplicated().any():
        problems.append("duplicate unit_id")
    for kind, want in (("added", added), ("removed", removed)):
        got = {u for u, ch in listed.items() if ch == kind}
        if got != want:
            problems.append(f"{kind}: missing {sorted(want - got)[:10]}, extra {sorted(got - want)[:10]}")
    got = {u for u, ch in listed.items() if ch == "territory_changed"}
    if got != set(TERRITORY_CHANGED_UNITS):
        problems.append(f"territory_changed: missing {sorted(set(TERRITORY_CHANGED_UNITS) - got)}, "
                        f"extra {sorted(got - set(TERRITORY_CHANGED_UNITS))}")
    for uid, change, pct in zip(df["unit_id"], df["change"], df["area_diff_pct"]):
        if (change in DIFF_CHANGES) != bool(pct):
            problems.append(f"{uid}: {change} with area_diff_pct {pct!r}")
    for uid in common:
        differs = [col for col in ("name", "source") if old.at[uid, col] != new.at[uid, col]]
        if differs and uid not in listed:
            problems.append(f"{uid}: {differs} changed, not listed")
        if listed.get(uid) == "renamed" and "name" not in differs:
            problems.append(f"{uid}: listed as renamed, name is the same")
        if listed.get(uid) == "source_changed" and "source" not in differs:
            problems.append(f"{uid}: listed as source_changed, source is the same")
    return {"passed": not problems, "problems": problems, "by_change": df["change"].value_counts().to_dict()}


def check_land_borders(out_dir: Path, adm0, adm1) -> dict:
    """18: a pair has at most one plain and one disputed line, which do not overlap; no line runs along a coast (every line
    lies on the boundary of both its units); every disputed line lies on the edge of a territory of contested_areas."""
    path = out_dir / "display" / f"{LINES_NAME}.parquet"
    if not path.exists():
        return {"passed": False, "problems": [f"{path.name} is missing"], "n_lines": 0}
    lines = gpd.read_parquet(path)
    zone = contested_edges(gpd.read_parquet(out_dir / "display" / "contested_areas.parquet"))
    wide = shapely.buffer(zone, LINE_TOL_DEG, quad_segs=1) if zone is not None else None
    problems = []
    pairs: dict = {}
    for r in lines.itertuples():
        pairs.setdefault((r.level, *sorted((r.unit_a, r.unit_b))), []).append(r)
    for key, rows in pairs.items():
        flags = [bool(r.disputed) for r in rows]
        if len(rows) > 2 or len(set(flags)) != len(flags):
            problems.append(f"{key}: {len(rows)} lines, disputed = {flags}")
        elif len(rows) == 2:
            plain, on = sorted(rows, key=lambda r: bool(r.disputed))
            over = shapely.intersection(plain.geometry, shapely.buffer(on.geometry, 1e-8, quad_segs=1)).length
            if over > MIN_LINE_DEG:
                problems.append(f"{key}: the two lines overlap by {over:.6f} deg")
    bounds = {}
    for level, gdf in (("ADM0", adm0), ("ADM1", adm1)):
        for uid, geom in zip(gdf["unit_id"], gdf.geometry):
            bounds[(level, uid)] = shapely.boundary(geom)
    geod = Geod(ellps="WGS84")
    disputed = []
    for r in lines.itertuples():
        if r.level not in ("ADM0", "ADM1") or r.unit_a == r.unit_b or (r.level == "ADM0") != (r.iso3_a != r.iso3_b):
            problems.append(f"{r.line_id}: wrong pair for level {r.level!r}")
        if r.line_id.endswith(":d") != bool(r.disputed):
            problems.append(f"{r.line_id}: disputed = {r.disputed}")
        for uid in (r.unit_a, r.unit_b):
            bound = bounds.get((r.level, uid))
            if bound is None:
                problems.append(f"{r.line_id}: unit {uid} not in the layer of its level")
                continue
            x0, y0, x1, y1 = r.geometry.bounds
            pad = 10 * LINE_TOL_DEG
            near = shapely.clip_by_rect(bound, x0 - pad, y0 - pad, x1 + pad, y1 + pad)
            off = shapely.difference(r.geometry, shapely.buffer(near, 2 * LINE_TOL_DEG, quad_segs=1)).length
            if off > MIN_LINE_DEG:
                problems.append(f"{r.line_id}: {off:.6f} deg of the line is not on the boundary of {uid}")
        if r.disputed:
            away = [q.length for q in _line_parts(r.geometry if wide is None else shapely.difference(r.geometry, wide))]
            if wide is None or max(away, default=0.0) > MIN_LINE_DEG:
                problems.append(f"{r.line_id}: disputed, but not on the edge of a contested area")
            disputed.append(dict(line_id=r.line_id, km=round(geod.geometry_length(r.geometry) / 1000, 1)))
    return {"passed": not problems, "problems": problems[:50], "n_problems": len(problems), "n_lines": len(lines),
            "n_level0": int((lines["level"] == "ADM0").sum()), "n_level1": int((lines["level"] == "ADM1").sum()),
            "n_disputed": int(lines["disputed"].sum()), "disputed_lines": sorted(disputed, key=lambda x: x["line_id"])}


# a path on this computer: a drive letter that is not the end of a longer word (so not the "s:" of https://)
_DRIVE_PATH = re.compile(r"""(?<![A-Za-z])[A-Za-z]:[\\/][^;"'\n]*""")


def without_local_paths(obj, roots: list):
    """A copy of a report without paths of this computer. `roots`: (folder, prefix) pairs; a path under a folder becomes
    prefix + the path from it, with '/'. A drive path under none of them keeps its last name only, as 'local:<name>'."""
    rules = []
    for folder, prefix in sorted(((str(f), x) for f, x in roots if f is not None), key=lambda v: -len(v[0])):
        parts = [re.escape(q) for q in re.split(r"[\\/]+", folder.rstrip("\\/"))]
        rules.append((re.compile(r"[\\/]+".join(parts) + r"""(?![^\\/;"'\n])[\\/]*([^;"'\n]*)""", re.IGNORECASE), prefix))

    def text(value: str) -> str:
        for rx, prefix in rules:
            value = rx.sub(lambda m, prefix=prefix: prefix + re.sub(r"[\\/]+", "/", m.group(1)), value)
        return _DRIVE_PATH.sub(lambda m: "local:" + re.split(r"[\\/]+", m.group(0).rstrip("\\/"))[-1], value)

    def walk(value):
        if isinstance(value, dict):
            return {walk(k): walk(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [walk(v) for v in value]
        if isinstance(value, Path):
            return text(str(value))
        return text(value) if isinstance(value, str) else value

    return walk(obj)


ATTRIBUTES_040 = ["iso3", "level", "parent_id", "name", "method", "source", "source_vintage", "license",
                  "boundary_vintage", "src_ref", "published"]
TYPE_COLUMNS = ("unit_type_local", "unit_type_en")   # compared apart: with the registry, not with 0.4.0 (SPEC S6)
NOISE_SHRINK_DEG = 2e-7   # a difference that vanishes when shrunk by this much is nowhere wider than 4 cm


def _compare_geometry(a, b) -> tuple[str, float]:
    """("same", 0): equal coordinates. ("noise", km2): differs nowhere by more than twice NOISE_SHRINK_DEG.
    ("differs", km2): anything else. km2 is the area of the symmetric difference."""
    if shapely.equals_exact(shapely.normalize(a), shapely.normalize(b), 0.0):
        return "same", 0.0
    diff = shapely.symmetric_difference(shapely.make_valid(a), shapely.make_valid(b))
    km2 = 0.0 if diff.is_empty else c.area_km2(c._to_polygonal(diff))
    return ("noise" if shapely.buffer(diff, -NOISE_SHRINK_DEG).is_empty else "differs"), km2


def check_previous_040(prev_dir: Path, adm0, adm1, adm2, overrides_path: Path, changes_path: Path,
                       registry: pd.DataFrame, table: pd.DataFrame) -> dict:
    """9: everything of 0.4.0 outside the changed countries is the same; shifts next to them are listed with area. Unit types
    are compared with the registry (SPEC S5 p.8); geometry that differs by less than 4 cm everywhere is listed, not failed."""
    over = {r["unit_id"] for r in _read(overrides_path).to_dict("records")}
    changes = _read(changes_path)
    territory = set(changes.loc[changes["change"] == "territory_changed", "unit_id"])
    changed = set(FIXED_COUNTRIES) | set(REPLACED_SOURCE_COUNTRIES)
    reg = registry[registry["level"] == "ADM1"].set_index("iso3")
    problems, shifts, unpublished, noise = [], [], [], []
    types_changed: dict[str, int] = {}
    for level, gdf in (("adm0", adm0), ("adm1", adm1), ("adm2", adm2)):
        prev = load_previous(prev_dir, level).set_index("unit_id")
        now = gdf.set_index("unit_id")
        neighbours = set()
        if level == "adm1":
            tree = shapely.STRtree(adm0.geometry.values)
            isos = adm0["iso3"].tolist()
            for i, iso3 in enumerate(isos):
                if iso3 in changed:
                    near = tree.query(adm0.geometry.values[i], predicate="dwithin", distance=0.05)
                    neighbours |= {isos[j] for j in near.tolist()} - changed
            # countries whose parts have different types: each unit has one of the pairs, as many units as the parts say
            by_part = {}
            for iso3, rows in table.groupby("iso3"):
                pairs = list(zip(*(rows[col] for col in TYPE_COLUMNS)))
                if len(set(pairs)) > 1:
                    want_n: dict = {}
                    for pair, n in zip(pairs, rows["expected_units"]):
                        want_n[pair] = want_n.get(pair, 0) + int(n)
                    by_part[iso3] = want_n
            for iso3, want_n in sorted(by_part.items()):
                got_n: dict = {}
                for pair in gdf.loc[gdf["iso3"] == iso3, list(TYPE_COLUMNS)].itertuples(index=False, name=None):
                    got_n[pair] = got_n.get(pair, 0) + 1
                if got_n != want_n:
                    problems.append(f"adm1 {iso3}: unit types {got_n}, the parts of the country table give {want_n}"[:300])
            # types of every built unit, new ones included
            for uid, iso3, *have in gdf[["unit_id", "iso3", *TYPE_COLUMNS]].itertuples(index=False):
                if iso3 in OWN_TYPE_COUNTRIES:
                    continue
                have = [str(v) for v in have]
                want = [str(reg.at[iso3, col]) for col in TYPE_COLUMNS] if iso3 in reg.index else None
                if iso3 not in by_part and want != have:
                    problems.append(f"adm1 {uid}: unit type {have} is not the one of the registry {want}"[:200])
                elif uid in prev.index and iso3 not in changed and [str(prev.at[uid, col]) for col in TYPE_COLUMNS] != have:
                    types_changed[iso3] = types_changed.get(iso3, 0) + 1
        for uid in sorted(prev.index):
            iso3 = prev.at[uid, "iso3"]
            free = level == "adm1" and iso3 in changed
            if uid not in now.index:
                if not free:
                    problems.append(f"{level} {uid}: gone")
                continue
            own_types = level != "adm1" or iso3 in OWN_TYPE_COUNTRIES   # as in 0.4.0
            for col in ATTRIBUTES_040 + (list(TYPE_COLUMNS) if own_types else []):
                if col not in prev.columns or str(prev.at[uid, col]) == str(now.at[uid, col]):
                    continue
                if col == "published" and level == "adm1":
                    unpublished.append(uid)
                elif uid in over and col == "name":
                    continue
                elif not free:
                    problems.append(f"{level} {uid}: {col} {str(prev.at[uid, col])[:50]!r} -> {str(now.at[uid, col])[:50]!r}")
            # in LBN, IRQ and DNK the units that did not change keep their geometry (SPEC S6)
            if free and not (iso3 in ("LBN", "IRQ", "DNK") and uid not in territory):
                continue
            state, km2 = _compare_geometry(prev.at[uid, "geometry"], now.at[uid, "geometry"])
            if state == "noise":
                noise.append(dict(level=level, unit_id=uid, km2=round(km2, 6)))
            elif state == "differs":
                if level == "adm1" and (iso3 in neighbours or free):
                    shifts.append(dict(unit_id=uid, km2=round(km2, 4)))
                else:
                    problems.append(f"{level} {uid}: geometry differs by {km2:.6f} km2")
    return {"passed": not problems, "problems": problems[:100], "n_problems": len(problems),
            "shifts_next_to_changed_countries": shifts, "numerical_noise": noise, "published_changed": unpublished,
            "types_changed_vs_040": {"countries": len(types_changed), "units": sum(types_changed.values())}}
