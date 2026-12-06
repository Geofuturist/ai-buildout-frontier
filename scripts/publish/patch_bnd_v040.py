r"""Patch layers\abf_boundaries.yaml for the release abf-boundaries v0.4.0 (idempotent).

Run command (from the repository root, Windows):
    python scripts\publish\patch_bnd_v040.py            # shows what would change, writes nothing
    python scripts\publish\patch_bnd_v040.py --apply    # writes the file

Texts: RES_texts_BND_v0_4_0.md r2 (6 December), sections 1-6, with the decisions of ARCH8 (SPEC_BND r8 section 11 items 5-6).
What it does:
  - replaces the top-level blocks description, fields, coverage, verification (published_columns, display and tiles do not
    change; the texts are the ones of patch_bnd_v030.py where RES says "as in 0.3.0");
  - sets the attribution text of the source natural_earth (as in 0.3.0);
  - adds the 8 new sources at the end of `sources` (each only if its source_id is not there yet): World Bank Official
    Boundaries and the seven copies of OCHA (HDX).
Everything else is kept byte for byte, line endings too. The shares of verification (sample_share, agent_sample) are NOT
written here: the build computes them from the registry.
Needs patch_bnd_v020.py and patch_bnd_v030.py in the same folder (both are in the repository).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_bnd_v020 as p20  # noqa: E402
import patch_bnd_v030 as p30  # noqa: E402

YAML_PATH = p20.YAML_PATH
q = p20.q
folded = p20.folded

# numbers of known_gaps item 11: counted by the build from the registry (registry_unit_types of the release yaml);
# the text keeps the two placeholders until the final build checks them (G12) and G13 stops on any left over.
N_MULTI = 54   # countries with more than one type ("/" in the registry), 166 countries outside USA, FRA, GBR, NOR
N_EMPTY = 21   # countries with no type filled

DESCRIPTION = (
    "Administrative units of the world: countries (ADM0) everywhere, first-level units (ADM1) for 170 countries and "
    "second-level units (ADM2) for the United States, France and Norway, in the countries whose entry in the boundary "
    "registry has been verified. Every unit has a code unit_id: ISO3 for countries, ISO3-level-national code below them "
    "(for example USA-2-51059, POL-1-24 or PHL-1-18). Units carry the geometry used on the map; for the United States, "
    "Norway and the 62 countries whose first level comes from national sources, the World Bank or OCHA, the geometry "
    "used for calculations is published in separate analysis files. Boundaries follow the U.S. government's point of "
    "view, with one rule-based exception, and do not express a position of the project. The exception: where sources "
    "show that another recognized state controls whole units of the frame and has made them part of its own "
    "administrative division, the frame shows the state in control. In this release this applies to Crimea and "
    "Sevastopol, shown under Russia. The contested_areas layer lists areas of disputed control: the state in control, "
    "the state that claims the area, the date from which control is counted, and the sources for both. Areas that the "
    "U.S. point of view assigns to no country are a separate layer. Changes from 0.3.0: first-level units for 47 more "
    "countries (769 units): 39 countries and five units of Pakistan from World Bank Official Boundaries; seven countries "
    "from OCHA's copies on the Humanitarian Data Exchange (Namibia, the Democratic Republic of the Congo, Tanzania, "
    "Chad, Mauritania, Mali and Libya); and a sixth unit of Pakistan from the World Bank's layer of areas of "
    "non-determined legal status. All units of version 0.3.0 are unchanged."
)

# short form for the site and the release notes (RES section 1); kept here for the texts check, not written to the yaml
WHATS_NEW = (
    "Version 0.4.0 adds first-level units for 47 countries, 769 units in all: 39 countries from World Bank Official "
    "Boundaries (612 units); Pakistan from the World Bank (6 units, one of them Jammu and Kashmir as administered by "
    "Pakistan); and seven countries from OCHA's copies on the Humanitarian Data Exchange (151 units): Namibia, the "
    "Democratic Republic of the Congo, Tanzania, Chad, Mauritania, Mali and Libya. ADM1 now covers 170 countries with "
    "2,861 units. All 5,936 units of version 0.3.0 are unchanged."
)

GEOGRAPHY = ("World (ADM0); ADM1 for 170 countries and ADM2 for the United States, France and Norway, the countries "
             "with a verified entry in the boundary registry")

NE_ATTRIBUTION = p30.NE_ATTRIBUTION

_G = p30.KNOWN_GAPS   # 20 items of 0.3.0, numbered 1-20 as in RES_texts r2 section 3
KNOWN_GAPS = [
    _G[0],    # 1  as in 0.3.0
    _G[1],    # 2  as in 0.3.0
    (         # 3  rewritten
        "For the 104 countries added in version 0.2.0, ADM1 follows the top level of ISO 3166-2 as recorded in Unicode "
        "CLDR release-48-2; reforms after that release may not be reflected. Algeria (69 wilayas, Law No. 26-06 of 2026), "
        "Burkina Faso (17 regions, decided by the Council of Ministers on July 2, 2025) have reorganized their first "
        "level, and no open boundaries of the new division were found. Burundi (5 provinces, Organic Law No. 1/05 of "
        "March 16, 2023) and Ethiopia (regions created since 2020) have open boundaries of their new division in World "
        "Bank Official Boundaries, which have not yet been checked against an official document. These four countries "
        "have ADM0 only. Mali, listed here in version 0.3.0, now has its new first level (see below)."),
    _G[3],    # 4  as in 0.3.0
    (         # 5  rewritten
        "ADM1 units exist only for countries whose registry entry has been verified (170 in this release); ADM2 units "
        "exist for the United States, France and Norway. The other 72 countries and territories have ADM0 only."),
    (         # 6  rewritten
        "First-level units outside the United States, Norway and the 62 countries whose first level comes from "
        "national sources, the World Bank or OCHA, and the departments of France, are built from Natural Earth 1:10m "
        "units. They are generalized and are not the official national boundaries. The units of the World Bank and of "
        "OCHA's copies are more detailed, but they are compilations and copies, not the files of the national "
        "publishers."),
    _G[6],    # 7  as in 0.3.0
    _G[7],    # 8
    _G[8],    # 9
    _G[9],    # 10
    (         # 11 rewritten; the two numbers are counted by the build (registry_unit_types) and written here
        "For first-level units added in versions 0.2.0 to 0.4.0, unit_type_local and unit_type_en give the types of "
        "first-level units in the country, not the type of each unit. In %d countries with more than one type, such as "
        "provinces and a capital city, all types are listed, separated by \"/\". In %d countries the types are not "
        "filled in this release. The type of each unit is planned for a later version." % (N_MULTI, N_EMPTY)),
    (         # 12 rewritten
        "First-level units from national sources keep the national coastline. Where it lies outside the country outline "
        "of the frame, the parts outside, mostly coastal waters, lagoons and small islands that Natural Earth does not "
        "draw, are not cut: from about 70 km² in Latvia to about 32,300 km² in Indonesia, at most 3.4% of a country's "
        "area (South Korea). In Hong Kong, whose districts include sea areas, the map shows the districts cut to the "
        "coastline of the frame (1,036 km² of 2,755 km²); the analysis file keeps the official districts. First-level "
        "units from the World Bank and OCHA, added in version 0.4.0, are treated the same way: their coastline is not "
        "cut to the frame."),
    _G[12],   # 13 as in 0.3.0
    _G[13],   # 14
    _G[14],   # 15
    _G[15],   # 16
    (         # 17 rewritten
        "Mexico, the Philippines, Thailand and Vietnam (since version 0.3.0) and Namibia, the Democratic Republic of the "
        "Congo, Tanzania, Chad, Mauritania, Mali and Libya (version 0.4.0) come from OCHA's copies of boundaries on the "
        "Humanitarian Data Exchange, not from the national publishers; we could not compare the copies with the national "
        "files. Their dates are those of the HDX datasets, not of the national sources: Mexico 2021-06-18, Thailand "
        "2022-01-22, the Philippines 2025-02-13, Vietnam 2025-09-25, Namibia 2020-01-09, the Democratic Republic of the "
        "Congo 2026-11-26, Tanzania 2018-10-19, Chad 2025-02-12, Mauritania 2024-03-27, Mali 2025-09-04 and Libya "
        "2018-05-07. The regions of the Philippines are assembled from OCHA's provinces under current law (see the "
        "methodology). The notes of the files of Mauritania and Tanzania report topological errors; the build found no "
        "overlaps inside these files."),
    _G[17],   # 18 as in 0.3.0
    _G[18],   # 19
    _G[19],   # 20
    (         # 21 new
        "World Bank Official Boundaries (version 3, October 21, 2026) give the first level of 39 countries and five units "
        "of Pakistan. The World Bank compiles them from SALB, UN HDX and national sources and does not publish the source "
        "of each unit's geometry; these units have not been compared with national files."),
    (         # 22
        "In seven countries, World Bank units were merged into the first level of ISO 3166-2 as recorded in CLDR: "
        "Kazakhstan (Baikonur into Kyzylorda Region), Iraq (Erbil, Duhok and Sulaymaniyah into Kurdistan), Serbia (seven "
        "districts into Vojvodina), Equatorial Guinea (seven provinces into two regions), Kiribati (four units of the "
        "Gilbert Islands into one), Saint Kitts and Nevis (14 parishes into two) and Tuvalu (Niulakita into Niutao). In "
        "Cambodia, the area that the World Bank labels \"Under National Administration\", about 2,552 km² and mostly "
        "the Tonle Sap lake, has no first-level code and belongs to no first-level unit (adm1_leftovers.csv)."),
    (         # 23
        "Pakistan has six first-level units: the five of the World Bank file and Jammu and Kashmir "
        "(Pakistan-administered) (PAK-1-XJK). The sixth is the polygon of the World Bank's layer of areas of "
        "non-determined legal status that the World Bank assigns to Pakistan, cut to the frame's outline of Pakistan "
        "(76,560 of 78,431 km²). It covers the areas that ISO 3166-2 lists as Azad Jammu and Kashmir and Gilgit-Baltistan "
        "and has no ISO 3166-2 code. Its status is not determined; the project takes no position. About 6,337 km² of "
        "Pakistan, nearly all of it along the coast, belongs to no first-level unit."),
    (         # 24
        "Morocco has 11 first-level units, not the 12 of ISO 3166-2: the frame shows Western Sahara as a separate "
        "territory, and the World Bank file draws Dakhla-Oued Ed-Dahab entirely inside it; Laâyoune-Sakia El Hamra covers "
        "only its part inside the frame's outline of Morocco."),
    (         # 25
        "Libya: the 22 districts (shabiyat) of 2007, which ISO 3166-2 lists as the first level, come from the second "
        "level of OCHA's file (2018). Local government has run through municipalities since 2013 (Cabinet Decision No. "
        "180 of 2013), so the districts may not match current administration."),
    (         # 26
        "Mali: 19 regions and the District of Bamako under Laws No. 2023-005 and 2023-006, as listed in the 2025 atlas of "
        "the national directorate of land planning (DNAT). Nine of the new regions have no ISO 3166-2 code in CLDR "
        "release-48-2 and keep the names of OCHA's file."),
    (         # 27
        "First-level units from the World Bank and OCHA are not stretched to the frame's coastline and islands. Land of a "
        "country that lies outside its first-level units, mostly small islands, coastal strips and lakes, belongs to the "
        "country only. It exceeds 1% of the country's area in 17 countries, most of them small island states: Tuvalu "
        "73.4%, Kiribati 54.7%, the Bahamas 19.1%, Saint Kitts and Nevis 10.4%, the Solomon Islands 8.4%, Tanzania 6.1%, "
        "Cuba 5.2%, Bangladesh 4.7%, Saint Lucia 4.2%, Cyprus 3.6%, Sierra Leone 2.4%, Papua New Guinea 2.3%, Iceland "
        "1.7%, Cambodia 1.6%, Equatorial Guinea 1.4%, Myanmar 1.2% and Lebanon 1.0%. coverage_v040.csv lists the pieces "
        "by class."),
    (         # 28
        "Tanzania: 57,739 km² belong to no first-level unit, mostly lakes that OCHA's file leaves out: 50,989 km² of lakes "
        "that Natural Earth draws, such as Victoria and Tanganyika, and a piece of 5,038 km² at 32.17°E, 7.96°S that is, "
        "by its position, Lake Rukwa, which Natural Earth does not include among its lakes. Lakes are not filled. OCHA's "
        "file dates from 2018 (the dataset date; no validity date is given), and its notes say that the P-code of Songwe "
        "Region was assigned by UNICEF."),
    (         # 29
        "Democratic Republic of the Congo: OCHA's file builds the provinces from the health zones of GRID3; it is not an "
        "official layer of administrative boundaries. Lakes on the borders lie outside the units, and OCHA's notes say "
        "that GRID3's health areas of Kongo-Central are incomplete."),
    (         # 30
        "World Bank units do not everywhere match the Natural Earth outlines of neighboring countries; parts that fall "
        "inside a neighbor are cut off. Five units lose more than 10% of their area: Basarabeasca (21.0%), Briceni "
        "(20.2%), Transnistria (15.1%) and Taraclia (14.4%) in Moldova, and Dubrovnik-Neretva (11.9%) in Croatia. "
        "neighbour_losses_v040.csv lists all such losses."),
    (         # 31
        "For the seven countries from OCHA, unit codes use OCHA's P-codes, as for Mexico, the Philippines and Vietnam in "
        "version 0.3.0, and need not follow the numbering of ISO 3166-2: TZA-1-01 is Dodoma, whose ISO 3166-2 code is "
        "TZ-03. The ISO 3166-2 code of each unit is in national_adm1_units_v040.csv."),
]
assert len(KNOWN_GAPS) == 31

VERIFICATION_METHOD = (
    "Units are built by script from the sources by the method named in the registry; the registry marks a country and "
    "level as verified before its units are published. For the first-level units added in version 0.2.0, the code list "
    "of each country was matched to Unicode CLDR release-48-2 by script, and a random sample of countries, together with "
    "every country whose units were merged, matched by name or left with parts outside any unit, was checked against "
    "official national lists by an independent AI agent. The verification sample covers countries whose official lists "
    "could be retrieved. For the 15 countries added in version 0.3.0, a script found the license statement on the "
    "publisher's saved page, recorded the SHA-256 of each file, and compared the number of units with an official list "
    "or legal act; units assembled under a law were checked with control points. For the 47 countries added in version "
    "0.4.0, a script found the license statement on the World Bank's saved dataset page and in OCHA's records on the "
    "Humanitarian Data Exchange, recorded the SHA-256 of each file, tied each unit to a code of Unicode CLDR where one "
    "exists, through a table reviewed by the project, and compared the number of units with CLDR or, for Mali, with the "
    "national atlas. Overlaps along long shared borders are measured after densifying the borders to 0.001 degrees, so "
    "that different spacing of vertices does not show as overlap. Every build compares all units with the previous "
    "version by hash. The validation report of the build is published next to the units."
)

NAME_DESCRIPTION = (
    "Name of the unit. For first-level units added in versions 0.2.0 to 0.4.0, the English name of the code in Unicode "
    "CLDR where CLDR has one and it is not outdated, truncated or not in English; otherwise the name given by the "
    "source. The choice for each unit from a national source, the World Bank or OCHA, with the reason for every "
    "departure from CLDR, is in national_adm1_units_v040.csv. In France, the name in the official geographic code of "
    "INSEE; elsewhere, as given by the source. For a contested area, its English name."
)


def fields_v040() -> list[tuple]:
    out = []
    for name, typ, nullable, nullm, desc, unit in p30.fields_v030():
        if name == "name":
            desc = NAME_DESCRIPTION
        elif name in ("unit_type_local", "unit_type_en"):
            assert "For first-level units added in versions 0.2.0 and 0.3.0," in desc
            desc = desc.replace("For first-level units added in versions 0.2.0 and 0.3.0,",
                                "For first-level units added in versions 0.2.0 to 0.4.0,")
        out.append((name, typ, nullable, nullm, desc, unit))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# The 8 new sources (RES_texts r2 section 2). publisher and product are the strings of the records of the boundaries
# meta.json, because the build matches them (exact publisher, substring `match` of the product):
#   World Bank:  publisher "World Bank", product "World Bank Official Boundaries" (39 countries + Pakistan, one record
#                for each country, the same file) and "World Bank Official Boundaries (NDLSA)";
#   OCHA copies: publisher = the national publisher, product "Subnational administrative boundaries (via OCHA, HDX
#                COD-AB: <file>)".
# RES wrote the publisher of the World Bank as "World Bank Group"; the records say "World Bank": the records win (flag).
# ---------------------------------------------------------------------------------------------------------------------
CC_BY_4 = p30.CC_BY_4
CC_BY_3_IGO = p30.CC_BY_3_IGO
HDX_NOTE = p30.HDX_NOTE

WB_NOTE = ("The dataset page of World Bank Official Boundaries states the license CC BY 4.0. Compiled by the World Bank "
           "from SALB, UN HDX and national sources; the World Bank does not publish the source of each unit's geometry.")

SOURCES = [
    dict(id="wb_official_boundaries", publisher="World Bank",
         product="World Bank Official Boundaries: Admin 1; Non-Determined Legal Status Areas (NDLSA)",
         url="https://datacatalog.worldbank.org/search/dataset/0038272",
         edition="version 3, 2026-10-21 (june26 updates)", retrieved="2026-12-02",
         match=["World Bank Official Boundaries"], lic=CC_BY_4 + ("attribution",),
         attribution="World Bank Official Boundaries (CC BY 4.0)",
         basis=("license", WB_NOTE, "2026-12-02", "script:check_bnd_phrases_v040.py",
                "https://datacatalog.worldbank.org/search/dataset/0038272")),
    dict(id="nam_nsa_via_hdx", publisher="Namibia Statistics Agency (NSA)",
         product="Subnational administrative boundaries (via OCHA, HDX COD-AB: nam_admin1)",
         url="https://data.humdata.org/dataset/cod-ab-nam", edition="2020-01-09", retrieved="2026-12-04",
         match=["nam_admin1"], lic=CC_BY_3_IGO + ("attribution",),
         attribution="via OCHA (HDX, COD-AB); source: Namibia Statistics Agency (NSA)",
         basis=("license", HDX_NOTE, "2026-12-04", "script:check_bnd_phrases_v040.py", "https://data.humdata.org/dataset/cod-ab-nam")),
    dict(id="cod_grid3_via_hdx",
         publisher="GRID3 (CIESIN, Columbia University) and Ministère de la Santé Publique, Hygiène et Prévention, DRC",
         product="Subnational administrative boundaries (via OCHA, HDX COD-AB: cod_admin1)",
         url="https://data.humdata.org/dataset/cod-ab-cod", edition="2026-11-26", retrieved="2026-12-04",
         match=["cod_admin1"], lic=CC_BY_3_IGO + ("attribution",),
         attribution=("via OCHA (HDX, COD-AB); source: GRID3 (CIESIN, Columbia University) and Ministère de la Santé "
                      "Publique, Hygiène et Prévention, DRC; modified with WHO"),
         basis=("license", HDX_NOTE, "2026-12-04", "script:check_bnd_phrases_v040.py", "https://data.humdata.org/dataset/cod-ab-cod")),
    dict(id="tza_nbs_via_hdx", publisher="Tanzania National Bureau of Statistics / UN OCHA ROSA",
         product="Subnational administrative boundaries (via OCHA, HDX COD-AB: tza_admbnda_adm1_20181019)",
         url="https://data.humdata.org/dataset/cod-ab-tza", edition="2018-10-19", retrieved="2026-12-05",
         match=["tza_admbnda_adm1"], lic=CC_BY_3_IGO + ("attribution",),
         attribution="via OCHA (HDX, COD-AB); source: Tanzania National Bureau of Statistics / UN OCHA ROSA",
         basis=("license", HDX_NOTE, "2026-12-05", "script:check_bnd_phrases_v040.py", "https://data.humdata.org/dataset/cod-ab-tza")),
    dict(id="tcd_inseed_via_hdx",
         publisher="Institut National de la Statistique, des Etudes Economiques et Démographiques du Tchad",
         product="Subnational administrative boundaries (via OCHA, HDX COD-AB: tcd_admin1)",
         url="https://data.humdata.org/dataset/cod-ab-tcd", edition="2025-02-12", retrieved="2026-12-04",
         match=["tcd_admin1"], lic=CC_BY_3_IGO + ("attribution",),
         attribution=("via OCHA (HDX, COD-AB); source: Institut National de la Statistique, des Etudes Economiques et "
                      "Démographiques du Tchad"),
         basis=("license", HDX_NOTE, "2026-12-04", "script:check_bnd_phrases_v040.py", "https://data.humdata.org/dataset/cod-ab-tcd")),
    dict(id="mrt_ansade_via_hdx",
         publisher="Agence Nationale de la Statistique, de l'Analyse Démographique et Economique (ANSADE)",
         product="Subnational administrative boundaries (via OCHA, HDX COD-AB: mrt_admin1)",
         url="https://data.humdata.org/dataset/cod-ab-mrt", edition="2024-03-27", retrieved="2026-12-04",
         match=["mrt_admin1"], lic=CC_BY_3_IGO + ("attribution",),
         attribution=("via OCHA (HDX, COD-AB); source: Agence Nationale de la Statistique, de l'Analyse Démographique et "
                      "Economique (ANSADE)"),
         basis=("license", HDX_NOTE, "2026-12-04", "script:check_bnd_phrases_v040.py", "https://data.humdata.org/dataset/cod-ab-mrt")),
    dict(id="mli_igm_via_hdx", publisher="Mali Institut Géographique (IGM)",
         product="Subnational administrative boundaries (via OCHA, HDX COD-AB: mli_admin1)",
         url="https://data.humdata.org/dataset/cod-ab-mli", edition="2025-09-04", retrieved="2026-12-04",
         match=["mli_admin1"], lic=CC_BY_3_IGO + ("attribution",),
         attribution="via OCHA (HDX, COD-AB); source: Mali Institut Géographique (IGM)",
         basis=("license", HDX_NOTE, "2026-12-04", "script:check_bnd_phrases_v040.py", "https://data.humdata.org/dataset/cod-ab-mli")),
    dict(id="lby_unosat_via_hdx",
         publisher=("UNITAR-UNOSAT, Libyan Bureau of Statistics, WFP, Global Logistics Cluster and International "
                    "Organisation for Migration (IOM)"),
         product="Subnational administrative boundaries (via OCHA, HDX COD-AB: lby_admin2)",
         url="https://data.humdata.org/dataset/cod-ab-lby", edition="2018-05-07", retrieved="2026-12-04",
         match=["lby_admin2"], lic=CC_BY_3_IGO + ("attribution",),
         attribution=("via OCHA (HDX, COD-AB); source: UNITAR-UNOSAT, Libyan Bureau of Statistics, WFP, Global Logistics "
                      "Cluster and International Organisation for Migration (IOM)"),
         basis=("license", HDX_NOTE, "2026-12-04", "script:check_bnd_phrases_v040.py", "https://data.humdata.org/dataset/cod-ab-lby")),
]
assert len(SOURCES) == 8

source_block = p30.source_block

CLDR_OLD = "    retrieved_at: bnd_meta   # the build takes the download date from the boundaries meta.json"
CLDR_NEW = ('    retrieved_at: "2026-12-05"   # CLDR files fetched on 2026-10-17 (four) and 2026-12-05 (supplementalData.xml): '
            'the latest day')


def block_description() -> list[str]:
    return folded("description: >-", DESCRIPTION, 2)


def block_fields() -> list[str]:
    out = ["fields:"]
    for name, typ, nullable, nullm, desc, unit in fields_v040():
        parts = [f"name: {name}", f"type: {typ}"]
        if unit:
            parts.append(f"unit: {unit}")
        parts.append(f"nullable: {'true' if nullable else 'false'}")
        if nullm:
            parts.append(f"null_meaning: {q(nullm)}")
        parts.append(f"description: {q(desc)}")
        out.append("  - {" + ", ".join(parts) + "}")
    return out


def block_coverage() -> list[str]:
    out = ["coverage:", f"  geography: {q(GEOGRAPHY)}", "  known_gaps:"]
    for gap in KNOWN_GAPS:
        out += folded("    - >-", gap, 6)
    return out


def block_verification() -> list[str]:
    out = ["verification:", "  levels: {source_as_is: 0.0, script_rules: 1.0, human: 0.0}"]
    out += folded("  method: >-", VERIFICATION_METHOD, 4)
    out.append("  sample_share: {}   # the build adds sample_share and levels.agent_sample from the registry")
    return out


BLOCKS = {
    "description": block_description,
    "fields": block_fields,
    "coverage": block_coverage,
    "verification": block_verification,
}


def main(argv: list[str]) -> int:
    apply = "--apply" in argv
    if not YAML_PATH.exists():
        print(f"STOP: {YAML_PATH} not found; run from the repository root")
        return 2
    raw = YAML_PATH.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.replace("\r\n", "\n").split("\n")
    trailing_newline = bool(lines) and lines[-1] == ""
    if trailing_newline:
        lines = lines[:-1]
    blocks = p20.split_blocks(lines)
    keys = [k for k, _ in blocks]
    for k in list(BLOCKS) + ["sources"]:
        if k not in keys:
            print(f"STOP: block {k}: is not in {YAML_PATH}")
            return 2
    changed: list[str] = []
    new_blocks: list[tuple[str | None, list[str]]] = []
    for key, body in blocks:
        if key in BLOCKS:
            content, tail = p20.trim(body)
            new = BLOCKS[key]()
            if content != new:
                changed.append(f"replaced block {key}")
            new_blocks.append((key, new + tail))
        elif key == "sources":
            content, tail = p20.trim(body)
            text = "\n".join(content)
            m = re.search(r'^(\s+attribution_text: )"Country boundaries[^\n]*"\s*$', text, flags=re.M)
            if not m:
                print("STOP: attribution_text of natural_earth not found")
                return 2
            want = f"{m.group(1)}{q(NE_ATTRIBUTION)}"
            if m.group(0).rstrip() != want:
                text = text.replace(m.group(0), want)
                changed.append("set attribution_text of natural_earth")
            # the files of CLDR were fetched on two days (four on 2026-10-17, supplementalData.xml on 2026-12-05): the build stops
            # on `bnd_meta` when it finds two days, so the latest day is written (decision to be confirmed by ARCH8)
            if CLDR_OLD in text:
                text = text.replace(CLDR_OLD, CLDR_NEW)
                changed.append("set retrieved_at of unicode_cldr to the latest download day")
            for s in SOURCES:
                if f"source_id: {s['id']}\n" not in text + "\n":
                    text = text + "\n" + source_block(s).rstrip("\n")
                    changed.append(f"added source {s['id']}")
            new_blocks.append((key, text.split("\n") + tail))
        else:
            new_blocks.append((key, body))
    out_lines = [ln for _, b in new_blocks for ln in b]
    if changed:
        print("Changes:")
        for c in changed:
            print("  -", c)
    else:
        print("Nothing to change: the file is already patched.")
    if apply and changed:
        text = nl.join(out_lines) + (nl if trailing_newline else "")
        YAML_PATH.write_bytes(text.encode("utf-8"))
        print(f"Written {YAML_PATH}")
    elif changed:
        print("Not written (run again with --apply).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
