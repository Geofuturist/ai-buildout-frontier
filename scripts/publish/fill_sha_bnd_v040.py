r"""Fill the SHA-256 values marked FILL in releases\abf-boundaries-v0.4.0.yaml from release_sha256.txt of the CODE-BND output.

Run command (from the repository root, Windows):
    python scripts\publish\fill_sha_bnd_v040.py releases\abf-boundaries-v0.4.0.yaml            # shows, writes nothing
    python scripts\publish\fill_sha_bnd_v040.py releases\abf-boundaries-v0.4.0.yaml --apply    # writes the yaml

Reads `boundaries.dir` of the yaml, opens release_sha256.txt there (lines "sha256  size  path"), checks that the SHA-256 of
that list equals the value of the handoff (SHA_OF_LIST below), then replaces each `sha256: FILL` by the SHA-256 of the file
named in the `path` line above it. Values that are not FILL are only compared with the list and a difference stops the script.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

SHA_OF_LIST = "d1c567443f7ee09b5abd14d0b7418c23d1c76f95d9ac089a8056529b189bf05d"   # CODE_BND_to_ARCH8_v040.md section 10


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print("Usage: python scripts\\publish\\fill_sha_bnd_v040.py releases\\abf-boundaries-v0.4.0.yaml [--apply]")
        return 2
    apply = "--apply" in argv
    yml = Path(args[0])
    raw = yml.read_bytes().decode("utf-8")
    m = re.search(r"^  dir: '([^']+)'", raw, flags=re.M)
    if not m:
        print("STOP: boundaries.dir not found in the yaml")
        return 2
    folder = Path(m.group(1))
    listing = folder / "release_sha256.txt"
    if not listing.exists():
        print(f"STOP: {listing} not found")
        return 2
    got = hashlib.sha256(listing.read_bytes()).hexdigest()
    if got != SHA_OF_LIST:
        print(f"STOP: SHA-256 of {listing.name} is {got}, the handoff says {SHA_OF_LIST}")
        return 2
    table: dict[str, str] = {}
    for line in listing.read_text(encoding="utf-8").splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3:
            table[parts[2].strip().replace("\\", "/")] = parts[0].lower()
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.replace("\r\n", "\n").split("\n")
    changed = 0
    bad = 0
    for i, ln in enumerate(lines):
        pm = re.match(r"^    path: '([^']+)'", ln)
        if not pm or i + 1 >= len(lines):
            continue
        sm = re.match(r"^(    sha256: )(\S+)\s*$", lines[i + 1])
        if not sm:
            continue
        name = re.split(r"[\\/]", pm.group(1))[-1]
        want = table.get(name)
        if want is None:
            print(f"STOP: {name} is not in release_sha256.txt")
            return 2
        if sm.group(2) == "FILL":
            lines[i + 1] = sm.group(1) + want
            changed += 1
            print(f"  fill  {name}: {want}")
        elif sm.group(2).lower() != want:
            bad += 1
            print(f"  DIFF  {name}: yaml {sm.group(2)}, list {want}")
        else:
            print(f"  ok    {name}")
    if bad:
        print("STOP: the yaml and the list differ (see DIFF)")
        return 1
    if apply and changed:
        yml.write_bytes(nl.join(lines).encode("utf-8"))
        print(f"Written {yml}")
    elif changed:
        print("Not written (run again with --apply).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
