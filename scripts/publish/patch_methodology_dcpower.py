r"""Patch content\methodology.md for abf-dcpower 0.1.0 (idempotent). Texts: RES_texts_DCPOWER_v0_1_0.md r8, section 13.

Run command (from the repository root, Windows):
    python scripts\publish\patch_methodology_dcpower.py             # shows what would change, writes nothing
    python scripts\publish\patch_methodology_dcpower.py --apply     # writes the file

Three changes, the rest of the file is kept byte for byte, line endings too:
  1. a new section "World · Data center power statements · abf-dcpower" between "World · Power plants" and
     "Territory index";
  2. in "Downloading and citing": {DOI:abf-dcpower} in the bullet "Citing", a sentence at the end of "Formats";
  3. in "Known limitations": a bullet "Data-center power statements" after the bullet "World power plants".
The token {DOI:abf-dcpower} is filled by scripts/web/fetch-data.mjs from manifest/latest.json (any dataset abf-<name>).
"""
from __future__ import annotations

import re
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "content" / "methodology.md"

SECTION_HEADING = "## World · Data center power statements · abf-dcpower"
NEXT_HEADING = "## Territory index"
CITING_OLD = "{DOI:abf-dc} for the data centers of the world,"
CITING_NEW = "{DOI:abf-dc} for the data centers of the world, {DOI:abf-dcpower} for the data-center power statements,"
FORMATS_OLD = "Map tiles are for display only."
FORMATS_NEW = "Map tiles are for display only. The data-center power statements come as tables in CSV and Parquet."


def bullet(text: str) -> str:
    return "\n".join(textwrap.wrap(text, width=100, initial_indent="- ", subsequent_indent="  ",
                                   break_long_words=False, break_on_hyphens=False)) + "\n"


INTRO = (
    "The registry of statements on data-center power is a separate dataset, abf-dcpower, with its own DOI "
    "({DOI:abf-dcpower}). It is a set of tables, not a map layer of points or areas: one row for each figure that a source "
    "gives in one document about the power of data centers in a country or a part of it. On the map, countries are colored "
    "by who names such figures; the figures themselves are in the country card."
)

TABLE = """| Table | What it holds |
|---|---|
| mentions | 322 statements in 23 countries: the figure as written and converted, what it measures, the territory, the document, its publisher and the author of the figure, the date, the link and the sentence with the figure, word for word |
| country_summary | 254 groups of comparable statements, with the smallest and largest figure named in each |
| country_layer | the 242 countries and territories of the boundary frame, with the category of their sources, for the map |
| corrections_log | every change the build made to the collected rows, with the rule or reason |
"""

BULLETS = [
    "**A statement, not a measurement.** A row says that a publisher, in a document, named a figure. Figures for one country "
    "differ because they count different things: all data centers or only commercial or AI ones; IT load, the whole site "
    "or grid capacity; operation, plans or connection requests; different years. The registry does not add them up, "
    "average or reconcile them, and it is not an estimate of national data-center power.",
    "**How statements were collected.** An AI agent searched 23 countries in English and in the official language of each, "
    "in documents of official bodies, industry associations, analysts, brokers and the press, with a cap on the number of "
    "primary sources per country. Each document was saved with its SHA-256. A figure is published only if a script finds "
    "its sentence and the figure in the saved copy. The quoted columns hold only words of the document; descriptions "
    "written by the agent were removed by rule, and the project's notes are in a separate column, note_en.",
    "**What a figure measures.** Operating capacity, capacity under construction, planned capacity, grid connection "
    "requests, load, electricity consumption, its share of national consumption, a forecast for a future year, or capacity "
    "added in a period. A total named for a past or current date counts as operating capacity unless the document speaks "
    "of construction or plans. Grid connection requests are capacity requested, reserved or granted for the connection of "
    "projects; the grid capacity of data centers already in operation is operating capacity measured on the grid. Where "
    "the document says so, a power figure is marked as IT load, site power or grid capacity.",
    "**Who names the figure.** The publisher of the document and the origin of the figure are kept apart: a news report of a "
    "ministry's figure has the newspaper as publisher and the ministry as origin. Official bodies are statistics offices, "
    "governments, regulators, grid operators and parliaments. A country is colored as having an official figure, an "
    "official figure known only from media reports, non-official sources only, no figure found, or not checked. The colors "
    "show who names figures, not how much power there is.",
    "**Groups and spread.** The country summary groups statements that cover the same territory and the same data centers, "
    "measure the same thing in the same unit and refer to the same year or forecast year. For each group it gives the "
    "smallest and largest figure named and links them to their statements. This is the spread among sources, not an "
    "uncertainty range: the figures are not measurements of one quantity, a group usually holds one to three of them, and "
    "several may repeat one source. Statements that name no year form groups of their own, and no spread is shown for them.",
    "**The chart in the card.** One chart for each unit of a territory. Each mark is one statement: its color is the "
    "indicator, a filled mark is a figure for a past or current year, an outlined mark a forecast, and its shape tells "
    "which data centers it covers. Indicators share one axis but are different measures, and the marks are not joined: "
    "they are separate statements, not a time series.",
    "**Checks.** Every published sentence and figure was found by script in the saved copy of its document. An independent "
    "agent re-checked 90 statements against the documents (78 confirmed, 9 corrected, 3 left unclear). Numbers are read "
    "with the number format of the document's language, and every unit spelling must be in the unit table. The country "
    "summary is recounted from the published statements.",
    "**Rights.** The quoted sentences and titles remain the text of their publishers; the CC BY 4.0 license covers the "
    "project's compilation. The saved copies are not published: each row gives the link, the date and the SHA-256 of the "
    "copy that was read. Some pages now ask for cookie consent or a subscription before they show the text; when they were "
    "saved, the text was open.",
]

LIMITATION = bullet(
    "**Data-center power statements** cover 23 countries; the others are not checked yet. Figures differ by what they count, "
    "their basis and their year, and most power figures do not say whether they are IT load, site power or grid "
    "capacity. In 8 of the 23 countries official figures are known only from media reports. Statements made after "
    "November 2026 are not included.")


def make_section() -> str:
    return (SECTION_HEADING + "\n\n" + INTRO + "\n\n" + TABLE + "\n" + "".join(bullet(b) for b in BULLETS) + "\n")


def _bullet_span(text: str, start: int) -> tuple[int, int]:
    """Span of the top-level bullet that begins at `start`: up to the next line starting with '- ' or a blank line."""
    m = re.compile(r"\n(?=- |\n|## )").search(text, start + 1)
    return start, (m.end() if m else len(text))


def patch(text: str) -> tuple[str, list[str]]:
    """Return the patched text (LF line endings) and the list of changes."""
    changed: list[str] = []

    # 1. the section
    new_section = make_section()
    m = re.search(rf"^{re.escape(SECTION_HEADING)}\n.*?(?=^## )", text, flags=re.S | re.M)
    if m:
        if m.group(0) != new_section:
            text = text[:m.start()] + new_section + text[m.end():]
            changed.append("replaced section abf-dcpower")
    else:
        k = text.find("\n" + NEXT_HEADING + "\n")
        if k < 0:
            raise SystemExit(f"STOP: heading {NEXT_HEADING!r} not found")
        text = text[:k + 1] + new_section + text[k + 1:]
        changed.append("added section abf-dcpower before Territory index")

    # 2. Downloading and citing
    m = re.search(r"^## Downloading and citing\n.*?(?=^## )", text, flags=re.S | re.M)
    if not m:
        raise SystemExit("STOP: section 'Downloading and citing' not found")
    sec = m.group(0)
    for marker, old, new, label in (("- **Citing.**", CITING_OLD, CITING_NEW, "Citing"),
                                    ("- **Formats.**", FORMATS_OLD, FORMATS_NEW, "Formats")):
        i = sec.find(marker)
        if i < 0:
            raise SystemExit(f"STOP: bullet {marker!r} not found")
        i, j = _bullet_span(sec, i)
        flat = re.sub(r"\n  ", " ", sec[i:j]).rstrip("\n")
        if new in flat:
            continue
        if old not in flat:
            raise SystemExit(f"STOP: text of the bullet {label!r} is not as expected")
        sec = sec[:i] + bullet(flat[2:].replace(old, new)) + sec[j:]
        changed.append(f"bullet {label} of Downloading and citing")
    text = text[:m.start()] + sec + text[m.end():]

    # 3. Known limitations: after the bullet "World power plants"
    m = re.search(r"^## Known limitations\n.*?(?=^## )", text, flags=re.S | re.M)
    if not m:
        raise SystemExit("STOP: section 'Known limitations' not found")
    sec = m.group(0)
    k = sec.find("- **Data-center power statements**")
    if k >= 0:
        i, j = _bullet_span(sec, k)
        if sec[i:j] != LIMITATION:
            sec = sec[:i] + LIMITATION + sec[j:]
            changed.append("replaced bullet Data-center power statements of Known limitations")
    else:
        i = sec.find("- **World power plants:**")
        if i < 0:
            raise SystemExit("STOP: bullet 'World power plants' of Known limitations not found")
        i, j = _bullet_span(sec, i)
        sec = sec[:j] + LIMITATION + sec[j:]
        changed.append("added bullet Data-center power statements to Known limitations")
    text = text[:m.start()] + sec + text[m.end():]
    return text, changed


def main(argv: list[str]) -> int:
    apply = "--apply" in argv
    if not PATH.exists():
        print(f"STOP: {PATH} not found; run from the repository root")
        return 2
    raw = PATH.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    text, changed = patch(raw.replace("\r\n", "\n"))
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
