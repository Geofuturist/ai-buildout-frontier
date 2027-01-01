#!/usr/bin/env python3
"""
validate_boundaries.py -- SPEC_BND_boundaries_v0_1.md S5 checks plus the v0.2.0 checks 7-10
(SPEC_BND_boundaries_v0_2_0.md S2.1 p.6, S2.3, S2.5, S2.6), run against the *output* files only
(not against build_boundaries.py's in-memory state).

v0.2.0 additions:
  check 7  land coverage: NE admin-1 land not covered by ADM0 (stop >= 100 km2, report >= 1 km2)
  check 8  P8 nested units (stop at >= 5 in a country; table in the report)
  check 9  reconciliation with v0.1.0 unit_hashes.csv (--prev-hashes; skipped with a note if not given)
  check 10 contested_areas layer
  check 11 codes and names against Unicode CLDR release-48-2 (S2.4a)
  check 12 ADM0 transfers (Crimea, Sevastopol -> RUS, S2.9) and acceptance points
  report   per-unit clipping losses of the plan ADM1 (read from build_log.json)

Run (from repo root, after build_boundaries.py):
    # first run -- also generates the ADM0 hole whitelist proposal for V to review in QGIS:
    python scripts\\boundaries\\validate_boundaries.py --out-dir "D:\\GISData\\Boundaries\\out\\abf-boundaries-v0.2.0" --sources-dir "D:\\GISData\\Boundaries\\sources" --init-whitelist
    # after V has reviewed boundaries/holes_whitelist.geojson and it is committed:
    python scripts\\boundaries\\validate_boundaries.py --out-dir "D:\\GISData\\Boundaries\\out\\abf-boundaries-v0.2.0" --sources-dir "D:\\GISData\\Boundaries\\sources" --prev-hashes "D:\\GISData\\Boundaries\\out\\abf-boundaries-v0.1.0\\unit_hashes.csv"

v0.4.0 additions (SPEC_BND_boundaries_v0_4_0.md r3): national table _v040; check 3 for the countries of 0.4.0 subtracts all earlier
  ADM1 and the disputed holes; check 9 with --prev-release v0.3.0; check 13 also ties every unit to adm1_names_v040.csv; report only:
  coverage_v050.csv and neighbour_losses_v050.csv.

v0.5.0 additions (SPEC_BND_v0_5_0.md r5 S6): national table _v050, names adm1_names_v050.csv; check 9 with --prev-release v0.4.0
  (default) and --prev-dir; checks 14-18 (bnd_release.py): registry = table, adm1_status, composition, unit_changes, land borders.

v0.3.0 additions (SPEC_BND_boundaries_v0_3_0.md r4 S4):
  check 3  also for every national ADM1 country of boundaries/national_sources_v040.csv present in the output: encroachment on the
           neighbours and land gap along the land border (corridor), tolerance 0.05 km2 per country (rounded countries: see below)
  check 9  with --prev-release v0.2.0: all units of v0.2.0 identical (geometry and attributes), new rows = exactly the national ADM1 units
  check 13 national ADM1 (count = G3 = registry, ids, parent, validity, analysis files, coordinate decimals of rounded countries
           (IDN: 4), ISO 3166-2 / CLDR names, SHA-256 of the input files in meta.json, Svalbard in the Norway analysis file)
  Countries with coord_decimals (IDN) are rounded after conforming, so slivers of about the grid size appear along their land
  borders with unrounded neighbours; --rounded-pair-tol-km2 / --rounded-country-tol-km2 set the tolerance for them (default: the
  strict 0.05 km2 -- relaxing it is a decision of [ARCH7], see CODE_BND_to_ARCH7_v030.md).

Writes validation_report.json and validation_report.md into --out-dir.
Exit code 1 if any of checks 1-5 or 7-12 fails; check 6 is report-only and never fails the run.

--init-whitelist additionally writes boundaries/holes_whitelist.geojson (repo, not
committed by this script -- SPEC S5: it goes into git only after V has answered) and
display/adm0_disputed_unassigned.parquet + .geojson.gz (kind == disputed_unassigned
holes only, with a `pov` column) into --out-dir.

--write-disputed-layer writes only the two display/adm0_disputed_unassigned.* files, taking the
rows from the committed boundaries/holes_whitelist.geojson (nothing is recomputed, the whitelist
is not touched). This is the normal way to complete a release; check 2 then confirms that the
whitelist still matches the ADM0 of the build.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bnd_common as c  # noqa: E402
import bnd_national as bn  # noqa: E402
import bnd_plan as bp
import bnd_release as br  # noqa: E402


def log(msg: str) -> None:
    print(f"[validate] {msg}", flush=True)


# --------------------------------------------------------------------------
# Reference table for the ADM0 hole whitelist (SPEC S5), used to label holes
# found by --init-whitelist. Matched by centroid proximity / bounding range --
# the actual geometry always comes from this run's own ADM0 union, never from
# this table; the table only supplies label/kind for V's QGIS review.
# --------------------------------------------------------------------------

_SINGLETON_HOLES = [
    # (expected_area_km2, lon, lat, label, kind)
    (397056, 50.8, 41.6, "Caspian Sea", "sea"),
    (10876, 28.4, 9.7, "Abyei", "disputed_unassigned"),
    (2088, 77.3, 35.4, "Siachen Glacier", "disputed_unassigned"),
    (1409, -73.3, -49.5, "Southern Patagonian Ice Field", "disputed_unassigned"),
    (268, -56.0, -31.0, "Rincón de Artigas", "disputed_unassigned"),
]
# Group references: a bounding box + a descending-area-ordered label list. Any hole
# whose centroid falls in the box is assigned to this group; within a group, holes
# are matched to labels by descending area, matching the reference table's own order.
_GROUP_HOLES = [
    dict(lon=(35.1, 35.8), lat=(4.5, 4.9), kind="disputed_unassigned",
         label="Ilemi Triangle", ref_areas=[3352, 49, 17]),
    dict(lon=(33.5, 35.5), lat=(21.6, 23.0), kind="sliver",
         label="Bir Tawil / Halaib slivers", ref_areas=[10.8, 8.4, 3.8, 0.6]),
]


def classify_holes(holes: list) -> list[dict]:
    """holes: list of (geometry, area_km2, lon, lat). Returns a row per hole with
    label/kind, either matched against the SPEC S5 reference table or flagged
    UNKNOWN for V to classify by hand in QGIS."""
    remaining = list(holes)
    rows = []

    # 1) singletons -- nearest centroid within a generous 3-degree tolerance
    for exp_area, exp_lon, exp_lat, label, kind in _SINGLETON_HOLES:
        best = None
        best_d = None
        for h in remaining:
            geom, area_km2, lon, lat = h
            d = ((lon - exp_lon) ** 2 + (lat - exp_lat) ** 2) ** 0.5
            if d < 3.0 and (best_d is None or d < best_d):
                best, best_d = h, d
        if best is not None:
            geom, area_km2, lon, lat = best
            rows.append(dict(area_km2=round(area_km2, 2), lon=round(lon, 2), lat=round(lat, 2),
                              label=label, kind=kind, geometry=geom))
            remaining.remove(best)

    # 2) groups -- match by bounding box, then pair by descending area
    for grp in _GROUP_HOLES:
        # h = (geom, area_km2, lon, lat) -> lon is h[2], lat is h[3]
        in_box = [h for h in remaining if grp["lon"][0] <= h[2] <= grp["lon"][1] and grp["lat"][0] <= h[3] <= grp["lat"][1]]
        in_box.sort(key=lambda h: -h[1])
        for h, ref_area in zip(in_box, grp["ref_areas"]):
            geom, area_km2, lon, lat = h
            rows.append(dict(area_km2=round(area_km2, 2), lon=round(lon, 2), lat=round(lat, 2),
                              label=grp["label"], kind=grp["kind"], geometry=geom))
            remaining.remove(h)

    # 3) anything left is unmatched -- surface it, do not guess
    for geom, area_km2, lon, lat in remaining:
        rows.append(dict(area_km2=round(area_km2, 2), lon=round(lon, 2), lat=round(lat, 2),
                          label="UNKNOWN -- review in QGIS", kind="sliver", geometry=geom))
    return rows


def find_adm0_holes(adm0: gpd.GeoDataFrame) -> list[dict]:
    union = c.union_clean(adm0.geometry.values)
    parts = c.explode_parts(union)
    holes_geoms = []
    for part in parts:
        for ring in part.interiors:
            holes_geoms.append(shapely.Polygon(ring))
    holes = []
    for g in holes_geoms:
        area = c.area_km2(g)
        if area < 1e-4:
            continue
        centroid = g.centroid
        holes.append((g, area, centroid.x, centroid.y))
    return classify_holes(holes)


# --------------------------------------------------------------------------
# Check 1 -- overlaps
# --------------------------------------------------------------------------

def load_overlap_whitelist(path: Path) -> list[dict]:
    """boundaries/overlap_whitelist.csv (ARCH7 D3): unit_a, unit_b, area_km2, place, reason -- pairs of units whose national files
    claim the same water or islands (Itu Aba, Thitu...). A pair is skipped by check 1 while its overlap stays within the listed area."""
    if path is None or not Path(path).exists():
        return []
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    need = ["unit_a", "unit_b", "area_km2", "place", "reason"]
    miss = [k for k in need if k not in df.columns]
    if miss:
        raise c.BuildError(f"{path}: columns missing: {miss}")
    return [dict(unit_a=r.unit_a.strip(), unit_b=r.unit_b.strip(), area_km2=float(r.area_km2), place=r.place, reason=r.reason)
            for r in df.itertuples() if r.unit_a.strip()]


# Areas are computed in an equal-area projection from the vertices only. Where two units share a border drawn with long edges on one
# side and extra vertices on the other, the projected chords differ and show an 'overlap' of zero width in longitude/latitude. Before a
# pair fails, it is measured again with vertices added every DENSIFY_DEG degrees along the edges of the intersection.
DENSIFY_DEG = 0.001


def densified_area_km2(geom) -> float:
    return c.area_km2(shapely.segmentize(geom, DENSIFY_DEG))


def check_overlaps(adm0, adm1, adm2, registry=None, rounded=frozenset(), rounded_pair_tol: float = bn.IDN_NEIGHBOUR_PAIR_TOL_KM2,
                   rounded_neighbours=None, whitelist=None) -> dict:
    """Check 1. All pairs > OVERLAP_TOL_KM2 (0.01) are listed in the report. A pair fails the check unless
      * it is a pair of units from DIFFERENT countries where at least one country is national_conformed (USA, NOR, v0.3.0 countries):
        tolerance CONFORM_RESIDUAL_TOL_KM2 (0.05) -- ARCH6 decision 17.10.2026; or
      * (ARCH7 D1) it is a pair of a rounded country (IDN) with one of its neighbours (MYS, PNG, TLS): tolerance `rounded_pair_tol`
        (1.0): the neighbours are published at full precision, IDN with 4 decimals; or
      * its area, measured again with densified edges (DENSIFY_DEG), is within the tolerance of the pair (projection artefact of long
        edges; v0.4.0) -- listed under accepted_long_edge_artefact with both numbers; or
      * (ARCH7 D3) it is listed in boundaries/overlap_whitelist.csv and its overlap does not exceed the listed area (x1.5 + 0.05 km2: the display is simplified): both
        national files claim the same sea or islands, the claims are shown as they are.
    Inside a country (IDN-IDN too) and between NE-based countries the tolerance stays 0.01."""
    nc = set()
    if registry is not None:
        nc = set(registry.loc[registry["method"] == "national_conformed", "iso3"])
    rounded_neighbours = rounded_neighbours or {}
    wl = {frozenset((w["unit_a"], w["unit_b"])): w for w in (whitelist or [])}
    wl_used = set()
    result = {}
    for name, gdf in [("ADM0", adm0), ("ADM1", adm1), ("ADM2", adm2)]:
        iso = dict(zip(gdf["unit_id"], gdf["iso3"]))
        overlaps = c.pairwise_overlaps(gdf, tol_km2=c.OVERLAP_TOL_KM2)
        failing, relaxed, relaxed_idn, whitelisted, long_edge = [], [], [], [], []
        geom = dict(zip(gdf["unit_id"], gdf.geometry))
        for o in overlaps:
            ia, ib = iso[o["unit_a"]], iso[o["unit_b"]]
            key = frozenset((o["unit_a"], o["unit_b"]))
            w = wl.get(key)
            if w is not None and o["overlap_km2"] <= w["area_km2"] * 1.5 + 0.05:
                wl_used.add(key)
                whitelisted.append(dict(o, place=w["place"], reason=w["reason"], listed_km2=w["area_km2"]))
                continue
            idn_pair = ia != ib and ((ia in rounded and ib in rounded_neighbours.get(ia, ())) or (ib in rounded and ia in rounded_neighbours.get(ib, ())))
            if idn_pair and o["overlap_km2"] <= rounded_pair_tol:
                relaxed_idn.append(o)
                continue
            ok = (ia != ib) and (ia in nc or ib in nc) and o["overlap_km2"] <= c.CONFORM_RESIDUAL_TOL_KM2
            if ok:
                relaxed.append(o)
                continue
            tol = c.CONFORM_RESIDUAL_TOL_KM2 if (ia != ib) and (ia in nc or ib in nc) else c.OVERLAP_TOL_KM2
            km2 = densified_area_km2(shapely.intersection(geom[o["unit_a"]], geom[o["unit_b"]]))
            if km2 <= tol:
                long_edge.append(dict(o, densified_km2=round(km2, 6)))
                continue
            failing.append(dict(o, densified_km2=round(km2, 6)))
        result[name] = {"n_pairs_above_0_01": len(overlaps), "n_failing": len(failing),
                        "n_accepted_relaxed_tol_0_05": len(relaxed), "n_accepted_rounded_country_with_neighbour": len(relaxed_idn),
                        "n_whitelisted_claims": len(whitelisted), "n_accepted_long_edge_artefact": len(long_edge),
                        "accepted_long_edge_artefact": long_edge[:50],
                        "failing": failing[:50], "accepted_relaxed": relaxed[:50], "accepted_rounded_with_neighbour": relaxed_idn[:50],
                        "whitelisted_claims": whitelisted[:50]}
    stale = [dict(unit_a=w["unit_a"], unit_b=w["unit_b"], place=w["place"]) for k, w in wl.items() if k not in wl_used]
    passed = all(v["n_failing"] == 0 for v in result.values())
    return {"passed": passed, "tolerances_km2": {"default": c.OVERLAP_TOL_KM2,
            "different_countries_one_national_conformed": c.CONFORM_RESIDUAL_TOL_KM2,
            "rounded_country_pair_with_neighbour": rounded_pair_tol if rounded else None, "rounded_countries": sorted(rounded),
            "rounded_country_neighbours": {k: sorted(v) for k, v in rounded_neighbours.items()}},
            "whitelist_entries": len(wl), "whitelist_not_matched_in_this_build": stale,
            "detail": result}


# --------------------------------------------------------------------------
# Check 2 -- ADM0 holes vs whitelist
# --------------------------------------------------------------------------

def check_holes(adm0: gpd.GeoDataFrame, whitelist_path: Path) -> dict:
    current = find_adm0_holes(adm0)
    if not whitelist_path.exists():
        return {"passed": False, "reason": f"{whitelist_path} does not exist -- run with --init-whitelist first, "
                                            "have V review it in QGIS, and commit it.",
                "current_holes": [{k: v for k, v in h.items() if k != "geometry"} for h in current]}
    wl = gpd.read_file(whitelist_path)
    unmatched_current = []
    for h in current:
        g = h["geometry"]
        best = None
        for _, wrow in wl.iterrows():
            sd_area = c.area_km2(shapely.symmetric_difference(g, wrow.geometry))
            if sd_area <= c.HOLE_WHITELIST_TOL_KM2:
                best = wrow
                break
        if best is None:
            unmatched_current.append({k: v for k, v in h.items() if k != "geometry"})
    passed = len(unmatched_current) == 0
    return {"passed": passed, "n_current_holes": len(current), "n_whitelisted": len(wl),
            "unmatched_current_holes": unmatched_current}


# --------------------------------------------------------------------------
# Check 3 -- USA/Norway conforming residuals, re-measured independently from output
# --------------------------------------------------------------------------

def check_conform_residual(adm0: gpd.GeoDataFrame, adm2: gpd.GeoDataFrame, lakes_union, iso3: str, neighbour_iso3: list[str]) -> dict:
    units = adm2[adm2["iso3"] == iso3]
    country_poly = adm0.loc[adm0["unit_id"] == iso3, "geometry"].iloc[0]
    neighbours = c.union_clean(adm0.loc[adm0["unit_id"].isin(neighbour_iso3), "geometry"])

    units_union = c.union_clean(units.geometry.values)
    encroach = c.area_km2(shapely.intersection(units_union, neighbours))

    parts = c.find_gap_parts(country_poly, units_union)
    _water, land, _coast = c.classify_gap_parts(parts, neighbours, lakes_union)
    land_km2 = sum(c.area_km2(p) for p in land)

    passed = encroach <= c.CONFORM_RESIDUAL_TOL_KM2 and land_km2 <= c.CONFORM_RESIDUAL_TOL_KM2
    return {"passed": passed, "encroachment_km2": round(encroach, 4), "land_gap_km2": round(land_km2, 4),
            "tolerance_km2": c.CONFORM_RESIDUAL_TOL_KM2, "n_land_fragments": len(land)}


def wave040_isos(table: pd.DataFrame) -> set:
    """The countries of the newer waves (0.4.0 and 0.5.0): built after the others, subtract their ADM1."""
    return set(table.loc[table["added_in"].isin(bn.NEW_WAVES), "iso3"])


def masks_for(adm0_geom: dict, adm1, table: pd.DataFrame, iso3: str, holes):
    """-> (rows, neighbours, ADM0 of the neighbours, mask, ADM1 subtracted). A country of 0.3.0 subtracts the ADM1 that is not in the
    table (v0.2.0); a country of a newer wave subtracts every ADM1 that is not of its own wave or a later one, and the disputed holes
    (SPEC v0.4.0 S3 p.6)."""
    rows = table[table["iso3"] == iso3]
    wave = bn.new_wave(rows)
    if wave:
        later = set(table.loc[table["added_in"].isin(bn.NEW_WAVES[bn.wave_rank(rows) - 1:]), "iso3"])
    else:
        later = set(table["iso3"])
    published = adm1[~adm1["iso3"].isin(later)]
    nb = [x for x in rows["neighbors"].iloc[0].split(";") if x]
    nb_adm0, mask = bn.neighbour_masks(adm0_geom, published, nb, adm0_geom[iso3], holes if wave else None)
    return rows, nb, nb_adm0, mask, published


def check_national_conform(adm0, adm1, lakes_union, table: pd.DataFrame, rounded_country_tol: float, log=print, holes=None) -> dict:
    """Check 3 for the national ADM1 countries: encroachment on the neighbours (their ADM0 AND their published ADM1, ARCH7 D2)
    and land gap in the border corridor, re-measured from the output (bn.measure_residuals). Rounded countries (IDN): ARCH7 D1,
    tolerance `rounded_country_tol` (5.0)."""
    out, present = {}, set(adm1["iso3"])
    # The build holds ADM0 on the precision grid; a parquet round trip keeps the coordinates but drops the grid, and the corridor
    # built from such geometry differs along its edge (false slivers on unfilled coast). Restore the grid without moving a vertex.
    adm0_geom = {k: shapely.set_precision(g, c.PRECISION_GRID, mode="pointwise") for k, g in zip(adm0["unit_id"], adm0.geometry)}
    for iso3 in table["iso3"].drop_duplicates():
        if iso3 not in present:
            continue
        units = adm1[adm1["iso3"] == iso3]
        rows, nb, nb_adm0, mask, published = masks_for(adm0_geom, adm1, table, iso3, holes)
        log(f"  national check 3: {iso3} ...")
        res = bn.measure_residuals(units.geometry.values, adm0_geom[iso3], nb_adm0 if nb else None, lakes_union, mask=mask if nb else None)
        rounded = bool(rows["coord_decimals"].iloc[0])
        tol = rounded_country_tol if rounded else c.CONFORM_RESIDUAL_TOL_KM2
        res.update(tolerance_km2=tol, rounded_country=rounded, published_adm1_of_neighbours=sorted(set(published["iso3"]) & set(nb)),
                   passed=res["encroachment_km2"] <= tol and res["land_gap_km2"] <= tol)
        out[iso3] = res
    return {"passed": all(v["passed"] for v in out.values()), "countries": out}


# SPEC v0.4.0 S4: report-only thresholds
COVERAGE_WARN_SHARE = 0.01
COVERAGE_PIECE_KM2 = 500.0
NEIGHBOUR_LOSS_WARN = 0.10


def coverage_report_v040(out_dir: Path, adm0, adm1, lakes_union, table: pd.DataFrame, holes, log=print) -> dict:
    """SPEC v0.4.0 S4 (report only, nothing fails): for every country of 0.4.0 the share of its ADM0 that is in no first-level unit,
    split into water (>= 50 % in ne_10m_lakes), coast (touches the ADM0 outline away from every neighbour) and other, with the pieces
    above 500 km2; and the units that lose more than 10 % of their source area into the neighbours."""
    rep_path = out_dir / bn.REPORT_NAME
    files = json.loads(rep_path.read_text(encoding="utf-8")).get("analysis_files", {}) if rep_path.exists() else {}
    adm0_geom = dict(zip(adm0["unit_id"], adm0.geometry))
    present = set(adm1["iso3"])
    shapely.prepare(lakes_union)
    countries, losses = [], []
    for iso3 in sorted(wave040_isos(table) & present):
        rows, nb, nb_adm0, mask, _ = masks_for(adm0_geom, adm1, table, iso3, holes)
        A = adm0_geom[iso3]
        free = c.clean(shapely.difference(A, c.union_clean(adm1.loc[adm1["iso3"] == iso3].geometry.values)))
        if not mask.is_empty and not free.is_empty:
            free = c.clean(shapely.difference(free, mask))
        sea_edge = A.boundary
        if not nb_adm0.is_empty:
            window = shapely.box(*A.bounds).buffer(0.05)
            sea_edge = shapely.difference(sea_edge, shapely.buffer(shapely.intersection(nb_adm0, window), 1e-5, quad_segs=1))
        shapely.prepare(sea_edge)
        km = {"water": 0.0, "coast": 0.0, "other": 0.0}
        big = []
        for q in c.explode_parts(free):
            k = c.area_km2(q)
            if k <= 0:
                continue
            if q.area > 0 and shapely.intersects(lakes_union, q) and shapely.intersection(q, lakes_union).area / q.area >= c.WATER_GAP_FRACTION:
                cls = "water"
            elif shapely.dwithin(sea_edge, q, 1e-5):
                cls = "coast"
            else:
                cls = "other"
            km[cls] += k
            if k > COVERAGE_PIECE_KM2:
                pt = q.representative_point()
                big.append(dict(km2=round(k, 1), lon=round(pt.x, 2), lat=round(pt.y, 2), cls=cls))
        total = sum(km.values())
        share = total / c.area_km2(A)
        countries.append(dict(iso3=iso3, adm0_km2=round(c.area_km2(A), 1), no_adm1_km2=round(total, 1), no_adm1_pct=round(100 * share, 2),
                              water_km2=round(km["water"], 1), coast_km2=round(km["coast"], 1), other_km2=round(km["other"], 1),
                              warning="yes" if share > COVERAGE_WARN_SHARE else "",
                              pieces_over_500_km2="; ".join(f"{x['km2']} km2 {x['cls']} @ {x['lon']},{x['lat']}"
                                                            for x in sorted(big, key=lambda x: -x["km2"]))))
        aname = files.get(iso3)
        if aname and (out_dir / "analysis" / aname).exists() and not mask.is_empty:
            a = gpd.read_parquet(out_dir / "analysis" / aname)
            shapely.prepare(mask)
            for u in a.itertuples():
                if not shapely.intersects(mask, u.geometry):
                    continue
                k, ku = c.area_km2(c.clean(shapely.intersection(c.clean(u.geometry), mask))), c.area_km2(u.geometry)
                if ku and k / ku > NEIGHBOUR_LOSS_WARN:
                    name = adm1.loc[adm1["unit_id"] == u.unit_id, "name"]
                    losses.append(dict(iso3=iso3, unit_id=u.unit_id, name=name.iloc[0] if len(name) else "",
                                       source_km2=round(ku, 1), into_neighbours_km2=round(k, 1), pct=round(100 * k / ku, 1)))
        log(f"  coverage {iso3}: {countries[-1]['no_adm1_pct']} % of ADM0 in no unit")
    if countries:
        pd.DataFrame(countries).to_csv(out_dir / "coverage_v050.csv", index=False, encoding="utf-8-sig")
        pd.DataFrame(losses, columns=["iso3", "unit_id", "name", "source_km2", "into_neighbours_km2", "pct"]).to_csv(
            out_dir / "neighbour_losses_v050.csv", index=False, encoding="utf-8-sig")
    return {"n_countries": len(countries), "warnings_over_1_pct": [x for x in countries if x["warning"]],
            "countries": countries, "units_losing_over_10_pct_into_neighbours": losses}


# --------------------------------------------------------------------------
# Check 4 -- nesting
# --------------------------------------------------------------------------

def check_nesting(adm0, adm1, adm2, registry: pd.DataFrame) -> dict:
    result = {}

    # ADM2 in its own ADM1 -- always, for every country that has ADM2
    for iso3 in adm2["iso3"].unique():
        children = adm2[adm2["iso3"] == iso3]
        parents = adm1[adm1["iso3"] == iso3].set_index("unit_id")["geometry"]
        bad = []
        for row in children.itertuples():
            parent_geom = parents.get(row.parent_id)
            if parent_geom is None:
                bad.append((row.unit_id, "parent_id not found in ADM1"))
                continue
            frac = c.nesting_fraction(row.geometry, parent_geom)
            if frac < c.NESTING_MIN_FRACTION:
                bad.append((row.unit_id, round(frac, 5)))
        result[f"{iso3}_ADM2_in_ADM1"] = {"passed": len(bad) == 0, "n_checked": len(children), "bad": bad[:50]}

    # ADM1 in ADM0 -- only for ne_dissolve/ne_as_is countries (France, Britain).
    # national_conformed countries (USA, Norway) are exempt per ADR v6 S5.10 p.4 --
    # their own coastline can legitimately extend beyond the NE ADM0 contour into the
    # sea; they are checked instead via check 3 (conform residual).
    exempt = set()
    if registry is not None:
        exempt = set(registry.loc[registry["method"] == "national_conformed", "iso3"])
    for iso3 in adm1["iso3"].unique():
        if iso3 in exempt:
            continue
        children = adm1[adm1["iso3"] == iso3]
        parent_geom = adm0.loc[adm0["unit_id"] == iso3, "geometry"]
        if len(parent_geom) == 0:
            continue
        parent_geom = parent_geom.iloc[0]
        bad = []
        for row in children.itertuples():
            frac = c.nesting_fraction(row.geometry, parent_geom)
            if frac < c.NESTING_MIN_FRACTION:
                bad.append((row.unit_id, round(frac, 5)))
        result[f"{iso3}_ADM1_in_ADM0"] = {"passed": len(bad) == 0, "n_checked": len(children), "bad": bad}

    passed = all(v["passed"] for v in result.values())
    return {"passed": passed, "detail": result}


# --------------------------------------------------------------------------
# Check 5 -- unit counts, unit_id uniqueness, parent_id present
# --------------------------------------------------------------------------

def check_counts(adm0, adm1, adm2, registry: pd.DataFrame) -> dict:
    problems = []

    for name, gdf in [("ADM0", adm0), ("ADM1", adm1), ("ADM2", adm2)]:
        dupes = gdf["unit_id"][gdf["unit_id"].duplicated()].tolist()
        if dupes:
            problems.append(f"{name}: duplicate unit_id: {dupes}")
        if name != "ADM0":
            missing_parent = gdf[gdf["parent_id"].isna() | (gdf["parent_id"] == "")]
            if len(missing_parent):
                problems.append(f"{name}: {len(missing_parent)} row(s) missing parent_id: "
                                 f"{missing_parent['unit_id'].tolist()[:20]}")

    if len(adm0) != c.ADM0_EXPECTED_UNITS:
        problems.append(f"ADM0 count = {len(adm0)}, expected {c.ADM0_EXPECTED_UNITS}")

    if registry is not None:
        for _, row in registry.iterrows():
            gdf = adm1 if row["level"] == "ADM1" else adm2
            n = int((gdf["iso3"] == row["iso3"]).sum())
            expected = int(row["expected_units"])
            if n != expected:
                problems.append(f"{row['iso3']} {row['level']}: {n} units, expected {expected} (boundary_registry.csv)")

    return {"passed": len(problems) == 0, "problems": problems}


# --------------------------------------------------------------------------
# Check 6 -- report only: US county centroid in same-code NE county (except CT)
# --------------------------------------------------------------------------

def check_county_centroids(usa_analysis_adm2: gpd.GeoDataFrame, ne_adm2_counties: gpd.GeoDataFrame) -> dict:
    ne = c.to_wgs84(ne_adm2_counties)
    # Natural Earth's US county layer keys on FIPS, prefixed "US" + 5-digit code
    # (e.g. "US53073"), not the bare GEOID -- confirmed empirically on the actual file.
    if "FIPS" not in ne.columns:
        return {"note": "ne_10m_admin_2_counties has no FIPS column -- skipped.", "mismatches": []}
    ne_us = ne[ne["FIPS"].astype(str).str.match(r"^US\d{5}$")].reset_index(drop=True)
    tree = shapely.STRtree(ne_us.geometry.values)
    fips_values = ne_us["FIPS"].astype(str).values

    mismatches = []
    checked = 0
    for row in usa_analysis_adm2.itertuples():
        geoid = row.unit_id.replace("USA-2-", "")
        if geoid[:2] == "09":  # Connecticut -- known exception (SPEC S5 check 6)
            continue
        checked += 1
        centroid = row.geometry.centroid
        cand = tree.query(centroid, predicate="intersects")
        matched = any(fips_values[i] == "US" + geoid for i in cand)
        if not matched:
            mismatches.append(row.unit_id)
    return {"n_checked": checked, "n_mismatches": len(mismatches), "mismatches": mismatches[:100]}


# --------------------------------------------------------------------------
# v0.2.0 checks 7-10
# --------------------------------------------------------------------------

def check_land_coverage(ne_adm1_path: Path, adm0, whitelist_path: Path) -> dict:
    return bp.land_coverage(gpd.read_file(ne_adm1_path), adm0, whitelist_path)


def check_nested_units(adm1) -> dict:
    return bp.check_nested(bp.find_nested_units(adm1))


def check_reconciliation(prev_hashes: Path | None, out_dir: Path, boundaries_dir: Path) -> dict:
    if prev_hashes is None or not Path(prev_hashes).exists():
        return {"passed": True, "skipped": True, "note": "no --prev-hashes given: reconciliation with the previous release not run"}
    plan = bp.load_plan(boundaries_dir / "adm1_plan.csv")
    ov_path = boundaries_dir / "name_overrides.csv"
    ov_ids = set(pd.read_csv(ov_path, dtype=str)["unit_id"]) if ov_path.exists() else set()
    patches = pd.read_csv(boundaries_dir / "adm0_patches.csv", dtype=str, keep_default_na=False)
    changed = set(patches["iso3"])
    if "from_iso3" in patches.columns:  # S2.9 p.6: GEO, RUS, UKR -- the country that gains and the country that loses
        changed |= {x for x in patches["from_iso3"] if x}
    res = bp.reconcile_with_previous(Path(prev_hashes), out_dir / "unit_hashes.csv",
                                     expected_geom_changed=changed, name_override_ids=ov_ids,
                                     plan_iso3=set(plan["iso3"]))
    # new rows: exactly the planned ADM1 units, all with parent_id in the plan countries
    new = pd.read_csv(out_dir / "unit_hashes.csv", dtype=str)
    prev = pd.read_csv(prev_hashes, dtype=str)
    added = set(new["unit_id"]) - set(prev["unit_id"])
    if added != set(plan["unit_id"]):
        res["problems"].append(f"added unit_id differ from the plan: {len(added ^ set(plan['unit_id']))} differences")
        res["passed"] = False
    res["n_added_expected_plan"] = len(plan)
    res["n_plan_countries"] = int(plan["iso3"].nunique())
    res["passed"] = res["passed"] and not res["problems"]
    return res


def check_contested(out_dir: Path, boundaries_dir: Path, adm0, adm1) -> dict:
    layer = gpd.read_parquet(out_dir / "display" / "contested_areas.parquet")
    csv_path = boundaries_dir / "contested_areas.csv"
    problems = []
    n_csv = 0
    if csv_path.exists():
        df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
        n_csv = len(df)
        frame = dict(zip(adm0["unit_id"], adm0.geometry))
        frame.update(dict(zip(adm1["unit_id"], adm1.geometry)))
        adm0_ids = set(adm0["unit_id"])
        extent = df["extent"].str.strip() if "extent" in df.columns else pd.Series([""] * len(df), index=df.index)
        whole = sorted(df.loc[extent == "whole", "area_id"])
        if sorted(layer["area_id"]) != whole:
            problems.append(f"layer has {sorted(layer['area_id'])}, rows with extent = whole: {whole}")
        in_whole: dict = {}
        for r, ext in zip(df.itertuples(), extent):
            if ext not in ("whole", "part"):
                problems.append(f"{r.area_id}: extent {ext!r}")
            ids = [x.strip() for x in r.frame_unit_ids.split(";") if x.strip()]
            absent = [x for x in ids if x not in frame]
            if absent or not ids:
                problems.append(f"{r.area_id}: frame_unit_ids not found: {absent}")
                continue
            for fld in ("controlled_by", "claimed_by"):
                bad = [x for x in getattr(r, fld).split(";") if x.strip() and x.strip() not in adm0_ids]
                if bad or (fld == "claimed_by" and not getattr(r, fld).strip()):
                    problems.append(f"{r.area_id}: {fld} not ADM0 unit(s): {bad or 'empty'}")
            for fld in ("name", "label"):
                if not getattr(r, fld).isascii():
                    problems.append(f"{r.area_id}: {fld} is not English/ASCII (G7)")
            if ext != "whole":
                continue
            for x in ids:
                if x in in_whole:
                    problems.append(f"{r.area_id}: {x} is already in {in_whole[x]}")
                in_whole[x] = r.area_id
            got = layer.loc[layer["area_id"] == r.area_id, "geometry"]
            if len(got) != 1:
                problems.append(f"{r.area_id}: not in the layer")
                continue
            expect = c.union_clean([frame[x] for x in bp.contested_outline_ids(ids, adm0_ids)])
            sd = c.area_km2(shapely.symmetric_difference(got.iloc[0], expect))
            if sd > 1e-6:
                problems.append(f"{r.area_id}: geometry differs from the union of frame units by {sd:.6f} km2")
    ov = c.pairwise_overlaps(layer.assign(unit_id=layer["area_id"])) if len(layer) > 1 else []
    if ov:
        problems.append(f"zones overlap: {ov}")
    return {"passed": not problems, "problems": problems, "n_zones": len(layer), "n_csv_rows": n_csv,
            "note": "empty layer is allowed (no rows in contested_areas.csv)" if n_csv == 0 else ""}


def check_reconciliation_v030(prev_hashes: Path, out_dir: Path) -> dict:
    """SPEC r4 S4: unit_hashes.csv against v0.2.0. Every unit of v0.2.0 is identical (geometry and attributes); the new rows are
    exactly the ADM1 units of the national countries built (bn.UNITS_NAME)."""
    prev = pd.read_csv(prev_hashes, dtype=str).set_index("unit_id")
    new = pd.read_csv(out_dir / "unit_hashes.csv", dtype=str).set_index("unit_id")
    nat = pd.read_csv(out_dir / bn.UNITS_NAME, dtype=str, keep_default_na=False) \
        if (out_dir / bn.UNITS_NAME).exists() else pd.DataFrame({"unit_id": []})
    missing = sorted(set(prev.index) - set(new.index))
    added = set(new.index) - set(prev.index)
    common = prev.index.intersection(new.index)
    geom_changed = sorted(u for u in common if prev.at[u, "geom_sha256_16"] != new.at[u, "geom_sha256_16"])
    attr_changed = sorted(u for u in common if prev.at[u, "attr_sha256_16"] != new.at[u, "attr_sha256_16"])
    problems = []
    if missing:
        problems.append(f"{len(missing)} unit_id of v0.2.0 are missing: {missing[:10]}")
    if geom_changed:
        problems.append(f"geometry changed for {len(geom_changed)} unit(s) of v0.2.0: {geom_changed[:20]}")
    if attr_changed:
        problems.append(f"attributes changed for {len(attr_changed)} unit(s) of v0.2.0: {attr_changed[:20]}")
    expect = set(nat["unit_id"])
    if added != expect:
        problems.append(f"added unit_id differ from the national ADM1 units: {len(added ^ expect)} differences "
                        f"(only added: {sorted(added - expect)[:10]}, only expected: {sorted(expect - added)[:10]})")
    return dict(passed=not problems, problems=problems, n_prev=len(prev), n_new=len(new), n_missing=len(missing),
                n_added=len(added), n_expected_added=len(expect), n_geom_changed=len(geom_changed), n_attr_changed=len(attr_changed))


def check_reconciliation_v040(prev_hashes: Path, out_dir: Path, table: pd.DataFrame) -> dict:
    """SPEC v0.4.0 S3 p.8: every unit of 0.3.0 identical (geometry and attributes); the new rows are exactly the units of the
    countries added in 0.4.0."""
    prev = pd.read_csv(prev_hashes, dtype=str).set_index("unit_id")
    new = pd.read_csv(out_dir / "unit_hashes.csv", dtype=str).set_index("unit_id")
    nat = pd.read_csv(out_dir / bn.UNITS_NAME, dtype=str, keep_default_na=False)
    wave = set(table.loc[table["added_in"] == "0.4.0", "iso3"])
    expect = {u for u in nat["unit_id"] if u.split("-")[0] in wave}
    missing = sorted(set(prev.index) - set(new.index))
    added = set(new.index) - set(prev.index)
    common = prev.index.intersection(new.index)
    geom_changed = sorted(u for u in common if prev.at[u, "geom_sha256_16"] != new.at[u, "geom_sha256_16"])
    attr_changed = sorted(u for u in common if prev.at[u, "attr_sha256_16"] != new.at[u, "attr_sha256_16"])
    problems = []
    if missing:
        problems.append(f"{len(missing)} unit_id of 0.3.0 are missing: {missing[:10]}")
    if geom_changed:
        problems.append(f"geometry changed for {len(geom_changed)} unit(s) of 0.3.0: {geom_changed[:20]}")
    if attr_changed:
        problems.append(f"attributes changed for {len(attr_changed)} unit(s) of 0.3.0: {attr_changed[:20]}")
    if added != expect:
        problems.append(f"added unit_id differ from the units of 0.4.0: {len(added ^ expect)} differences "
                        f"(only added: {sorted(added - expect)[:10]}, only expected: {sorted(expect - added)[:10]})")
    return dict(passed=not problems, problems=problems, n_prev=len(prev), n_new=len(new), n_missing=len(missing),
                n_added=len(added), n_expected_added=len(expect), n_geom_changed=len(geom_changed), n_attr_changed=len(attr_changed))


def check_national_adm1(out_dir: Path, boundaries_dir: Path, adm0, adm1, registry, manifest: dict) -> dict:
    """Check 13: the national ADM1 countries (boundaries/national_sources_v040.csv)."""
    import re as _re
    tpath = boundaries_dir / bn.TABLE_NAME
    if not tpath.exists():
        return {"passed": True, "skipped": True, "note": f"no {bn.TABLE_NAME}"}
    table = bn.load_table(tpath)
    problems, rows = [], {}
    present = [i for i in table["iso3"].drop_duplicates() if i in set(adm1["iso3"])]
    left_out = [i for i in table["iso3"].drop_duplicates() if i not in present]
    rep_path = out_dir / bn.REPORT_NAME
    units_path = out_dir / bn.UNITS_NAME
    if not rep_path.exists() or not units_path.exists():
        return {"passed": False, "problems": [f"{bn.REPORT_NAME} / {bn.UNITS_NAME} are missing"]}
    names040 = bn.load_names040(boundaries_dir / bn.NAMES040_NAME)
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    review = pd.read_csv(units_path, dtype=str, keep_default_na=False)
    meta = json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))
    meta_sha = {s.get("sha256") for s in meta.get("sources", [])}
    cldr = None
    try:
        cldr = bn.Cldr(manifest)
    except c.BuildError as e:
        problems.append(f"CLDR files: {e}")
    exp_all = bn.expected_per_country(table)
    reg1 = registry[registry["level"] == "ADM1"].set_index("iso3") if registry is not None else None
    adm0_ids = set(adm0["unit_id"])
    for iso3 in present:
        g = adm1[adm1["iso3"] == iso3]
        trows = table[table["iso3"] == iso3]
        r = {"n": len(g), "expected": exp_all[iso3]}
        if len(g) != exp_all[iso3]:
            problems.append(f"{iso3}: {len(g)} units, G3 says {exp_all[iso3]}")
        if g["unit_id"].duplicated().any():
            problems.append(f"{iso3}: duplicate unit_id")
        if not (g["parent_id"] == iso3).all() or iso3 not in adm0_ids:
            problems.append(f"{iso3}: parent_id is not the ADM0 unit")
        if (g["method"] != "national_conformed").any():
            problems.append(f"{iso3}: method is not national_conformed")
        for col in ("source", "source_vintage", "license", "boundary_vintage", "src_ref", "unit_type_local", "unit_type_en", "name"):
            if (g[col].astype(str).str.strip() == "").any():
                problems.append(f"{iso3}: empty {col} in {int((g[col].astype(str).str.strip() == '').sum())} unit(s)")
        bad_geom = [u for u, x in zip(g["unit_id"], g.geometry) if x is None or x.is_empty or not x.is_valid]
        if bad_geom:
            problems.append(f"{iso3}: empty or invalid display geometry: {bad_geom[:10]}")
        if reg1 is not None:
            if iso3 not in reg1.index:
                problems.append(f"{iso3}: no ADM1 row in boundary_registry.csv")
            else:
                if str(reg1.loc[iso3, "published"]).lower() != "true" or not g["published"].all():
                    problems.append(f"{iso3}: registry / unit published flag is not true")
        # analysis file
        aname = rep.get("analysis_files", {}).get(iso3)
        decimals = int(trows["coord_decimals"].iloc[0]) if trows["coord_decimals"].iloc[0] else None
        if not aname or not (out_dir / "analysis" / aname).exists():
            problems.append(f"{iso3}: analysis file is missing ({aname})")
        else:
            a = gpd.read_parquet(out_dir / "analysis" / aname)
            if set(a["unit_id"]) != set(g["unit_id"]) or len(a) != len(g):
                problems.append(f"{iso3}: analysis file units differ from display ADM1")
            if decimals:
                da = max(bn.max_decimals(x) for x in a.geometry.values)
                dd = max(bn.max_decimals(x) for x in g.geometry.values)
                r["max_decimals_analysis"], r["max_decimals_display"] = da, dd
                if da > decimals or dd > decimals:
                    problems.append(f"{iso3}: coordinates have more than {decimals} decimals (analysis {da}, display {dd})")
        # input files recorded
        srcs = [s for s in rep.get("sources", []) if s.get("iso3") == iso3]
        # a part whose file has its own publisher (input_publisher) has two records: the outlines and the file
        n_records = len(trows) + int((trows["input_publisher"] != "").sum())
        if len(srcs) != n_records or any(not _re.fullmatch(r"[0-9a-f]{64}", str(s.get("sha256", ""))) or s["sha256"] not in meta_sha for s in srcs):
            problems.append(f"{iso3}: SHA-256 of the input file(s) is not recorded in meta.json sources")
        # names / ISO codes
        rv = review[review["unit_id"].isin(g["unit_id"])]
        if len(rv) != len(g):
            problems.append(f"{iso3}: {bn.UNITS_NAME} has {len(rv)} rows, ADM1 has {len(g)}")
        name_of = dict(zip(g["unit_id"], g["name"]))
        over = bp.name_override_map(boundaries_dir / "name_overrides.csv")  # the published name may be set there
        flagged = []
        for x in rv.itertuples():
            if name_of.get(x.unit_id) != over.get(x.unit_id, x.name):
                problems.append(f"{x.unit_id}: name in ADM1 {name_of.get(x.unit_id)!r} differs from the review table {x.name!r}")
            if x.iso_3166_2 and cldr is not None:
                cc = x.iso_3166_2[:2]
                code = bn.to_cldr(x.iso_3166_2)
                if code not in cldr.reach(cc):
                    problems.append(f"{x.unit_id}: {x.iso_3166_2} is not in the CLDR tree under {cc}")
                en = cldr.en_name(code)
                if en and x.name != en and "name from the table" not in x.how:
                    problems.append(f"{x.unit_id}: name {x.name!r} differs from CLDR {en!r}")
            if x.flag or "name from the table" in x.how or "no CLDR name" in x.how:
                flagged.append(dict(unit_id=x.unit_id, name=x.name, iso=x.iso_3166_2, how=x.how, flag=x.flag))
        r["flagged_for_RES"] = flagged
        if bn.new_wave(trows):
            # SPEC v0.4.0 S4: every unit has a CLDR code or a table entry with a reason; S3 p.3: every source unit in exactly one unit
            t = names040[names040["iso3"] == iso3].set_index("source_code")
            by_part = trows.iloc[0]
            used = []
            for x in rv.itertuples():
                keys = [by_part["code_strip"] + k for k in x.source_code.split(";")]
                used.extend(keys)
                bad = [k for k in keys if k not in t.index]
                if bad:  # composite country (PAK): the second part has its own prefix
                    bad = [k for k in x.source_code.split(";") if k not in t.index]
                    keys = x.source_code.split(";")
                if bad:
                    problems.append(f"{x.unit_id}: source code(s) {bad} not in {bn.NAMES040_NAME}")
                    continue
                if any(not t.at[k, "cldr_code"] and not t.at[k, "how"].strip() for k in keys):
                    problems.append(f"{x.unit_id}: no CLDR code and no reason in {bn.NAMES040_NAME}")
                if any(t.at[k, "name"] != x.name for k in keys):
                    problems.append(f"{x.unit_id}: name differs from {bn.NAMES040_NAME}")
            if len(used) != len(set(used)) or set(used) != set(t.index):
                problems.append(f"{iso3}: source units and {bn.NAMES040_NAME} differ: only in the table {sorted(set(t.index) - set(used))[:10]}, "
                                f"only in the output {sorted(set(used) - set(t.index))[:10]}")
        # ARCH7 r5: display simplification (D5), KOR code (item 1), IDN rights search (item 11)
        crep = rep.get("countries", {}).get(iso3, {})
        ss = crep.get("simplification")
        if not ss:
            problems.append(f"{iso3}: no simplification record in {bn.REPORT_NAME}")
        else:
            worst = max((abs(u["change_pct"]) for u in crep.get("units", [])), default=0.0)
            r["simplification"] = dict(ss, worst_unit_change_pct=worst)
            r["clean_mode"] = crep.get("clean_mode")
            r["simplify"] = crep.get("simplify")
            for key in ("inner_gaps", "overlaps_after_rounding"):
                if crep.get(key):
                    r[key] = crep[key]
            if ss.get("skipped"):
                # table flag simplify=no (ARCH7 18.11): nothing to check here; the overlap checks 1 and 3 are the gates
                pass
            elif worst > 100 * bn.SIMPLIFY_LOSS_STOP:
                problems.append(f"{iso3}: a unit lost {worst} % of its area in the simplification (stop at {100 * bn.SIMPLIFY_LOSS_STOP} %)")
            if ss.get("skipped"):
                pass
            elif not ss.get("coverage_valid_after"):
                if ss.get("invalid_edges_km", 1e9) > bn.COVERAGE_INVALID_EDGE_TOL_KM:
                    problems.append(f"{iso3}: the coverage is not valid after the simplification "
                                    f"(edges not matching a neighbour: {ss.get('invalid_edges_km')} km in {ss.get('units_with_invalid_edges')} unit(s))")
                else:
                    r["coverage_note"] = (f"coverage not strictly valid after the simplification: {ss.get('invalid_edges_km')} km of edges "
                                          f"not matching a neighbour in {ss.get('units_with_invalid_edges')} unit(s) (below {bn.COVERAGE_INVALID_EDGE_TOL_KM} km; no overlap check fails)")
            if not ss.get("skipped") and abs(ss.get("tolerance_deg", 0) - bn.SIMPLIFY_TOL_DEG) > 1e-12:
                problems.append(f"{iso3}: simplification tolerance {ss.get('tolerance_deg')} differs from {bn.SIMPLIFY_TOL_DEG}")
        r["lost_parts_total"] = sum(u["lost_parts"] for u in crep.get("units", []))
        if iso3 == "KOR":
            ids_k = set(g["unit_id"])
            if "KOR-1-X2436" not in ids_k or "KOR-1-X2936" in ids_k:
                problems.append("KOR: the merged unit must be KOR-1-X2436 (SGIS 24 + 36), not X2936")
            r["merge_creation_date"] = crep.get("merge_creation_date", {}).get("date")
        if bn.required_pages(trows):
            rs = rep.get("extras", {}).get("rights_search", {}).get(iso3)
            if not rs:
                problems.append(f"{iso3}: no rights search record (ARCH7 r5 item 11)")
            elif rs.get("found"):
                problems.append(f"{iso3}: the rights search found {rs.get('n_hits')} hit(s): {iso3} must not be released")
            elif not rs.get("complete"):
                problems.append(f"{iso3}: the rights search is incomplete: missing {rs.get('missing_kinds')}, unreadable {rs.get('unreadable')} "
                                "-- 'no reservation found' cannot be claimed")
            r["rights_search"] = rs.get("line") if rs else None
        rows[iso3] = r
    # Svalbard in the Norway analysis file
    nor = out_dir / "analysis" / "NOR_adm1_inndelingsbase_20260101.parquet"
    if nor.exists():
        a = gpd.read_parquet(nor)
        if len(a) != 16 or "NOR-1-21" not in set(a["unit_id"]):
            problems.append(f"NOR analysis file: {len(a)} rows / NOR-1-21 present = {'NOR-1-21' in set(a['unit_id'])}, expected 16 rows with NOR-1-21")
    else:
        problems.append("NOR analysis file is missing")
    total = int(sum(r["n"] for r in rows.values()))
    return {"passed": not problems, "problems": problems, "n_countries": len(present), "n_units": total,
            "expected_sum_of_present": int(sum(exp_all[i] for i in present)), "left_out": left_out, "countries": rows}


# SPEC_BND r6 S6 p.2 and p.11: points that must lie in the named ADM0 unit (and only there)
ACCEPTANCE_POINTS = [
    ("Adjara (41.64 N, 41.64 E)", 41.64, 41.64, "GEO"),
    ("Simferopol (34.10 E, 44.95 N)", 34.10, 44.95, "RUS"),
    ("Sevastopol (33.52 E, 44.60 N)", 33.52, 44.60, "RUS"),
]


def check_transfers(adm0, adm1, boundaries_dir: Path, out_dir: Path) -> dict:
    """SPEC r6 S2.9 / S6 p.11. For every row of adm0_patches.csv with from_iso3: the NE object moved from one ADM0 unit to
    the other, the pair's total area is unchanged (build_log.json), the ADM1 units built from that NE object belong to the
    receiving country. Plus the acceptance points of S6 p.2 and p.11 (each in its ADM0 unit and in no other)."""
    problems, rows = [], []
    patches = pd.read_csv(boundaries_dir / "adm0_patches.csv", dtype=str, keep_default_na=False)
    transfers = patches[patches["from_iso3"] != ""] if "from_iso3" in patches.columns else patches.iloc[0:0]
    log_rows = {}
    bl_path = out_dir / "build_log.json"
    if bl_path.exists():
        for e in json.loads(bl_path.read_text(encoding="utf-8")):
            if e.get("step") == "adm0_transfer":
                log_rows[e["source_key"]] = e
    geom = dict(zip(adm0["unit_id"], adm0.geometry))
    for t in transfers.itertuples():
        e = log_rows.get(t.source_key)
        row = dict(iso3=t.iso3, from_iso3=t.from_iso3, source_key=t.source_key)
        if e is None:
            problems.append(f"{t.source_key}: no 'adm0_transfer' entry in build_log.json (the build did not run this row)")
        else:
            row.update(moved_km2=e["moved_km2"], pair_sum_diff_km2=e["pair_sum_diff_km2"],
                       area_from_before_km2=e["area_from_before_km2"], area_from_after_km2=e["area_from_after_km2"],
                       area_to_before_km2=e["area_to_before_km2"], area_to_after_km2=e["area_to_after_km2"])
            if abs(e["pair_sum_diff_km2"]) > bp.TRANSFER_SUM_TOL_KM2:
                problems.append(f"{t.source_key}: area of the pair changed by {e['pair_sum_diff_km2']} km2")
        units = adm1[adm1["src_ref"].astype(str).str.split(";").apply(lambda xs: t.source_key in xs)]
        row["adm1_units"] = units["unit_id"].tolist()
        wrong = units[units["iso3"] != t.iso3]
        if units.empty:
            problems.append(f"{t.source_key}: no ADM1 unit built from this NE object")
        if len(wrong):
            problems.append(f"{t.source_key}: ADM1 units {wrong['unit_id'].tolist()} are not units of {t.iso3}")
        rows.append(row)
    pts = []
    for name, lon, lat, want in ACCEPTANCE_POINTS:
        pt = shapely.Point(lon, lat)
        inside = sorted(u for u, g in geom.items() if g.contains(pt))
        pts.append(dict(point=name, adm0=inside, expected=want))
        if inside != [want]:
            problems.append(f"point {name}: in ADM0 {inside}, expected [{want!r}]")
    return {"passed": not problems, "problems": problems, "transfers": rows, "acceptance_points": pts}


# --------------------------------------------------------------------------
# --init-whitelist outputs
# --------------------------------------------------------------------------

def write_whitelist_and_disputed_layer(adm0: gpd.GeoDataFrame, out_dir: Path, boundaries_dir: Path, pov: str) -> None:
    holes = find_adm0_holes(adm0)
    wl_rows = [{"area_km2": h["area_km2"], "lon": h["lon"], "lat": h["lat"],
                "label": h["label"], "kind": h["kind"], "geometry": h["geometry"]} for h in holes]
    wl_gdf = gpd.GeoDataFrame(wl_rows, crs=c.CRS_WGS84)
    boundaries_dir.mkdir(parents=True, exist_ok=True)
    wl_path = boundaries_dir / "holes_whitelist.geojson"
    wl_gdf.to_file(wl_path, driver="GeoJSON")
    log(f"wrote {wl_path} ({len(wl_gdf)} holes) -- REVIEW IN QGIS BEFORE COMMITTING (SPEC S5)")
    unknown = [h for h in holes if h["label"].startswith("UNKNOWN")]
    if unknown:
        log(f"  ! {len(unknown)} hole(s) could not be matched to the SPEC S5 reference table -- "
            f"flagged UNKNOWN, needs manual review: "
            f"{[(round(h['area_km2'],1), h['lon'], h['lat']) for h in unknown]}")

    c.write_disputed_layer(wl_gdf, out_dir, pov)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--boundaries-dir", default=Path("boundaries"), type=Path)
    ap.add_argument("--sources-dir", required=True, type=Path,
                     help="the same --sources-dir used for build_boundaries.py. Required: check 3 "
                          "(mandatory, affects exit code) reads ne_10m_lakes from here, and check 6 "
                          "(report-only) reads ne_10m_admin_2_counties from here.")
    ap.add_argument("--prev-hashes", type=Path, default=None,
                     help="unit_hashes.csv of the previous release (v0.1.0) for the S2.5 reconciliation (check 9)")
    ap.add_argument("--prev-dir", type=Path, default=bn.PREV_DIR, help="folder of the 0.4.0 release (checks 9 and 17)")
    ap.add_argument("--prev-release", choices=["v0.1.0", "v0.2.0", "v0.3.0", "v0.4.0"], default="v0.4.0",
                     help="which release --prev-hashes belongs to. v0.2.0 (for the 0.3.0 build): all old units identical, new rows = the "
                          "national ADM1 units. Default v0.1.0 = the check of v0.2.0.")
    ap.add_argument("--rounded-pair-tol-km2", type=float, default=bn.IDN_NEIGHBOUR_PAIR_TOL_KM2,
                     help="check 1: tolerance per pair of a rounded country (coord_decimals, IDN) with one of its neighbours (MYS, PNG, TLS). "
                          "Default 1.0 (ARCH7 D1, 16.11): the neighbours are published at full precision, IDN with 4 decimals.")
    ap.add_argument("--rounded-country-tol-km2", type=float, default=bn.IDN_COUNTRY_RESIDUAL_TOL_KM2,
                     help="check 3: tolerance per rounded country for encroachment and land gap. Default 5.0 (ARCH7 D1, 16.11).")
    ap.add_argument("--exclude-countries", nargs="*", default=[],
                    help="ISO3 of national ADM1 countries left out of the build (same as build_boundaries.py --exclude-countries): "
                         "their ADM1 rows are not expected from boundary_registry.csv in checks 5 and 13")
    ap.add_argument("--overlap-whitelist", type=Path, default=None,
                     help="boundaries/overlap_whitelist.csv (ARCH7 D3): pairs of units whose national files claim the same sea or islands "
                          "(default: <boundaries-dir>/overlap_whitelist.csv)")
    ap.add_argument("--write-disputed-layer", action="store_true",
                     help="write display/adm0_disputed_unassigned.* from the COMMITTED boundaries/holes_whitelist.geojson "
                          "(no recomputation, holes_whitelist.geojson is not touched). Check 2 below confirms that the "
                          "whitelist still matches the ADM0 of this build.")
    ap.add_argument("--init-whitelist", action="store_true",
                     help="(re)compute boundaries/holes_whitelist.geojson and display/adm0_disputed_unassigned.* "
                          "from the current ADM0 output, instead of checking against a committed whitelist.")
    args = ap.parse_args()

    out_dir: Path = args.out_dir
    adm0 = gpd.read_parquet(out_dir / "display" / "adm0.parquet")
    adm1 = gpd.read_parquet(out_dir / "display" / "adm1.parquet")
    adm2 = gpd.read_parquet(out_dir / "display" / "adm2.parquet")
    manifest = json.loads((args.sources_dir / "sources_manifest.json").read_text(encoding="utf-8"))
    ne_lakes_path = manifest.get("ne_lakes", {}).get("path")
    if ne_lakes_path is None:
        raise c.BuildError(
            "check 3 needs ne_10m_lakes, but sources_manifest.json in --sources-dir has no "
            "'ne_lakes' entry -- re-run fetch_boundary_sources.py."
        )
    lakes_union = c.union_clean(c.to_wgs84(gpd.read_file(ne_lakes_path)).geometry.values)

    registry_path = args.boundaries_dir / "boundary_registry.csv"
    registry = c.read_registry(registry_path) if registry_path.exists() else None
    excluded = [x.upper() for x in (args.exclude_countries or [])]
    if registry is not None and excluded:
        # a country left out of the build: its ADM1 row is not expected (ADM0 stays)
        registry = registry[~((registry["level"] == "ADM1") & registry["iso3"].isin(excluded))].reset_index(drop=True)
        log(f"countries left out of the build (--exclude-countries): {excluded}; their ADM1 registry rows are not expected")

    meta_path = out_dir / "meta.json"
    pov = json.loads(meta_path.read_text(encoding="utf-8"))["adm0_pov"] if meta_path.exists() else "usa"

    if args.init_whitelist:
        write_whitelist_and_disputed_layer(adm0, out_dir, args.boundaries_dir, pov)
    elif args.write_disputed_layer:
        wl_path = args.boundaries_dir / "holes_whitelist.geojson"
        if not wl_path.exists():
            raise c.BuildError(f"{wl_path} does not exist -- cannot write the disputed layer")
        c.write_disputed_layer(gpd.read_file(wl_path), out_dir, pov)

    log("check 1: overlaps...")
    nat_table = bn.load_table(args.boundaries_dir / bn.TABLE_NAME) if (args.boundaries_dir / bn.TABLE_NAME).exists() else None
    if nat_table is not None and excluded:
        nat_table = nat_table[~nat_table["iso3"].isin(excluded)].reset_index(drop=True)
    wl_holes = args.boundaries_dir / "holes_whitelist.geojson"
    holes = bn.disputed_holes(wl_holes) if wl_holes.exists() else None
    rounded = set()
    if nat_table is not None:
        rounded = {i for i, g_ in nat_table.groupby("iso3") if g_["coord_decimals"].iloc[0] and i in set(adm1["iso3"])}
    rounded_nb = {i: {x for x in g_["neighbors"].iloc[0].split(";") if x} for i, g_ in nat_table.groupby("iso3") if i in rounded} \
        if nat_table is not None else {}
    wl_path = args.overlap_whitelist or (args.boundaries_dir / "overlap_whitelist.csv")
    whitelist = load_overlap_whitelist(wl_path)
    log(f"  overlap whitelist {wl_path}: {len(whitelist)} pair(s)")
    r1 = check_overlaps(adm0, adm1, adm2, registry, rounded=rounded, rounded_pair_tol=args.rounded_pair_tol_km2,
                        rounded_neighbours=rounded_nb, whitelist=whitelist)
    log(f"  passed={r1['passed']}")

    log("check 2: ADM0 holes vs whitelist...")
    r2 = check_holes(adm0, args.boundaries_dir / "holes_whitelist.geojson")
    log(f"  passed={r2['passed']}")

    log("check 3: USA/Norway conforming residuals (re-measured from output)...")
    r3_usa = check_conform_residual(adm0, adm2, lakes_union, "USA", c.USA_NEIGHBOUR_ISO3)
    r3_nor = check_conform_residual(adm0, adm2, lakes_union, "NOR", c.NOR_NEIGHBOUR_ISO3)
    r3_nat = check_national_conform(adm0, adm1, lakes_union, nat_table, args.rounded_country_tol_km2, log=log, holes=holes) if nat_table is not None \
        else {"passed": True, "countries": {}}
    r3 = {"passed": r3_usa["passed"] and r3_nor["passed"] and r3_nat["passed"], "USA": r3_usa, "NOR": r3_nor, "national": r3_nat}
    for k, v in r3_nat["countries"].items():
        log(f"  national {k}: encroach={v['encroachment_km2']}km2 land gap={v['land_gap_km2']}km2 (tol {v['tolerance_km2']}) passed={v['passed']}")
    log(f"  passed={r3['passed']} (USA encroach={r3_usa['encroachment_km2']}km2 land={r3_usa['land_gap_km2']}km2; "
        f"NOR encroach={r3_nor['encroachment_km2']}km2 land={r3_nor['land_gap_km2']}km2)")

    log("check 4: nesting...")
    r4 = check_nesting(adm0, adm1, adm2, registry)
    log(f"  passed={r4['passed']}")

    log("check 5: unit counts / unit_id / parent_id...")
    r5 = check_counts(adm0, adm1, adm2, registry)
    log(f"  passed={r5['passed']}" + (f" -- {r5['problems']}" if not r5["passed"] else ""))

    log("check 6 (report only): US county centroids vs NE...")
    ne_counties_path = manifest["ne_adm2_counties"]["path"]
    usa_analysis_adm2 = gpd.read_parquet(out_dir / "analysis" / "USA_adm2_cb2023_500k.parquet")
    r6 = check_county_centroids(usa_analysis_adm2, gpd.read_file(ne_counties_path))
    log(f"  checked={r6.get('n_checked')} mismatches={r6.get('n_mismatches')}")

    ne_adm1_path = Path(manifest["ne_adm1"]["path"])
    log("check 7: land coverage (NE admin-1 vs ADM0)...")
    r7 = check_land_coverage(ne_adm1_path, adm0, args.boundaries_dir / "holes_whitelist.geojson")
    log(f"  passed={r7['passed']} stop={len(r7['stop_ge_100_km2'])} report={len(r7['report_1_to_100_km2'])}")

    log("check 8: P8 nested units...")
    r8 = check_nested_units(adm1)
    log(f"  passed={r8['passed']} max per country={r8['max_per_country']} {r8['per_country']}")

    log("check 9: reconciliation with the previous release...")
    if args.prev_release == "v0.4.0":
        r9 = br.check_previous_040(args.prev_dir, adm0, adm1, adm2, args.boundaries_dir / "name_overrides.csv",
                                   out_dir / br.CHANGES_NAME, registry, nat_table)
        log(f"  {len(r9['shifts_next_to_changed_countries'])} unit(s) moved next to the changed countries, "
            f"{len(r9['numerical_noise'])} unit(s) differ by less than 4 cm (both listed in the report); unit types differ from 0.4.0 "
            f"in {r9['types_changed_vs_040']['countries']} countries, {r9['types_changed_vs_040']['units']} units (outside the changed ones)")
    elif args.prev_release == "v0.3.0":
        r9 = check_reconciliation_v040(Path(args.prev_hashes), out_dir, nat_table) if args.prev_hashes and Path(args.prev_hashes).exists() \
            else {"passed": False, "problems": ["--prev-release v0.3.0 needs --prev-hashes (unit_hashes.csv of 0.3.0)"]}
    elif args.prev_release == "v0.2.0":
        r9 = check_reconciliation_v030(Path(args.prev_hashes), out_dir) if args.prev_hashes and Path(args.prev_hashes).exists() \
            else {"passed": False, "problems": ["--prev-release v0.2.0 needs --prev-hashes (unit_hashes.csv of v0.2.0)"]}
    else:
        r9 = check_reconciliation(args.prev_hashes, out_dir, args.boundaries_dir)
    log(f"  passed={r9['passed']}" + (f" -- {r9['problems']}" if r9.get("problems") else "")
        + (" (skipped)" if r9.get("skipped") else ""))

    log("check 10: contested_areas...")
    r10 = check_contested(out_dir, args.boundaries_dir, adm0, adm1)
    log(f"  passed={r10['passed']} zones={r10['n_zones']}" + (f" -- {r10['problems']}" if r10["problems"] else ""))

    log("check 11: codes and names vs Unicode CLDR release-48-2...")
    plan_df = bp.load_plan(args.boundaries_dir / "adm1_plan.csv")
    r11 = bp.check_cldr(plan_df, dict(zip(adm1["unit_id"], adm1["name"])), manifest,
                        overrides=bp.name_override_map(args.boundaries_dir / "name_overrides.csv"))
    log(f"  passed={r11['passed']} violations={r11['n_violations']} exceptions={[e['unit_id'] for e in r11['exceptions']]} "
        f"national_code_units={[e['unit_id'] for e in r11['national_code_units']]}")

    log("check 12: ADM0 transfers (Crimea, Sevastopol) and acceptance points...")
    r12 = check_transfers(adm0, adm1, args.boundaries_dir, out_dir)
    log(f"  passed={r12['passed']}" + (f" -- {r12['problems']}" if r12["problems"] else "")
        + "".join(f"\n    {t['from_iso3']}->{t['iso3']} {t['source_key']}: moved {t.get('moved_km2')} km2, pair sum diff {t.get('pair_sum_diff_km2')} km2, ADM1 {t['adm1_units']}"
                  for t in r12["transfers"])
        + "".join(f"\n    point {p['point']}: ADM0 {p['adm0']}" for p in r12["acceptance_points"]))

    log("check 13: national ADM1...")
    r13 = check_national_adm1(out_dir, args.boundaries_dir, adm0, adm1, registry, manifest)
    log(f"  passed={r13['passed']} countries={r13.get('n_countries')} units={r13.get('n_units')}" + (f" -- {r13['problems'][:10]}" if r13.get("problems") else ""))

    log("checks 14-18: registry = table, adm1_status, composition, unit_changes, land borders...")
    exp_nat = bn.expected_per_country(nat_table) if nat_table is not None else {}
    new_checks = {}
    if registry is not None and nat_table is not None:
        new_checks["check_14_registry_table"] = br.check_registry_table(registry, nat_table, exp_nat)
    new_checks["check_15_adm1_status"] = br.check_status(out_dir / br.STATUS_NAME, adm0, adm1)
    if nat_table is not None:
        new_checks["check_16_composition"] = br.check_composition(args.boundaries_dir / bn.NAMES050_NAME, out_dir / bn.UNITS_NAME,
                                                                  nat_table, exp_nat)
    new_checks["check_17_unit_changes"] = br.check_unit_changes(out_dir / br.CHANGES_NAME,
                                                                br.load_previous(args.prev_dir, "adm1"), adm1)
    new_checks["check_18_land_borders"] = br.check_land_borders(out_dir, adm0, adm1)
    for name, res in new_checks.items():
        log(f"  {name}: passed={res['passed']}" + (f" -- {res['problems'][:10]}" if res["problems"] else ""))

    cov = {}
    if nat_table is not None and wave040_isos(nat_table) & set(adm1["iso3"]):
        log("coverage of the countries added in 0.4.0 (report only)...")
        cov = coverage_report_v040(out_dir, adm0, adm1, lakes_union, nat_table, holes, log=log)
        log(f"  {len(cov['warnings_over_1_pct'])} countries with more than 1 % of ADM0 in no unit; "
            f"{len(cov['units_losing_over_10_pct_into_neighbours'])} unit(s) lose more than 10 % into neighbours")

    clip_losses = []
    bl_path = out_dir / "build_log.json"
    if bl_path.exists():
        for e in json.loads(bl_path.read_text(encoding="utf-8")):
            if e.get("step") == "plan_clip_losses":
                clip_losses = e.get("losses", [])
    totals = {"ADM0": len(adm0), "ADM1": len(adm1), "ADM2": len(adm2), "countries_with_adm1": int(adm1["iso3"].nunique()),
              "registry_rows": (len(registry) if registry is not None else None)}

    report = {
        "generated_at": c.now_iso(),
        "totals": totals,
        "check_1_overlaps": r1,
        "check_2_adm0_holes": r2,
        "check_3_conform_residual": r3,
        "check_4_nesting": r4,
        "check_5_counts": r5,
        "check_6_county_centroids_report_only": r6,
        "check_7_land_coverage": r7,
        "check_8_nested_units": r8,
        "check_9_reconciliation_with_previous": r9,
        "check_10_contested_areas": r10,
        "check_11_cldr_codes_and_names": r11,
        "check_12_adm0_transfers": r12,
        "check_13_national_adm1": r13,
        "plan_adm1_clip_losses": clip_losses,
        "coverage_report_only": cov,
        **new_checks,
    }
    overall_passed = all([r1["passed"], r2["passed"], r3["passed"], r4["passed"], r5["passed"],
                           r7["passed"], r8["passed"], r9["passed"], r10["passed"], r11["passed"], r12["passed"], r13["passed"]]
                         + [res["passed"] for res in new_checks.values()])
    report["overall_passed"] = overall_passed

    report = br.without_local_paths(report, [(out_dir.resolve(), "out:"), (args.sources_dir.resolve(), "sources:"),
                                             (args.boundaries_dir.resolve().parent, "repo:")])
    (out_dir / "validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )

    md = ["# validation_report", "", f"generated_at: {report['generated_at']}", "",
          f"**Overall: {'PASSED' if overall_passed else 'FAILED'}**", "",
          "| check | passed |", "|---|---|",
          f"| 1. overlaps | {r1['passed']} |",
          f"| 2. ADM0 holes vs whitelist | {r2['passed']} |",
          f"| 3. USA/NOR conform residual | {r3['passed']} |",
          f"| 4. nesting | {r4['passed']} |",
          f"| 5. counts/unit_id/parent_id | {r5['passed']} |",
          f"| 6. county centroids (report only) | mismatches={r6.get('n_mismatches', 'n/a')} |",
          f"| 7. land coverage | {r7['passed']} (stop={len(r7['stop_ge_100_km2'])}, report={len(r7['report_1_to_100_km2'])}) |",
          f"| 8. nested units (P8) | {r8['passed']} (max {r8['max_per_country']} per country) |",
          f"| 9. reconciliation with previous release | {r9['passed']}{' (skipped)' if r9.get('skipped') else ''} |",
          f"| 10. contested_areas | {r10['passed']} ({r10['n_zones']} zones) |",
          f"| 11. CLDR codes and names | {r11['passed']} (exceptions: {', '.join(e['unit_id'] for e in r11['exceptions']) or 'none'}; "
          f"national codes: {', '.join(e['unit_id'] for e in r11.get('national_code_units', [])) or 'none'}) |",
          f"| 12. ADM0 transfers and acceptance points | {r12['passed']} ({len(r12['transfers'])} transfers) |",
          f"| 13. national ADM1 | {r13['passed']} ({r13.get('n_countries', 0)} countries, {r13.get('n_units', 0)} units) |"]
    md += [f"| {name.split('_')[1]}. {' '.join(name.split('_')[2:])} | {res['passed']} |" for name, res in new_checks.items()]
    md += [""]
    (out_dir / "validation_report.md").write_text("\n".join(md), encoding="utf-8")

    log(f"validation_report.json / .md written to {out_dir}")
    log(f"OVERALL: {'PASSED' if overall_passed else 'FAILED'}")
    return 0 if overall_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
