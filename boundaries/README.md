# boundaries — building the ABF boundaries (`abf-boundaries-v0.4.0`)

Pipeline for ADM0 (world) + ADM1/ADM2 (United States, France, United Kingdom, Norway) on the Natural Earth
1:10m frame. Added in v0.2.0: ADM1 of 104 more countries by plan (`adm1_plan.csv`), Adjara in the ADM0 of Georgia and Crimea
with Sevastopol in the ADM0 of Russia (`adm0_patches.csv`, rule of actual control), French names (`name_overrides.csv`), the
`contested_areas` layer. Specification and decisions: `SPEC_BND_boundaries_v0_1.md`, `ARCHITECTURE_DECISIONS_v6.md`
(in the claude.ai project, not in this repository); for v0.2.0: `SPEC_BND_boundaries_v0_2_0.md`. Exact commands and figures
of that release: `CODE_to_ARCH_handoff_BND_v0_2_0.md`.

## v0.4.0 — ADM1 of 47 more countries (World Bank Official Boundaries, HDX COD-AB, PAK = WB + NDLSA)

Specification: `SPEC_BND_boundaries_v0_4_0.md` r4 (in the claude.ai project). 769 ADM1 units added, 2,861 in total; all
units of v0.3.0 are unchanged (`validate_boundaries.py --prev-release v0.3.0`).

| File | What it is |
|---|---|
| `boundaries/national_sources_v040.csv` | the 0.3.0 rows unchanged + new rows. New columns: `added_in`, `outside_stop_share`/`outside_reason` (threshold for the share outside ADM0), `leftover` (part of a source without ADM1), `clip` (`adm0`), `id_suffix`, `require` (files and phrases without which the build stops) |
| `boundaries/adm1_names_v040.csv` | source code → CLDR code and name; the build links units by source code only, any mismatch with the source stops it |
| `bnd_national.py --check-v040` | takes minutes: new countries only; reading, codes, names, simplification, nested units; no conforming to neighbours |
| `national_adm1_units_v040.csv`, `national_adm1_report_v040.json` | in the output: all 62 national countries |
| `coverage_v050.csv`, `neighbour_losses_v050.csv` (`…_v040` before 0.5.0) | written by the validator: share of ADM0 without ADM1 for the new countries; units losing more than 10 % into neighbours (report only) |

World Bank inputs are not downloaded (`<input-root>\_WB\manual`, the dataset page in `_WB\pages`). HDX files are downloaded by
`fetch_boundary_sources.py --input-root ...` (files already present are not touched). Since v0.4.0 the build itself writes the
`display/adm0_disputed_unassigned.*` layer; the `--write-disputed-layer` flag is not needed.

Order of commands (from the repository root): `fetch_boundary_sources.py --sources-dir ... --input-root ...` →
`bnd_national.py --check-v040 ...` → `build_boundaries.py ...` → `validate_boundaries.py ... --prev-release v0.3.0` →
`diag_overlaps_v030.py` → `diag_outside_adm0_v030.py` → `hash_release.py`.

### Two measurement methods of the validator (v0.4.0; tolerances and geometry unchanged)

- **Check 1 (overlaps), long edges.** Areas are computed in EPSG:6933 from the vertices only. Where two units share a border
  drawn with long edges and a different density of vertices, the projected chords differ and show an overlap that has almost no
  width in longitude/latitude. An ADM1 or other pair that fails by area is measured again with vertices added every 0.001°
  along the edges of the intersection before projecting. If it is then within the tolerance of the pair, it is listed under
  `accepted_long_edge_artefact` with both numbers. In v0.4.0 this is one pair, `KAZ-1-23` / `RUS-1-AST`
  (0.0558 → 0.00005 km²). A real overlap still fails.
- **Check 3 (conforming residuals), precision grid.** The build holds ADM0 on a precision grid of 1e-7 degrees. A parquet round
  trip keeps the coordinates but drops the grid, and a border corridor built from such geometry differs along its edge. The
  validator restores the grid before the check (`set_precision`, `pointwise`: no vertex is moved), as in the build.

## v0.3.0 — ADM1 of 15 countries from national sources

Specification: `SPEC_BND_boundaries_v0_3_0.md` r5 (in the claude.ai project; §3g: decisions D1–D5 of 16 November). 425 ADM1 units added: LUX 12, LVA 42, EST 15, PER 25,
NZL 17, TWN 22, HKG 18, IRL 26, KOR 16, MEX 32, COL 33, IDN 38, PHL 18, THA 77, VNM 34. All older units of v0.2.0 are byte-identical
(`validate_boundaries.py --prev-release v0.2.0`).

| File | What it is |
|---|---|
| `boundaries/national_sources_v030.csv` | table of sources: file, layer, code and name fields, merging/grouping, neighbours, sea clipping, coordinate decimals, licence, attribution, expected number of units. The build follows the table, not the country code |
| `boundaries/adm1_names_v030.csv` | table of names and ISO 3166-2 codes (reviewed by the research role, RES); without a row the name comes from CLDR, then from the source |
| `scripts/boundaries/bnd_national.py` | reading, coverage cleaning, simplification with shared topology, conforming within a 0.10° corridor, rounding, checks; `--inspect`: reading only, prints codes and names of the input files; `--texts`: takes seconds, searches the BIG pages (IDN) for protection statements and the creation date of a KOR unit in the addenda (부칙) |
| `boundaries/overlap_whitelist.csv` | pairs of units whose national files claim the same islands/sea (Itu Aba, Thitu): the validator lets them pass (decision of V, 16 November) |
| `scripts/boundaries/diag_overlaps_v030.py`, `diag_outside_adm0_v030.py`, `hash_release.py` | read only: overlapping pairs; parts of national ADM1 outside their own ADM0 by cluster, and named disputed places; SHA-256 of the release |
| `analysis/<ISO3>_adm1_<tag>_<vintage>.parquet` | official geometry as is (no conforming); NOR has 16 rows, including Svalbard (`NOR-1-21`) |
| `national_adm1_units_v030.csv`, `national_adm1_report_v030.json` | per unit: code, name, ISO code, how the name was obtained, flags for RES; per country: input file, SHA-256, conforming residuals |

Order of the display geometry of a national country (r5): coverage cleaning (overlaps, and gaps narrower than 0.0005° between two units; for IDN (`clean=overlaps`, `simplify=no`) overlaps only: the shared part stays with the unit with the lower code, gaps are not closed, there is no simplification) → simplification with `shapely.coverage_simplify` with identical shared borders, tolerance 0.0005° (≈55 m), no unit loses more than 2 % of its area → conforming (the ADM0 **and** the published v0.2.0 ADM1 of neighbours are subtracted) → rounding of the whole coverage (IDN, 4 decimals) preserving topology. PHL regrouping (table of sources, column `regroup`, rules separated by ` ;; `): NIR (RA 12000) and Sulu → Region IX (Executive Order No. 91 of 30 July 2025, Sec. 3; the rule applies only if the saved page of the order is in the folder `phl\` and contains the phrase, otherwise the source file is shown: Sulu in Bangsamoro). `analysis/` has no simplification. Validator tolerances: pairs of IDN with MYS, PNG, TLS 1.0 km², conforming residual of IDN 5.0 km² per country (D1), everything else 0.01 / 0.05 km².

Order of commands for v0.3.0 (from the repository root; `--write-disputed-layer` is required: in that version the layer `display/adm0_disputed_unassigned.*` is written only by the validator, not by the build): `build_boundaries.py` → `validate_boundaries.py ... --write-disputed-layer` → `diag_overlaps_v030.py` → `diag_outside_adm0_v030.py` → `hash_release.py`. Full commands with paths: `claude/CODE_BND_to_ARCH7_v030.md`, §8 and the addendum of 19 November (19.11-b).

Conforming differs from US/NOR: land is added only within a 0.10° strip along the border with a neighbour, so that the strip of
coastline mismatch does not go to a single unit. IDN: coordinates have at most 4 decimals in all files (Perban BIG 1/2026, art. 5(1)(a)); `--exclude-countries IDN`
excludes the country (the expected total is then 387; remove the registry row).

## Registry columns added or changed in v0.5.0

| Column of `boundaries/boundary_registry.csv` | Meaning |
|---|---|
| `published` | True if the units of this country and level are part of the release. |
| `verified` | True if the project has read an official document that confirms the current first-level division; false if no such document was found or the documents disagree. It does not describe the accuracy of the lines, and it does not mean that the units have an administration of their own. |
| `commercial_use` | The project's reading of the terms of the source: yes, check (the terms are unclear or need reading before commercial use) or no. It is not legal advice. |
| `commercial_use_phrase` | Words of the license or of the publisher's page on which the value rests; empty if there are none. |
| `level_name_en` | Short name of the whole level in the country, used as a label on the map, for example province or federal subject. |

## Files

| File | Purpose |
|---|---|
| `scripts/boundaries/bnd_common.py` | shared module, not run directly |
| `scripts/boundaries/bnd_plan.py` | v0.2.0: builder of ADM1 by plan, ADM0 patch, names, nested units (P8), land coverage, `contested_areas`, reconciliation with the previous release; not run directly |
| `scripts/boundaries/fetch_boundary_sources.py` | downloads/checks the source data; since v0.2.0 also four files of Unicode CLDR release-48-2 (SHA-256 set in the script, a mismatch stops it) |
| `scripts/boundaries/fix_registry_notes.py` | v0.2.0, one-off: edits the `notes` texts of the registry (20 countries) before the build; checks that nothing else changed; a second run stops (the old text is gone) |
| `scripts/boundaries/apply_crimea_to_rus.py` | v0.2.0, one-off: moves Crimea and Sevastopol from UKR to RUS in the build inputs (two rows of `adm1_plan.csv`, registry cells of RUS and UKR, `code_overrides.csv`), prints "before — after", checks the rest byte for byte; in the repository the inputs are already corrected, a second run stops |
| `scripts/boundaries/fix_registry_unit_types.py` | v0.2.0, one-off: after the move of Crimea and Sevastopol recomputes `unit_type_local` and `unit_type_en` of the UKR row (distinct values of NE `type` and `type_en` over the 25 remaining units; first reproduces the old rows over 27 units and stops if it cannot) and appends `human:V` to `verified_by` of the RUS row; does not touch the RUS types; checks the rest byte for byte; in the repository the registry is already corrected, a second run stops |
| `scripts/boundaries/build_boundaries.py` | the build |
| `scripts/boundaries/validate_boundaries.py` | validation (13 checks; exit code 1 if any of 1–5 and 7–12 fails; 6 is for reference); with the flag `--write-disputed-layer` writes the layer of disputed territories without a country |
| `scripts/boundaries/make_registry_template.py` | auxiliary list of countries for the registry; not used in the build |
| `boundaries/boundary_registry.csv` | registry of build methods by country (edited by hand) |
| `boundaries/adm0_overrides.csv` | table of ADM0 overrides where `ISO_A3_EH == "-99"` (SPEC §4.1) |
| `boundaries/adm1_plan.csv` | v0.2.0: ADM1 plan, 1,578 units of 104 countries (`unit_id`, ISO code, English CLDR name, NE codes, method); from `abf-scratch` `f877a30`, rows `decision = release`. **The plan differs from `f877a30` in exactly two rows**: `RUS-1-35` (Crimea) and `RUS-1-67` (Sevastopol) instead of `UKR-1-43` and `UKR-1-40`, OKATO codes, `match_via = national_code_okato` (edit: `apply_crimea_to_rus.py`) |
| `boundaries/adm1_leftovers.csv` | parts of ADM0 without ADM1 (rule P7(b)): 10 rows from v0.2.0, one added in v0.4.0 (KHM) and two in v0.5.0 (COK, SYC); for reference, not used by the build |
| `boundaries/national_sources_v050.csv` | v0.5.0: the country table of the build (114 countries). The v0.4.0 table with the new countries and the replaced sources. `input_publisher`/`input_product`: the publisher of the file read, where it is not that of the outlines; `outline_*`: url, license and attribution of the outlines then (two records in `meta.json`) |
| `boundaries/adm1_names_v050.csv` | v0.5.0: names and `unit_id` of the new units, one row per source unit |
| `boundaries/adm1_documents_v050.csv` | v0.5.0: the document on the current division of each of the 217 countries with ADM1 |
| `boundaries/adm1_reasons_v050.csv` | v0.5.0: why each of the other 25 territories has no ADM1 |
| `boundaries/adm1_status.csv` | v0.5.0, written by the build: one row per ADM0 unit, with the number of units or the reason for none |
| `boundaries/unit_changes_v050.csv` | v0.5.0, written by the build: ADM1 units that differ from 0.4.0. `area_diff_pct` is the area on which the two outlines do not coincide, as a percentage of the 0.4.0 area |
| `boundaries/code_overrides.csv` | v0.2.0: corrections of CLDR/NE codes and national codes (`mode = national_code`, columns `unit_code`, `code_scheme`: OKATO 35 and 67 for Crimea and Sevastopol); for reference (the plan already reflects them) |
| `boundaries/adm0_patches.csv` | v0.2.0: corrections of ADM0: Adjara to Georgia (three rows in all); the column `from_iso3` is filled in two transfer rows: Crimea and Sevastopol move from UKR to RUS (decision of V, 18 October, SPEC r6 §2.9); only what is listed, no automatic "to the nearest country" |
| `boundaries/name_overrides.csv` | v0.2.0: corrected names (France: 6 rows; `CHN-1-NM` "Inner Mongolia" as in CLDR is the 7th); applied to `name` at all levels |
| `boundaries/contested_areas.csv` | v0.2.0: the "actual control" layer (rows are written by RES; the build does not edit the file; an empty file is allowed). Since v0.5.0 the column `extent`: `whole` rows form the layer (a row that names a whole country gives its ADM0 outline only, without its ADM1 units), `part` rows (a part of a unit) stay in the CSV; `controlled_by` may be empty | |
| `boundaries/code_crosswalk_exact.csv` | table of changed US codes (for reference) |
| `boundaries/holes_whitelist.geojson` | whitelist of ADM0 holes; appears after `--init-whitelist`, goes into git only after it has been reviewed in QGIS |

## Installation (once)

If `pip` is not on PATH (pre-flight §7.6), use `python -m pip`:

```
python -m pip install "geopandas>=1.0" "shapely>=2.0" pyogrio pyarrow pyproj requests
```

## Running (from the repository root, PowerShell)

```
python scripts\boundaries\fetch_boundary_sources.py --sources-dir "D:\GISData\Boundaries\sources"

python scripts\boundaries\build_boundaries.py --sources-dir "D:\GISData\Boundaries\sources" --out-dir "D:\GISData\Boundaries\out\abf-boundaries-v0.2.0" --pov usa

python scripts\boundaries\validate_boundaries.py --out-dir "D:\GISData\Boundaries\out\abf-boundaries-v0.2.0" --sources-dir "D:\GISData\Boundaries\sources" --prev-hashes "D:\GISData\Boundaries\out\abf-boundaries-v0.1.0\unit_hashes.csv"

python scripts\boundaries\make_registry_template.py --sources-dir "D:\GISData\Boundaries\sources" --out boundaries\boundary_registry_template.csv
```

A difference from the commands of SPEC §7: `validate_boundaries.py` requires `--sources-dir` in both runs (not
only for the optional check 6, as SPEC §7 had it, but also for the mandatory check 3, which
needs `ne_10m_lakes`). Earlier, without the flag, the script failed in check 3 with an unclear cause;
now `--sources-dir` is mandatory, and `--help` shows it. Details are in the handoff report,
item 2.

`fetch_boundary_sources.py` does not download the Census files (`cb_2023_us_state_500k.zip`, `cb_2023_us_county_500k.zip`)
or the two Kartverket files itself: if they are missing, the script prints which file is
missing and where to get it, and stops without starting the build. Put the file into `--sources-dir` under
the name the script printed and run `fetch_boundary_sources.py` again (cache: what has already been
downloaded or is already in place is not touched).

The file `holes_whitelist.geojson` is already in git: since v0.2.0 `--init-whitelist` is not needed in a normal run (the flag is only for
recomputing the whitelist after ADM0 changes; it overwrites the file).

### Rule of actual control: Crimea and Sevastopol (SPEC r6 §2.9)

The frame follows the United States point of view, except for whole units of the frame that another recognised state controls and has
included in its own division. At present these are only Crimea and Sevastopol. Two rows of `adm0_patches.csv` with a filled `from_iso3` move
the part of the ADM0 of Ukraine covered by the NE objects `RUS-283` (26,345.1 km²) and `RUS-5482` (749.7 km²) into the ADM0 of Russia: there are no
overlaps and no new holes. ADM1: `RUS-1-35` and `RUS-1-67` (OKATO codes; in ISO 3166-2 these are UA-43 and UA-40 under Ukraine); RUS has 85
units, UKR 25. The claim of Ukraine is recorded in `contested_areas` (`CA-0001`, `CA-0002`). The build stops if
the transferred area does not match the file or the total area of the two countries changes by more than 0.01 km². Check 12 fails
if the points of Simferopol and Sevastopol are not in the ADM0 of RUS (or the point of Adjara is not in GEO).

### Full release sequence of v0.2.0

In v0.2.0 `build_boundaries.py` itself does not write the layer `display/adm0_disputed_unassigned.{parquet,geojson.gz}`
(five disputed territories without a country). `validate_boundaries.py --write-disputed-layer` writes it
from the committed `holes_whitelist.geojson` (nothing is recomputed, the whitelist does not change).
Without it `build_release.py` stops at G4. Order:

0. Before the build: a fresh clone or `git pull` of the `main` branch, then `git status` and `git diff main -- boundaries scripts\boundaries`.
   The files you are going to change must match `main` according to `git diff`, not according to memory of a local copy
   (otherwise other people's changes in `main` are silently reverted).
1. `fetch_boundary_sources.py --sources-dir ...` (cache: files already present are not touched; the four CLDR files are checked by SHA-256).
2. `build_boundaries.py --sources-dir ... --out-dir ...\abf-boundaries-v0.2.0 --pov usa`
3. One validation run that also writes the layer of disputed territories:

```
python scripts\boundaries\validate_boundaries.py --out-dir "D:\GISData\Boundaries\out\abf-boundaries-v0.2.0" --sources-dir "D:\GISData\Boundaries\sources" --prev-hashes "D:\GISData\Boundaries\out\abf-boundaries-v0.1.0\unit_hashes.csv" --write-disputed-layer
```

   In the output: the first line is `wrote display/adm0_disputed_unassigned.* (7 zones, pov=usa)`; check 12 prints the transfer
   `UKR->RUS` for `RUS-283` and `RUS-5482` and three control points; at the end `OVERALL: PASSED`.
4. Result: ten files in `display\` (`adm0`, `adm1`, `adm2`, `contested_areas`, `adm0_disputed_unassigned`; each as `.parquet` and `.geojson.gz`),
   next to them `analysis\`, `meta.json`, `build_log.json`, `validation_report.json/.md`, `unit_hashes.csv`.
5. Comparison with a second environment (optional): compare two `unit_hashes.csv` by `unit_id`, `geom_sha256_16`, `attr_sha256_16`.
   For v0.2.0 the cloud and Windows gave 5,511 matching rows out of 5,511.

(Since v0.4.0 the layer is written by `build_boundaries.py` (SPEC r5 §2.8), and the validation run only validates.)

## What to look at in QGIS after the build

- `boundaries/holes_whitelist.geojson` (after `--init-whitelist`, before putting it into git):
  12 ADM0 holes, each with `label`/`kind`; there must be no `"UNKNOWN -- review in QGIS"`.
- `validation_report.md` in `--out-dir`: checks 1–5 and 7–12 must be `PASSED` (check 1: the tolerance of 0.05 km² applies only to ADM1 pairs of different countries where one is USA/NOR; all pairs > 0.01 km² are listed in the report); check 6 is
  for reference, a list of mismatches does not fail the build. In `validation_report.json`: NE admin-1 islands
  outside ADM0 (check 7), the table of nested units (check 8), ADM1 losses from clipping by country
  (`plan_adm1_clip_losses`), reconciliation with v0.1.0 (check 9, needs `--prev-hashes`), codes and names against CLDR (check 11; one line in the report: `SHN-1-TA`).
- `display/adm1.parquet` and `analysis/NOR_adm1_inndelingsbase_20260101.parquet`: the border of Norway
  with its neighbours (Sweden, Finland, Russia) and Svalbard.
- `display/adm1.parquet` and `analysis/USA_adm1_cb2023_500k.parquet`: the border of the United States with Canada and Mexico.

## Repeatability (SPEC §8)

A repeated run of `build_boundaries.py` in the same environment must give a byte-identical
`unit_hashes.csv`. Byte identity between the executor's cloud and Windows is not required
(different GEOS versions): it is enough that the set of `unit_id` matches and the area of each unit is within
0.01 %.

## `.gitignore`

The `*.geojson` block keeps geometry out of git, which is correct (SPEC requires that geometry is not committed), but it
also excludes `boundaries/holes_whitelist.geojson`, which SPEC §6 explicitly requires to be committed
after approval. Add one line next to the existing `!public/**/*.geojson`:

```
!boundaries/holes_whitelist.geojson
```

The block does not affect `boundary_registry.csv` and `adm0_overrides.csv`: `.csv` is not excluded anywhere, they
are committed as ordinary text files.
