r"""Patch content\methodology.md for abf-boundaries v0.4.0 (idempotent). Texts: RES_texts_BND_v0_4_0.md r2, section 7.

Run command (from the repository root, Windows):
    python scripts\publish\patch_methodology_bnd_v040.py             # shows what would change, writes nothing
    python scripts\publish\patch_methodology_bnd_v040.py --apply     # writes the file

Replaces the whole section "Administrative boundaries · ADM0, ADM1, ADM2" and the bullet "Boundaries" of "Known limitations".
The section is made from the text of version 0.3.0 (patch_methodology_bnd_v030.py, which must be in the same folder) with the
edits of RES section 7: three rows of the table, three new bullets after "Units defined by law", a sentence at the end of
"Unit codes" and of "Checks run at every build", the bullets "What may be out of date" and "License". The rest of the file is
kept byte for byte, line endings too.
Also replaced, after the release (RES_texts_BND_v0_4_0.md r3 section 11.1, 13.12): the bullets "Fitting national data to the
frame" and "Two geometries", which still named only the 15 national first levels; they now name the World Bank and OCHA files.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_methodology_bnd_v030 as m30  # noqa: E402

PATH = m30.PATH
HEADING = m30.HEADING
bullet = m30.bullet
wrap_tail = m30.wrap_tail
_bullet_span = m30._bullet_span

TABLE_ROWS = """  | 39 countries | 612 units: the top level of ISO 3166-2 | — | World Bank Official Boundaries, CC BY 4.0; as is or merged; codes and names from Unicode CLDR |
  | Pakistan | 6: 4 provinces, Islamabad Capital Territory and Jammu and Kashmir (Pakistan-administered) | — | World Bank Official Boundaries, with its layer of areas of non-determined legal status |
  | 7 countries | 151 units: Namibia 14, DR Congo 26, Tanzania 31, Chad 23, Mauritania 15, Mali 20, Libya 22 | — | national sources via OCHA (HDX), CC BY 3.0 IGO |
"""
LAST_OLD_ROW = "  | Vietnam | 34 provinces and cities | — | via OCHA (HDX), CC BY 3.0 IGO |\n"

NEW_BULLETS = "".join(bullet(t) for t in [
    "**World Bank boundaries.** For 39 countries and Pakistan, the first level comes from World Bank Official Boundaries "
    "(CC BY 4.0). The World Bank compiles them from the UN's Second Administrative Level Boundaries (SALB), the "
    "Humanitarian Data Exchange and national sources and does not publish the source of each unit's geometry. Each unit "
    "is tied to a code of ISO 3166-2 in Unicode CLDR through a table the project reviewed; where the World Bank divides a "
    "country more finely than that first level, its units are merged, for example the districts of Vojvodina in Serbia. "
    "The countries were chosen where the World Bank's units match the first level of CLDR or of a more recent legal act.",
    "**Pakistan.** The World Bank's units of Pakistan do not include Azad Jammu and Kashmir and Gilgit-Baltistan. The "
    "project adds as a sixth unit the area that the World Bank's layer of areas of non-determined legal status assigns to "
    "Pakistan, named Jammu and Kashmir (Pakistan-administered), with no ISO 3166-2 code. This follows the World Bank's "
    "treatment and takes no position on the status of the area.",
    "**Islands and lakes.** World Bank and OCHA units are not stretched to the frame's coastline: small islands, coastal "
    "strips and lakes that the frame draws outside them belong to the country but to no first-level unit. In small island "
    "states this is a large share of the area; where it exceeds 1% of a country, the pieces are listed in "
    "coverage_v040.csv.",
])

CODES_TAIL = wrap_tail(
    "For World Bank units, the code ends with the ISO 3166-2 suffix (`KAZ-1-43` is Kyzylorda Region). For the countries "
    "from OCHA's copies, it ends with OCHA's P-code, which need not follow ISO numbering (`TZA-1-01` is Dodoma, ISO "
    "TZ-03). Jammu and Kashmir (Pakistan-administered) is `PAK-1-XJK`.")

CHECKS_TAIL = wrap_tail(
    "Along long shared borders, the two lines may carry vertices at different spacing; measured as they are, they show "
    "slivers of false overlap. Before measuring an overlap that fails the limit, the build therefore adds vertices to both "
    "lines every 0.001 degrees and measures again; in this release one pair passed only after that (Kazakhstan and "
    "Russia, 0.056 km² before, 0.00005 km² after), while a test with a real overlap of 0.121 km² still fails.")

OUT_OF_DATE = bullet(
    "**What may be out of date.** For the 104 countries added in version 0.2.0, ADM1 follows the top level of ISO 3166-2 "
    "as recorded in Unicode CLDR release-48-2; reforms after that release may not be reflected. National first levels and "
    "the copies of the World Bank and OCHA are as of the dates of their files. Algeria and Burkina Faso reorganized their "
    "first level, and no open boundaries of the new division were found; the World Bank's boundaries of the new first "
    "level of Burundi and Ethiopia are not yet checked against an official document. They show national borders only, "
    "like the other countries and territories without a checked first level. An outdated division on a site about "
    "checkable data would be worse than none.")

FITTING = bullet(
    "**Fitting national data to the frame.** National, World Bank and OCHA boundaries are fitted to the frame along land "
    "borders with neighbors only, within about 11 km of the border. The coastline stays as in the source.")

TWO_GEOMETRIES = bullet(
    "**Two geometries.** Calculations use each source at full resolution: for the United States, the Census 1:500,000 "
    "files; for Norway, the 15 countries with national first levels and the 47 countries from the World Bank and OCHA, "
    "the source files, published as analysis files. The map shows a version simplified with a tolerance of 0.0005 "
    "degrees, about 50 m; no unit changes its area by more than 2%. Indonesia is not simplified further: the source is "
    "already generalized. Both geometries carry the same unit codes, so what you see is what we counted on. The "
    "subdivisions of the other countries come from Natural Earth and are generalized: they are not the official "
    "national boundaries.")

LICENSE_OLD = "the State Land Service of Latvia (CC BY 4.0), Luxembourg (CC0)"
LICENSE_NEW = "the State Land Service of Latvia (CC BY 4.0), World Bank Official Boundaries (CC BY 4.0), Luxembourg (CC0)"

BULLET = bullet(
    "**Boundaries** outside the United States, Norway and 62 countries with national sources or World Bank and OCHA "
    "compilations are generalized at 1:10 million; first levels of 104 countries follow CLDR release-48-2, which may miss "
    "later reforms. 72 countries and territories have national borders only. National files keep their own coastlines and "
    "the islands they claim; World Bank and OCHA units leave small islands and lakes outside, most visibly in small island "
    "states. In Indonesia, narrow gaps remain between provinces. Crimea and Sevastopol are shown under Russia, the state "
    "in control, by a stated rule; Ukraine's claim is in the layer contested_areas.")


def make_section() -> str:
    s = m30.make_section(False)
    # 1. three rows of the table after the row of Vietnam
    assert LAST_OLD_ROW in s, "row of Vietnam not found"
    s = s.replace(LAST_OLD_ROW, LAST_OLD_ROW + TABLE_ROWS)
    # 2. three bullets after "Units defined by law"
    i, j = _bullet_span(s, "- **Units defined by law.**")
    s = s[:j] + NEW_BULLETS + s[j:]
    # 3. unit codes: sentences appended
    i, j = _bullet_span(s, "- **Unit codes.**")
    s = s[:j] + CODES_TAIL + s[j:]
    # 4. checks: sentences appended
    i, j = _bullet_span(s, "- **Checks run at every build.**")
    s = s[:j] + CHECKS_TAIL + s[j:]
    # 5. what may be out of date
    i, j = _bullet_span(s, "- **What may be out of date.**")
    s = s[:i] + OUT_OF_DATE + s[j:]
    # 6a. fitting national data and two geometries (RES r3 section 11.1)
    i, j = _bullet_span(s, "- **Fitting national data to the frame.**")
    s = s[:i] + FITTING + s[j:]
    i, j = _bullet_span(s, "- **Two geometries.**")
    s = s[:i] + TWO_GEOMETRIES + s[j:]
    # 6. license: one name inserted (the text is wrapped: look for the words in the unwrapped bullet)
    i, j = _bullet_span(s, "- **License.**")
    flat = re.sub(r"\n  ", " ", s[i:j])
    assert LICENSE_OLD in flat, "license list not found"
    s = s[:i] + bullet(flat[2:].replace(LICENSE_OLD, LICENSE_NEW).rstrip("\n")) + "\n" + s[j:]   # the section ends with a blank line
    return s


def main(argv: list[str]) -> int:
    apply = "--apply" in argv
    if not PATH.exists():
        print(f"STOP: {PATH} not found; run from the repository root")
        return 2
    raw = PATH.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")
    changed: list[str] = []

    m = re.search(rf"^{re.escape(HEADING)}\n.*?(?=^## )", text, flags=re.S | re.M)
    if not m:
        print(f"STOP: section {HEADING!r} not found")
        return 2
    new_section = make_section()
    if m.group(0) != new_section:
        text = text[:m.start()] + new_section + text[m.end():]
        changed.append("replaced section Administrative boundaries")

    m = re.search(r"^- \*\*Boundaries\*\*.*?(?=^- \*\*|^\n|^## )", text, flags=re.S | re.M)
    if not m:
        print("STOP: bullet '- **Boundaries**' of Known limitations not found")
        return 2
    if m.group(0) != BULLET:
        text = text[:m.start()] + BULLET + text[m.end():]
        changed.append("replaced bullet Boundaries of Known limitations")

    if not changed:
        print("Nothing to change: the file is already patched.")
        return 0
    print("Changes:")
    for c in changed:
        print("  -", c)
    if apply:
        PATH.write_bytes(text.replace("\n", nl).encode("utf-8"))
        print(f"Written {PATH}")
    else:
        print("Not written (run again with --apply).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
