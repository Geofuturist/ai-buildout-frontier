#!/usr/bin/env python3
"""
fetch_boundary_sources.py -- stage and verify the inputs for abf-boundaries (v0.1.0; v0.2.0 adds four Unicode CLDR release-48-2 files).

Run:
    python -m pip install "geopandas>=1.0" "shapely>=2.0" pyogrio pyarrow pyproj requests
    python scripts\\boundaries\\fetch_boundary_sources.py --sources-dir "D:\\GISData\\Boundaries\\sources"

What it does (SPEC_BND_boundaries_v0_1.md S1):
  - Downloads Natural Earth 5.1.2 (ADM0 _usa, ADM1, ADM2 counties, lakes) and the
    geoBoundaries metadata CSV straight from GitHub -- cached: a second run does not
    re-download a file that is already present with non-zero size.
  - Census (state/county cb_2023_500k) and Kartverket (Inndelingsbase fylker/kommuner)
    cannot be fetched automatically from this environment (census.gov is not reachable
    from a cloud session, and Kartverket's Inndelingsbase has no stable direct-download
    URL -- see PREFLIGHT_BND_v0_1.md S7.3/S7.6/S11). The script checks whether these
    files are already sitting in --sources-dir; if not, it prints exactly which file is
    missing and how to obtain it, and exits with a non-zero code without starting the
    build.
  - v0.2.0: downloads four files of Unicode CLDR release-48-2 from raw.githubusercontent.com (tag, not branch)
    and checks their SHA-256 against the values pinned in SPEC_BND_boundaries_v0_2_0.md S1. A mismatch stops
    the run (also for a cached file). They give the codes and English names for the check of S2.4a and the
    license notice (LICENSE); no geometry.
  - Extracts every .zip source into sources-dir/extracted/<key>/ (idempotent).
  - Writes sources_manifest.json: url (or "manual"), retrieved_at, size, sha256,
    license, publisher/product, for every source file.

Exit code is non-zero if any required source is missing after the attempt above.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.robotparser
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bnd_common as c  # noqa: E402
import bnd_national as bn  # noqa: E402

try:
    import requests
except ImportError:
    print(
        "requests is not installed. Run:\n"
        "  python -m pip install requests\n"
        "(see also: python -m pip install \"geopandas>=1.0\" \"shapely>=2.0\" pyogrio pyarrow pyproj requests)",
        file=sys.stderr,
    )
    sys.exit(2)


CLDR_BASE = "https://raw.githubusercontent.com/unicode-org/cldr/release-48-2/"

# Each entry: key, filename (as it will sit in --sources-dir), url (None = manual only),
# publisher, product, license, required (False = best-effort, does not fail the run),
# manual_instructions (shown only if the file is missing and could not be downloaded).
SOURCES = [
    dict(
        key="ne_adm0_usa",
        filename="ne_10m_admin_0_countries_usa.geojson",
        url=c.NE_BASE_URL + "ne_10m_admin_0_countries_usa.geojson",
        publisher="Natural Earth", product=f"ne_10m_admin_0_countries_usa {c.NE_VERSION}",
        license="public domain", required=True,
    ),
    dict(
        key="ne_adm1",
        filename="ne_10m_admin_1_states_provinces.geojson",
        url=c.NE_BASE_URL + "ne_10m_admin_1_states_provinces.geojson",
        publisher="Natural Earth", product=f"ne_10m_admin_1_states_provinces {c.NE_VERSION}",
        license="public domain", required=True,
    ),
    dict(
        key="ne_adm2_counties",
        filename="ne_10m_admin_2_counties.geojson",
        url=c.NE_BASE_URL + "ne_10m_admin_2_counties.geojson",
        publisher="Natural Earth", product=f"ne_10m_admin_2_counties {c.NE_VERSION}",
        license="public domain", required=True,  # only used by validation check 6, but SPEC S1 lists it as required input
    ),
    dict(
        key="ne_lakes",
        filename="ne_10m_lakes.geojson",
        url=c.NE_BASE_URL + "ne_10m_lakes.geojson",
        publisher="Natural Earth", product=f"ne_10m_lakes {c.NE_VERSION}",
        license="public domain", required=True,
    ),
    dict(
        key="census_state",
        filename="cb_2023_us_state_500k.zip",
        url="https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_state_500k.zip",
        publisher="US Census Bureau", product="cb_2023_us_state_500k",
        license="U.S. Government Work", required=True,
        manual_instructions=(
            "Download it yourself from\n"
            "    https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_state_500k.zip\n"
            "  and place it at the path above."
        ),
    ),
    dict(
        key="census_county",
        filename="cb_2023_us_county_500k.zip",
        url="https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_500k.zip",
        publisher="US Census Bureau", product="cb_2023_us_county_500k",
        license="U.S. Government Work", required=True,
        manual_instructions=(
            "Download it yourself from\n"
            "    https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_500k.zip\n"
            "  or copy your existing copy of this exact file to the path above (you already\n"
            "  had one on disk during pre-flight -- SPEC S1)."
        ),
    ),
    dict(
        key="kartverket_fylker",
        filename="Basisdata_0000_Norge_3135_Fylker_GeoJSON.geojson",
        url=None,
        publisher="Kartverket", product="Administrative enheter fylker (Inndelingsbase)",
        license="CC BY 4.0", required=True,
        manual_instructions=(
            "No stable direct-download URL (Kartkatalog is a JS single-page app; the\n"
            "  card originally named in SPEC S1 no longer resolves -- see\n"
            "  CODE_to_ARCH_BND_norway_source_change_v0_1.md). Get it from\n"
            "    https://data.norge.no/nb/datasets/cffde12f-3530-4406-9aa0-d6d4519ef077/administrative-enheter-fylker\n"
            "  (GeoJSON distribution) and place it at the path above with this exact name."
        ),
    ),
    dict(
        key="kartverket_kommuner",
        filename="Basisdata_0000_Norge_25833_Kommuner_GeoJSON.zip",
        url=None,
        publisher="Kartverket", product="Administrative enheter kommuner (Inndelingsbase)",
        license="CC BY 4.0", required=True,
        manual_instructions=(
            "No stable direct-download URL -- same product family as the fylker file above.\n"
            "  Get it from\n"
            "    https://data.norge.no/en/datasets/3557d23d-8188-4136-b227-c854f89a6e8e/administrative-enheter-kommuner\n"
            "  and place it at the path above with this exact name."
        ),
    ),
    # --- Unicode CLDR release-48-2 (SPEC_BND v0.2.0 S1, r4). publisher is exactly "Unicode, Inc."; product starts
    # with "Unicode CLDR release-48-2" and contains the path; CODE-PUB matches the inputs by these strings. ---
    dict(
        key="cldr_license", filename="CLDR_release-48-2_LICENSE",
        url=CLDR_BASE + "LICENSE", publisher="Unicode, Inc.",
        product="Unicode CLDR release-48-2: LICENSE", license="Unicode-3.0", required=True,
        expected_sha256="b49d0e9f8ead51ca8b7df6fec89cc3ae6809198b4b9d43c74216da0118f23f5b",
    ),
    dict(
        key="cldr_subdivisions_en", filename="CLDR_release-48-2_subdivisions_en.xml",
        url=CLDR_BASE + "common/subdivisions/en.xml", publisher="Unicode, Inc.",
        product="Unicode CLDR release-48-2: common/subdivisions/en.xml", license="Unicode-3.0", required=True,
        expected_sha256="997a14da1144bb66f36a829db1783afe41f7529e33070afbe964bdd8e387b1d2",
    ),
    dict(
        key="cldr_subdivisions", filename="CLDR_release-48-2_supplemental_subdivisions.xml",
        url=CLDR_BASE + "common/supplemental/subdivisions.xml", publisher="Unicode, Inc.",
        product="Unicode CLDR release-48-2: common/supplemental/subdivisions.xml", license="Unicode-3.0", required=True,
        expected_sha256="63095a3b5bd4e0a00d9e1cf96853808cacd0ec7c826dbcbfd31755c6cb9b6c55",
    ),
    dict(
        key="cldr_supplemental_metadata", filename="CLDR_release-48-2_supplementalMetadata.xml",
        url=CLDR_BASE + "common/supplemental/supplementalMetadata.xml", publisher="Unicode, Inc.",
        product="Unicode CLDR release-48-2: common/supplemental/supplementalMetadata.xml", license="Unicode-3.0", required=True,
        expected_sha256="36e807ce72b15304dd993f132216f408351be1c4376edaa2fe9e9547e2efcac1",
    ),
    dict(
        key="cldr_supplemental_data", filename="CLDR_release-48-2_supplementalData.xml",
        url=CLDR_BASE + "common/supplemental/supplementalData.xml", publisher="Unicode, Inc.",
        product="Unicode CLDR release-48-2: common/supplemental/supplementalData.xml", license="Unicode-3.0", required=True,
        expected_sha256="cd2af39aef82fdbfba4d591c87548203350538ad2318486d104b3b38b8d62f1a",  # SPEC_BND v0.4.0 S2
    ),
    dict(
        key="geoboundaries_meta",
        filename="geoBoundariesOpen-meta.csv",
        url=c.GEOBOUNDARIES_META_URL,
        publisher="geoBoundaries", product="geoBoundariesOpen-meta",
        license="mixed by country (not used for geometry)", required=False,
    ),
]


def download(url: str, dest: Path, timeout: int = 60) -> None:
    with requests.get(url, stream=True, timeout=timeout) as r:
        r.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
        tmp.replace(dest)


# --------------------------------------------------------------------------
# v0.4.0: OCHA COD-AB copies on HDX (national table rows with a hdx_license requirement)
# --------------------------------------------------------------------------

HDX_API = "https://data.humdata.org/api/3/action/package_show?id="
UA = "AI-Buildout-Frontier boundary build (research; respects robots.txt)"
_ROBOTS: dict = {}


def robots_ok(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in _ROBOTS:
        rp = urllib.robotparser.RobotFileParser()
        r = requests.get(base + "/robots.txt", headers={"User-Agent": UA}, timeout=30)
        if r.status_code in (401, 403) or r.status_code >= 500:
            rp.parse(["User-agent: *", "Disallow: /"])
        else:
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        _ROBOTS[base] = rp
    return _ROBOTS[base].can_fetch(UA, url)


def polite_download(url: str, dest: Path) -> None:
    if not robots_ok(url):
        raise RuntimeError(f"robots.txt does not allow scripts to fetch {url}; save it in the browser as {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    with requests.get(url, headers={"User-Agent": UA}, stream=True, timeout=180) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    tmp.replace(dest)
    time.sleep(3)


def fetch_hdx(input_root: Path, boundaries_dir: Path) -> list[str]:
    """For every HDX country of 0.4.0: the package_show answer and the boundary archive named in the table, into <input root>\\<ISO3>.
    Files that are already there are kept. -> list of problems."""
    table = bn.load_table(boundaries_dir / bn.TABLE_NAME)
    problems = []
    for _, row in table[table["require"].str.contains("hdx_license:")].iterrows():
        iso3, name = row["iso3"], row["url"].rstrip("/").rsplit("/", 1)[-1]
        folder = bn._under_root(input_root, iso3)
        meta = bn._under_root(folder, f"package_show_{name}.json")
        fname = row["source"].split("!", 1)[0]
        try:
            if not meta.exists():
                polite_download(HDX_API + name, meta)
                print(f"[fetch] {iso3}: package_show saved")
            if bn._under_root(folder, fname).exists():
                print(f"[fetch] {iso3}: {fname} already present -- not downloaded again")
                continue
            doc = json.loads(meta.read_text(encoding="utf-8-sig"))
            res = doc.get("result", doc).get("resources", [])
            urls = [r["url"] for r in res if urllib.parse.unquote(r.get("url", "").split("?")[0].rsplit("/", 1)[-1]) == fname]
            if len(urls) != 1:
                raise RuntimeError(f"{len(urls)} resources named {fname} in {meta.name}")
            print(f"[fetch] {iso3}: downloading {fname}")
            polite_download(urls[0], folder / fname)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{iso3}: {type(e).__name__}: {e}")
            print(f"[fetch] {iso3}: PROBLEM {type(e).__name__}: {e}")
    return problems


def extract_if_zip(path: Path, sources_dir: Path, key: str) -> Path | None:
    if path.suffix.lower() != ".zip":
        return None
    out_dir = sources_dir / "extracted" / key
    if out_dir.exists() and any(out_dir.iterdir()):
        return out_dir  # already extracted -- idempotent
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as zf:
        zf.extractall(out_dir)
    return out_dir


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources-dir", required=True, type=Path)
    ap.add_argument("--input-root", type=Path, default=None,
                    help="v0.4.0: folder of the national inputs; the HDX files of 0.4.0 that are missing there are downloaded")
    ap.add_argument("--boundaries-dir", default=Path("boundaries"), type=Path)
    args = ap.parse_args()

    sources_dir: Path = args.sources_dir
    sources_dir.mkdir(parents=True, exist_ok=True)

    old_path = sources_dir / "sources_manifest.json"
    old = json.loads(old_path.read_text(encoding="utf-8")) if old_path.exists() else {}
    manifest: dict[str, dict] = {}
    missing_required: list[str] = []

    for src in SOURCES:
        dest = sources_dir / src["filename"]
        got_it = dest.exists() and dest.stat().st_size > 0

        if not got_it and src["url"] is not None:
            print(f"[fetch] {src['key']}: downloading {src['url']}")
            try:
                download(src["url"], dest)
                got_it = True
            except Exception as e:  # noqa: BLE001 -- deliberately broad: any network failure falls back to manual
                print(f"[fetch] {src['key']}: download failed ({type(e).__name__}: {e}).")
        elif got_it:
            print(f"[fetch] {src['key']}: already present at {dest} -- skipping download (cache).")

        if not got_it:
            if src["url"] is None:
                print(f"[fetch] {src['key']}: no automatic source. {src.get('manual_instructions', '')}")
            else:
                print(f"[fetch] {src['key']}: not available. {src.get('manual_instructions', 'Place the file manually at ' + str(dest))}")
            if src["required"]:
                missing_required.append(src["filename"])
                continue
            else:
                print(f"[fetch] {src['key']}: optional, continuing without it.")
                continue

        if src.get("expected_sha256"):
            got_sha = c.sha256_file(dest)
            if got_sha != src["expected_sha256"]:
                print(f"[fetch] {src['key']}: SHA-256 MISMATCH -- got {got_sha}, expected {src['expected_sha256']}. "
                      f"STOP (SPEC_BND v0.2.0 S1). Delete {dest} and re-run; if it repeats, ask ARCH6.")
                return 3

        extracted_dir = extract_if_zip(dest, sources_dir, src["key"])

        sha = c.sha256_file(dest)
        prev = old.get(src["key"], {})  # a cached, unchanged file keeps the date it was retrieved
        manifest[src["key"]] = {
            "filename": src["filename"],
            # Resolved (absolute) paths -- the manifest must stay valid no matter what
            # working directory a later script (build_boundaries.py) is run from.
            "path": str(dest.resolve()),
            "extracted_to": str(extracted_dir.resolve()) if extracted_dir else None,
            "url": src["url"] or "manual (see README / SPEC S1)",
            "publisher": src["publisher"],
            "product": src["product"],
            "license": src["license"],
            "retrieved_at": prev["retrieved_at"] if prev.get("sha256") == sha else c.now_iso(),
            "size_bytes": dest.stat().st_size,
            "sha256": sha,
        }
        print(f"[fetch] {src['key']}: OK, sha256={manifest[src['key']]['sha256'][:12]}...")

    manifest_path = sources_dir / "sources_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[fetch] wrote {manifest_path}")

    if missing_required:
        print("\n[fetch] BUILD BLOCKED -- required source files are missing:")
        for f in missing_required:
            print(f"  - {f}")
        print("Place the files above in the sources directory and re-run this script.")
        return 1

    if args.input_root is not None:
        problems = fetch_hdx(args.input_root, args.boundaries_dir)
        if problems:
            print("\n[fetch] HDX files missing:")
            for x in problems:
                print(f"  - {x}")
            return 1

    print("\n[fetch] all required sources present. You can run build_boundaries.py now.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
