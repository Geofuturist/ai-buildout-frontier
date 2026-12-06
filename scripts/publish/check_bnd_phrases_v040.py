r"""Find the license and source phrases of the new sources of abf-boundaries v0.4.0 in the saved pages and files
(PREFLIGHT_PUB_BND_v0_4_0 section 3 item 3; RES_texts_BND_v0_4_0 section 9). Read-only: changes nothing, prints a report.
It replaces check_bnd_phrases.py for this release (that script checks the 15 countries of 0.3.0, which are not checked again).

Run command (from the repository root, Windows):
    python scripts\publish\check_bnd_phrases_v040.py --out D:\GISData\Boundaries\out\abf-boundaries-v0.4.0 > C:\Users\PGS\Documents\AI\out\check_bnd_phrases_v040.txt

Exit code 0 when every required phrase is found; 1 when one is missing (the final build must not start until it is 0).

What is checked (files of CODE-BND, folder --pages, default D:\GISData\AI\Administrative units):
  1. World Bank: the saved dataset page  _WB\pages\wb_dataset_page.html  names the license CC BY 4.0 (G1). Required.
  2. Seven HDX copies (NAM, COD, TZA, TCD, MRT, MLI, LBY): in <ISO3>\package_show_cod-ab-<iso3>.json the license_id is
     cc-by-igo (required) and the field dataset_source names the national publisher (a warning if it does not).
  3. Mali: the PDF of the DNAT atlas 2025, MLI\Pages\Atlas_InfrasctructuresSanitairesVF-DNAT-2025.pdf, holds "19 régions" and
     "1 district (Bamako)" (needs the package pypdf: pip install pypdf; without it the check is skipped with a warning).
  4. If sources_manifest.json is in --out: the SHA-256 of each file above equals the one of the manifest (a difference is a stop).
Text of the page is read in several forms because pages keep their data as escaped JSON: as it is, HTML-unescaped,
URL-decoded, \uXXXX-decoded.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import urllib.parse
from pathlib import Path

DEFAULT_PAGES = r"D:\GISData\AI\Administrative units"
DEFAULT_OUT = r"D:\GISData\Boundaries\out\abf-boundaries-v0.4.0"

WB_PAGE = ("_WB", "pages", "wb_dataset_page.html")
WB_RX = r"CC[ -]BY[ -]4\.0|Creative Commons Attribution 4\.0"
HDX = {   # iso3 -> (a word of dataset_source that names the national publisher)
    "NAM": "Namibia Statistics Agency", "COD": "GRID3", "TZA": "Tanzania National Bureau of Statistics",
    "TCD": "Institut National de la Statistique", "MRT": "ANSADE", "MLI": "Institut G", "LBY": "UNOSAT",
}
DNAT_PDF = ("MLI", "Pages", "Atlas_InfrasctructuresSanitairesVF-DNAT-2025.pdf")
DNAT_PHRASES = [("19 regions", r"19\s+r[ée]gions"), ("1 district (Bamako)", r"1\s+district\s*\(\s*Bamako\s*\)")]


def variants(text: str) -> list[str]:
    out = [text, html.unescape(text), urllib.parse.unquote(text)]
    try:
        out.append(re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text))
    except ValueError:
        pass
    return out


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_hashes(out: Path) -> dict[str, str]:
    p = out / "sources_manifest.json"
    if not p.exists():
        return {}
    found: dict[str, str] = {}

    def walk(o):
        if isinstance(o, dict):
            path, sha = o.get("path") or o.get("file") or o.get("filename"), o.get("sha256")
            if isinstance(path, str) and isinstance(sha, str) and len(sha) == 64:
                found[re.split(r"[\\/]", path)[-1]] = sha.lower()
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(json.loads(p.read_text(encoding="utf-8")))
    return found


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):   # a redirect on Windows uses cp1251 and stops on é, ô: write UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pages", default=DEFAULT_PAGES)
    ap.add_argument("--out", default=DEFAULT_OUT)
    a = ap.parse_args(argv[1:])
    pages, out = Path(a.pages), Path(a.out)
    fails: list[str] = []
    warns: list[str] = []
    hashes = manifest_hashes(out)
    print(f"check_bnd_phrases_v040: pages {pages}; output {out}")
    print(f"  sources_manifest.json: {'%d file hashes' % len(hashes) if hashes else 'not found or no hashes'}")

    def check_hash(p: Path) -> None:
        want = hashes.get(p.name)
        if want is None:
            print(f"  [info] {p.name}: not in sources_manifest.json, SHA-256 not compared")
            return
        got = sha256_of(p)
        if got == want:
            print(f"  [ok]   {p.name}: SHA-256 equals the manifest ({got[:12]}...)")
        else:
            fails.append(f"{p.name}: SHA-256 {got} differs from the manifest {want}")

    print("\n1. World Bank dataset page")
    p = pages.joinpath(*WB_PAGE)
    if not p.exists():
        fails.append(f"World Bank page not found: {p}")
    else:
        check_hash(p)
        text = p.read_text(encoding="utf-8", errors="replace")
        n = max(len(re.findall(WB_RX, v, flags=re.I)) for v in variants(text))
        if n:
            print(f"  [ok]   license phrase CC BY 4.0 found {n} time(s) in {p.name}")
        else:
            fails.append("World Bank page: no phrase 'CC BY 4.0' / 'Creative Commons Attribution 4.0'")

    print("\n2. HDX copies: package_show")
    for iso, word in HDX.items():
        p = pages / iso / f"package_show_cod-ab-{iso.lower()}.json"
        if not p.exists():
            fails.append(f"{iso}: {p} not found")
            continue
        check_hash(p)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            fails.append(f"{iso}: {p.name} is not JSON ({e})")
            continue
        res = data.get("result", data)
        lic = res.get("license_id")
        src = str(res.get("dataset_source", ""))
        if lic == "cc-by-igo":
            print(f"  [ok]   {iso}: license_id cc-by-igo")
        else:
            fails.append(f"{iso}: license_id is {lic!r}, expected 'cc-by-igo'")
        if word.lower() in src.lower():
            print(f"  [ok]   {iso}: dataset_source names the publisher ({src[:70]})")
        else:
            warns.append(f"{iso}: dataset_source {src!r} does not contain {word!r}")

    print("\n3. Mali: DNAT atlas 2025")
    p = pages.joinpath(*DNAT_PDF)
    if not p.exists():
        fails.append(f"DNAT atlas not found: {p}")
    else:
        check_hash(p)
        try:
            from pypdf import PdfReader  # type: ignore
        except ImportError:
            warns.append("pypdf is not installed: the phrase of the DNAT atlas is not checked (pip install pypdf)")
        else:
            try:
                reader = PdfReader(str(p))
                body = "\n".join((reader.pages[i].extract_text() or "") for i in range(min(5, len(reader.pages))))
            except Exception as e:   # a damaged or truncated file: a stop, not a crash
                fails.append(f"DNAT atlas: the PDF cannot be read ({type(e).__name__}: {e})")
                body = None
            for label, rx in DNAT_PHRASES if body is not None else []:
                if re.search(rx, body, flags=re.I):
                    print(f"  [ok]   '{label}' found in the first pages of the atlas")
                else:
                    fails.append(f"DNAT atlas: '{label}' not found in the first 5 pages")

    print()
    for w in warns:
        print(f"WARN  {w}")
    for f in fails:
        print(f"FAIL  {f}")
    print(f"\nResult: {len(fails)} FAIL, {len(warns)} WARN")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
