#!/usr/bin/env python3
"""[CODE-POWER] build of abf-dcpower 0.1.0 — registry of statements about data-centre capacity (SPEC_DCPOWER_v0_1_0 r5).

A row is "X said Z"; figures are never summed, averaged or chosen. No network. Inputs are read from git objects of
pinned commits of abf-scratch, from the 0.3.0 frame (units.csv) and from three tables in --inputs. Code of abf-scratch
is neither imported nor run.

Any stop check that fails: the outputs go to <out>/draft_with_stops/ (NOT a release) and the exit code is 1.

Run (Windows, from the repository root):
    python scripts\\dcpower\\build_dcpower.py --scratch <abf-scratch clone> --frame data\\abf-boundaries\\v0.3.0\\units.csv
        --inputs <folder with the four tables> --out <folder> --pdftotext <Poppler 24.02 pdftotext.exe>
"""
import argparse, csv, hashlib, html, io, json, os, re, shutil, subprocess, sys, tempfile
from collections import Counter, defaultdict
from urllib.parse import quote

import pyarrow as pa
import pyarrow.parquet as pq
import pypdf, logging

VERSION = "0.1.0"
COL = "bbca34930e6aa25ec0e41b3fb8ece9cf546e6b01"
VER = "d00345e4897dbfd3f5b10234dc7b011e5bd5b9d8"
RUS = "19a08ebc5ff39a63beb1fb0f0233f574c038cd1e"
PINS = {
    (COL, "research/dc_power/mentions.csv"): "1ebd67a415b0f32573a645c5c88667adb1b10db8531617e01fcbb60164c81319",
    (COL, "research/dc_power/manifest.csv"): "df678f923ab7aba554d4ce23675efc0b48416414dc584a5a1d0fe25898330a62",
    (VER, "research/dc_power_ver/ver_verdicts.csv"): "358459371adfd338885141af61f1c27fbea999ce3b2c4b8f57b4a428d91ee75c",
    (VER, "research/dc_power_ver/ver_missed.csv"): "6590c38b068190533c74f81df8240c58b946e38f232af407e32babba1acc4505",
    (RUS, "research/dc_russia/REPORT_dc_russia.md"): "1be9cb40c08df5b989fef577aedba848f9b5a60b8a4c3a9c40155a59e887a37b",
    (RUS, "research/dc_russia/manifest.csv"): "5abdbb4afcf50cdae0a85a15eefa1a1996fc8d11f221e1e6228d49bfc137b796",
    (RUS, "research/dc_russia/dc_mentions.csv"): "954a26719eab3063de3af7218d31e023f9563b490c23f15b4390336d114cb70c",
}
FRAME_SHA = "17629e7a7d2e627a58eb36cc845e4edf9f10101c33ed918b30802cbb74724bb9"
CAND_NAME, TYPES_NAME, NOTES_NAME = "DCPOWER_additions_candidates_v010.csv", "DCPOWER_origin_types_RES_v010.csv", "DCPOWER_notes_en_v010.csv"
ADD_NOTES_NAME = "DCPOWER_notes_en_add_v010.csv"
CAND_SHA = "a02d77d4ec273f1dd5a760dd2f523f0f064ee7d09485aa3c59cbc14409fdd947"
TABLE_SHA = {CAND_NAME: CAND_SHA,
             TYPES_NAME: "da2549963f6c7f83f566e1766605e685c87cb04bc99c31703e12a8d61ffb1112",
             NOTES_NAME: "63cb7a8a4c19f873bc99fb0c537d0667375d5d8b2d61f20ab7fa6558b1244a04",
             ADD_NOTES_NAME: "99eb458d8b965e91d0b01c40f1c7a50325d2ddc47f41d85e30d6d9232aded3c5"}
N_ROWS = 322
NEM_ROWS = ["AUS-001", "AUS-002", "AUS-003", "AUS-022", "AUS-023"]
NEM_REGION = "National Electricity Market (NEM)"
NEM_DOC = "ab5defdb0e"
RULE_COLS = ("attributed_to", "scope_term", "doc_title")
# R4: genre labels that may stand before a colon at the start of doc_title (SPEC r3 §2 п. 7)
GENRE = ["Presseinformation", "Pressemitteilung", "Press release", "Nota de prensa", "Communiqué de presse", "Blickpunkt", "Metodenotat", "Valtuustoaloite"]
POPPLER = "24.02."

OFFICIAL = {"statistics_office", "government", "regulator", "system_operator", "parliament"}
DISPUTED = ["AUS-001", "AUS-002", "AUS-003", "AUS-022", "AUS-023", "ITA-012", "SWE-003", "USA-004", "USA-005"]
NUM_FIX = ["DEU-001", "DEU-002", "DEU-003", "DEU-005", "DEU-014", "DEU-015", "ESP-009", "IDN-006", "IDN-007"]
CAN015_TERM = "AI data centre capacity"          # neighbouring paragraph of the CAN-015 document; checked FOUND below

# additions, SPEC §2 п. 3 (candidate id -> mention_id)
ADD = {"VM-ITA": "ITA-016", "VM-NOR-a": "NOR-006", "VM-NOR-b": "NOR-007", "VM-KOR": "KOR-008", "VM-BRA": "BRA-024",
       "RU-01": "RUS-029", "RU-02": "RUS-030", "RU-13": "RUS-037", "RU-14": "RUS-038", "RU-15": "RUS-039",
       "RU-16": "RUS-040", "RU-17": "RUS-041", "RU-18": "RUS-042", "RU-19": "RUS-043"}
COPIES = {"RU-03": "RUS-005", "RU-04": "RUS-026", "RU-05": "RUS-027"}
EXCLUDED = {"VM-ESP": "duplicate of ESP-005"}
for i in range(6, 13): EXCLUDED["RU-%02d" % i] = "Association memo without a public address (SPEC §2 п. 3)"
ADDITIONS_QTY = {"RU-16", "RU-17", "RU-18", "RU-19"}

UNITS = {}
def _u(dim, std, mult, names):
    for n in names: UNITS[n] = (dim, std, mult)
_u("power", "MW", 1, ["MW", "megawatt", "megawatts", "megawatts (MW)", "megawatt (MW)", "Megawatt (MW)", "megawattia", "megawatin", "เมกะวัตต์", "MW IT", "Mw IT", "megavatios TI"])
_u("power", "MW", 1000, ["GW", "Gw", "gigawatt", "gigawatts", "gigawatts (GW)", "gigawatt (GW)", "gigavatios (GW)", "吉瓦（GW）", "GW(기가와트)", "기가와트(GW)"])
_u("power", "MW", 10, ["万kW"])
_u("apparent_power", "MVA", 1, ["MVA", "メガVA"])
_u("energy", "TWh", 1, ["TWh", "TWh/yr", "Terawattstunden", "Milliarden kWh", "Milliarden KWh", "Milliarden kW/h", "miljard kilowattuur"])
_u("energy", "TWh", 0.001, ["GWh", "gigawatt-hours (GWh)", "ล้านหน่วยต่อปี"])
_u("energy", "TWh", 0.1, ["亿千瓦时"])
_u("share", "%", 1, ["%", "procent"])

DEC_COMMA = {"de", "es", "fr", "it", "pt", "nl", "ru", "id", "fi", "sv", "no"}
DEC_POINT = {"en", "ms", "hi", "th", "ja", "zh", "ko"}

FIELDS = ("mention_id row_origin iso3 geo_scope region dc_scope scope_term quantity power_basis value_as_written "
          "value_low_std value_high_std unit_std dimension ref_period period_year target_year publisher publisher_type attributed_to origin_key origin_type "
          "doc_title url published_date published_precision language retrieved_at doc_sha256 phrase phrase_check copies_seen verification note_en").split()
VERBATIM = {"phrase", "value_as_written", "scope_term", "doc_title", "publisher", "attributed_to"}   # G7 exemption, SPEC §3
def nonlatin(s): return any(c.isalpha() and not (ord(c) < 0x250 or 0x1E00 <= ord(c) < 0x1F00) for c in s)

ap = argparse.ArgumentParser()
ap.add_argument("--scratch", required=True)
ap.add_argument("--frame", required=True)
ap.add_argument("--inputs", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--pdftotext", default="")
a = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8")
logging.getLogger("pypdf").setLevel(logging.ERROR)

LINES, STOPS = [], []
def say(*x):
    s = " ".join(str(i) for i in x); print(s); LINES.append(s)
def stop(s):
    STOPS.append(s); say("  СТОП:", s)
def die(s):
    print("СТОП (сборка прервана):", s); sys.exit(2)

# ---------- tools ----------
PDFTOTEXT = a.pdftotext or shutil.which("pdftotext")
if not PDFTOTEXT: die("не найден pdftotext; укажите --pdftotext (Poppler %sx)" % POPPLER)
vr = subprocess.run([PDFTOTEXT, "-v"], capture_output=True)
vtext = (vr.stdout + vr.stderr).decode("utf-8", "replace")
m = re.search(r"pdftotext version (\S+)", vtext)
if not m or "poppler" not in vtext.lower() or not m.group(1).startswith(POPPLER):
    die("нужен Poppler pdftotext %sx, а это: %s" % (POPPLER, vtext.strip().splitlines()[0] if vtext.strip() else "?"))
POPPLER_VERSION = m.group(1)

# ---------- inputs ----------
def git(*args):
    r = subprocess.run(["git", "-C", a.scratch, *args], capture_output=True)
    if r.returncode: die("git %s: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace")))
    return r.stdout
_blob = {}
def blob(c, p):
    if (c, p) not in _blob: _blob[(c, p)] = git("cat-file", "blob", "%s:%s" % (c, p))
    return _blob[(c, p)]
def sha(b): return hashlib.sha256(b).hexdigest()
def lf(b): return b.replace(b"\r\n", b"\n")
def table(b): return list(csv.DictReader(io.StringIO(b.decode("utf-8-sig"), newline="")))

say("BUILD abf-dcpower %s · [CODE-POWER]" % VERSION)
say("python", sys.version.split()[0], "| pyarrow", pa.__version__, "| pypdf", pypdf.__version__, "| Poppler pdftotext", POPPLER_VERSION)
say("\n== входы")
inputs_log = []
for (c, p), want in PINS.items():
    got = sha(blob(c, p)); inputs_log.append({"input": "abf-scratch@%s:%s" % (c, p), "sha256": got, "pinned": "yes"})
    if got != want: die("SHA-256 не совпал: %s %s" % (c[:7], p))
frame_bytes = open(a.frame, "rb").read()
if sha(lf(frame_bytes)) != FRAME_SHA: die("units.csv не из abf-boundaries 0.3.0")
inputs_log.append({"input": "abf-boundaries/v0.3.0/units.csv", "sha256": FRAME_SHA, "pinned": "yes"})
local = {}
for name in (CAND_NAME, TYPES_NAME, NOTES_NAME, ADD_NOTES_NAME):
    path = os.path.join(a.inputs, name)
    if name == CAND_NAME and not os.path.exists(path): path = os.path.join(a.inputs, "dcpower_additions_candidates.csv")
    if not os.path.exists(path): die("нет файла %s в %s" % (name, a.inputs))
    b = lf(open(path, "rb").read()); local[name] = table(b)
    inputs_log.append({"input": name, "sha256": sha(b), "pinned": "yes"})
    if sha(b) != TABLE_SHA[name]: die("таблица не той редакции: %s %s" % (name, sha(b)))
for i in inputs_log: say(" ", i["sha256"], i["input"])

rows = table(blob(COL, "research/dc_power/mentions.csv"))
verd = {r["mention_id"]: r for r in table(blob(VER, "research/dc_power_ver/ver_verdicts.csv"))}
rman = table(blob(RUS, "research/dc_russia/manifest.csv"))
cand = {r["cand_id"]: r for r in local[CAND_NAME]}
types = {r["origin_key"]: r for r in local[TYPES_NAME]}
notes = local[NOTES_NAME]
add_notes = local[ADD_NOTES_NAME]
frame = [r for r in csv.DictReader(io.StringIO(frame_bytes.decode("utf-8-sig"), newline="")) if r["level"] == "ADM0"]
frame_iso = sorted(r["iso3"] for r in frame)

# ---------- text of saved documents ----------
def norm(s, keep_hyphen=False):
    s = html.unescape(s)
    s = re.sub(r"-\s*\n\s*", "-" if keep_hyphen else "", s)
    s = s.translate({0x2018: "'", 0x2019: "'", 0x201A: "'", 0x201C: '"', 0x201D: '"', 0x201E: '"', 0xAB: '"', 0xBB: '"',
                     0x2010: "-", 0x2011: "-", 0x2012: "-", 0x2013: "-", 0x2014: "-", 0x2015: "-", 0x2212: "-"})
    return re.sub(r"\s+", " ", s.replace(" ", " ").replace(" ", " ").replace(" ", " ")).strip()
TMP = tempfile.mkdtemp(prefix="dcpower_")
_txt = {}
def doc_texts(key):
    """[(extractor, raw text, is_pdf)]"""
    if key in _txt: return _txt[key]
    raw = blob(*key); out = []
    if raw[:4] == b"%PDF":
        f = os.path.join(TMP, "d.pdf")
        with open(f, "wb") as fh: fh.write(raw)
        for name, extra in (("pdftotext-layout", ["-layout"]), ("pdftotext", [])):
            r = subprocess.run([PDFTOTEXT, "-enc", "UTF-8", *extra, f, "-"], capture_output=True)
            out.append((name, r.stdout.decode("utf-8", "replace").replace("\r", ""), True))
        try: out.append(("pypdf", "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(io.BytesIO(raw)).pages), True))
        except Exception as e: say("  pypdf не прочитал", key[1], e)
    else:
        t = raw.decode("utf-8", "replace")
        if t.count("�") > 50: t = raw.decode("cp1251", "replace")
        t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t)
        out.append(("html", re.sub(r"(?s)<[^>]+>", " ", t), False))
    _txt[key] = out
    return out
_n = {}
def find(key, phrase):
    """-> variant label or ''. PDF: both line-join variants (hyphen dropped / kept), SPEC §2 п. 5."""
    if key not in _n:
        v = []
        for name, t, is_pdf in doc_texts(key):
            v.append((name, norm(t)))
            if is_pdf: v.append((name + "+hyphen_kept", norm(t, True)))
        _n[key] = v
    p = norm(phrase)
    if not p: return ""
    for name, t in sorted(_n[key], key=lambda x: "+hyphen_kept" in x[0]):
        if p in t: return name
    if re.search(r"[぀-ヿ一-鿿]", p):
        q = p.replace(" ", "")
        for name, t in _n[key]:
            if q in t.replace(" ", ""): return name + "+cjk_spaces"
    return ""

# ---------- 1. rows and documents ----------
say("\n== стоп 1: строки и SHA-256 документов")
if len(rows) != 309 or len({r["mention_id"] for r in rows}) != 309: die("ожидалось 309 уникальных строк")
bad = [r["mention_id"] for r in rows if sha(blob(COL, "research/dc_power/" + r["doc_file"])) != r["doc_sha256"]]
say("строк 309; SHA-256 документов:", 309 - len(bad), "из 309")
if bad: die("SHA-256 документа не совпал: %s" % bad)

LOG = []
def log(mid, field, old, new, basis):
    LOG.append({"mention_id": mid, "field": field, "old": old, "new": new, "basis": basis})
def fix(r, field, val, basis):
    if r.get(field, "") != val:
        log(r["mention_id"], field, r.get(field, ""), val, basis); r[field] = val

reg = {}
unpublished = {}
for r in rows:
    if r["status"] != "verified" or r["mention_id"] == "FIN-002":
        unpublished[r["mention_id"]] = "status = %s" % r["status"]; continue
    x = dict(r); x["row_origin"] = "collection"; x["_key"] = (COL, "research/dc_power/" + r["doc_file"]); x["note_en"] = ""
    v = verd.get(r["mention_id"], {}).get("verdict")
    x["verification"] = {"confirmed": "confirmed", "disputed": "disputed_fixed", "unclear": "unclear", None: "not_sampled"}[v]
    reg[r["mention_id"]] = x
say("не публикуются:", unpublished)
if list(unpublished) != ["FIN-002"]: stop("ожидалась одна неопубликованная строка FIN-002: %s" % list(unpublished))

# ---------- 2. corrections ----------
say("\n== стоп 4: исправления")
dis = sorted(m for m, v in verd.items() if v["verdict"] == "disputed")
if dis != DISPUTED: die("набор disputed не равен списку SPEC")
for mid in dis:
    for part in verd[mid]["proposed"].split(";"):
        k, _, v = part.partition("="); k, v = k.strip(), v.strip()
        if k not in reg[mid] or not v: die("%s: не разбирается proposed «%s»" % (mid, part))
        fix(reg[mid], k, v, "verification verdict disputed: proposed value")
n_dis = len({x["mention_id"] for x in LOG})
say("споры:", n_dis, "строк из 9")
if n_dis != 9: stop("не все 9 споров применены")

TOK = re.compile(r"\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*")
def rule_values(r):
    if r["language"] not in DEC_COMMA | DEC_POINT: return None
    out = []
    for t in TOK.findall(r["value_as_written"]):
        t = re.sub(r"[   ]", "", t)
        t = t.replace(".", "").replace(",", ".") if r["language"] in DEC_COMMA else t.replace(",", "")
        try: out.append(float(t))
        except ValueError: return None
    return (out[0], out[-1]) if out else None
def g(x): return "%.10g" % x
def same_as_rule(r):
    v = rule_values(r)
    return v is not None and abs(float(r["value_low"]) - v[0]) < 1e-9 and abs(float(r["value_high"]) - v[1]) < 1e-9
mism = sorted(m for m, r in reg.items() if not same_as_rule(r))
if mism != sorted(NUM_FIX): die("расхождения чисел не равны списку SPEC: %s" % mism)
for mid in NUM_FIX:
    r = reg[mid]; lo, hi = rule_values(r)
    fix(r, "value_low", g(lo), "number parsed by the separator rule of the document language")
    fix(r, "value_high", g(hi), "number parsed by the separator rule of the document language")
say("разбор чисел: 9 строк")

aus_doc = {reg[m_]["doc_sha256"] for m_ in NEM_ROWS}
if len(aus_doc) != 1 or not next(iter(aus_doc)).startswith(NEM_DOC): die("AUS: пять строк NEM не из одного документа")
aus_phrase = "across the NEM" in " ".join(reg["AUS-022"]["phrase"].split())
if not aus_phrase or "/nem_esoo/" not in reg["AUS-001"]["url"]: die("AUS: основания NEM не подтвердились")
before_nem = {m_: (reg[m_]["geo_scope"], reg[m_]["region"]) for m_ in NEM_ROWS}
for mid in NEM_ROWS:
    why = "AEMO NEM ESOO: shared document SHA-256, document address (/nem_esoo/), phrase of AUS-022 'across the NEM' (SPEC r3)"
    fix(reg[mid], "geo_scope", "subnational", why); fix(reg[mid], "region", NEM_REGION, why)
say("AUS NEM: до этой правки (после споров):", before_nem)

c = reg["CAN-015"]
if not find(c["_key"], "337 megawatts now in operation"):
    log("CAN-015", "dc_scope", c["dc_scope"], c["dc_scope"], "AI phrase not found: row left as is")
    stop("CAN-015: фраза не найдена")
else:
    fix(c, "dc_scope", "ai_dc", "phrase '337 megawatts now in operation' found in the saved document")

# ref_period stated in the phrase of the same row (SPEC r5 §2 п. 2; R-077 п. 2)
PHRASE_PERIOD = {"GBR-005": ("Jun 2026", "Jun 2026"), "KOR-004": ("Q1 2026", "As of the first quarter of 2026"), "SGP-003": ("Q1 2026", "Q1 2026")}
for mid, (val, ground) in PHRASE_PERIOD.items():
    if ground not in " ".join(reg[mid]["phrase"].split()): stop("%s: подстроки-основания нет во фразе: %s" % (mid, ground)); continue
    if reg[mid]["ref_period"] != "unspecified": stop("%s: ref_period уже не unspecified: %s" % (mid, reg[mid]["ref_period"])); continue
    fix(reg[mid], "ref_period", val, "period stated in the phrase: '%s'" % ground)
say("ref_period из фразы:", {m_: reg[m_]["ref_period"] for m_ in PHRASE_PERIOD})

# ---------- 3. additions ----------
say("\n== добавления")
nmax = Counter()
for r in rows:
    i, n = r["mention_id"].split("-"); nmax[i] = max(nmax[i], int(n))
for cid in cand:
    if cid not in ADD and cid not in COPIES and cid not in EXCLUDED: die("кандидат без решения: " + cid)
for cid, mid in sorted(ADD.items(), key=lambda x: x[1]):
    k = cand[cid]
    iso, num = mid.split("-")
    if int(num) <= nmax[iso] or mid in reg: die("номер занят: " + mid)
    x = {f: "" for f in FIELDS}
    for f in ("iso3", "geo_scope", "region", "dc_scope", "scope_term", "quantity", "power_basis", "value_as_written", "value_low", "value_high",
              "unit", "ref_period", "target_year", "publisher", "publisher_type", "attributed_to", "origin_key", "doc_title", "published_date", "phrase"):
        x[f] = k[f]
    x["mention_id"], x["row_origin"], x["verification"], x["copies_seen"] = mid, k["source"], "not_sampled", "0"
    if k["source"] == "ver_missed":
        near = next(r for r in rows if r["mention_id"] == k["ref"])
        for f in ("publisher", "publisher_type", "doc_title", "url", "published_date", "language", "retrieved_at", "doc_sha256"): x[f] = near[f]
        x["_key"] = (COL, "research/dc_power/" + near["doc_file"])
    else:
        mr = [r for r in rman if r["file"] == k["ref"] and not r["url"].endswith("robots.txt")]
        if not mr: die("%s: нет %s в manifest CODE-DCRUS" % (cid, k["ref"]))
        x["url"], x["retrieved_at"], x["doc_sha256"], x["language"] = mr[0]["url"], mr[0]["retrieved_at"], mr[0]["sha256"], "ru"
        x["_key"] = (RUS, "research/dc_russia/" + k["ref"])
    if sha(blob(*x["_key"])) != x["doc_sha256"]: die("%s: SHA-256 документа не совпал" % cid)
    log(mid, "(row added)", "", cid, "addition: %s" % k["source"])
    if cid in ADDITIONS_QTY: fix(x, "quantity", "additions", "capacity put or announced for a period: quantity = additions (R-073)")
    if not same_as_rule(x): stop("%s: число не по правилу языка" % cid)
    reg[mid] = x
for cid, mid in COPIES.items():
    k = cand[cid]; r = reg[mid]
    mr = [m_ for m_ in rman if m_["file"] == k["ref"] and not m_["url"].endswith("robots.txt")]
    if not find((RUS, "research/dc_russia/" + k["ref"]), k["phrase"]) or not mr: stop("%s: фраза копии не найдена" % cid); continue
    fix(r, "copies_seen", str(int(r["copies_seen"] or 0) + 1), "same figure repeated in another saved document (%s)" % cid)
say("добавлено строк:", len(ADD), dict(Counter(reg[m_]["row_origin"] for m_ in ADD.values())))
say("copies_seen + 1:", sorted(COPIES.values()))
say("не добавлены:")
for cid, why in sorted(EXCLUDED.items()): say("  ", cid, "—", why)

# ---------- 4. agent notes out of verbatim columns (RES table) ----------
say("\n== пометки агента (таблица RES)")
NOTE = defaultdict(list)
def add_note(mid, s):
    if s and s not in NOTE[mid]: NOTE[mid].append(s)
skipped = []
replaced = {(n["mention_id"], n["replaces"]) for n in add_notes if n["replaces"]}
used_replace = set()
for n in notes:
    mid = ADD.get(n["mention_id"], n["mention_id"])
    if mid not in reg: skipped.append(n["mention_id"]); continue
    r, col, how = reg[mid], n["column"], n["check"]
    basis = "RES table of agent notes, check = " + how
    if how == "note_only": add_note(mid, n["note_en"]); continue
    if how == "translation":
        if not r["region"]: stop("%s: перевод region, а поле пусто" % mid)
        fix(r, "region", n["new_value"], "English form of region (RES table)"); continue
    if how == "name": fix(r, col, n["new_value"], basis)
    elif how == "empty": fix(r, col, "", basis)
    elif how in ("found_in_doc", "found_in_doc_ru"):
        new = n["new_value"]
        if mid == "CAN-015" and col == "scope_term": new = CAN015_TERM
        fix(r, col, new, basis)                       # checked against the document by the rules of step 5
    else: die("неизвестный check: " + how)
    if (mid, col) in replaced: used_replace.add((mid, col))
    else: add_note(mid, n["note_en"])
for n in add_notes:
    if n["mention_id"] not in reg: die("вторая таблица: нет строки " + n["mention_id"])
    add_note(n["mention_id"], n["note_en"])
if used_replace != replaced: stop("replaces без пометки первой таблицы: %s" % sorted(replaced - used_replace))
for mid, v in NOTE.items(): reg[mid]["note_en"] = " ".join(v)
say("первая таблица: %d строк; не применены (строка не публикуется): %s" % (len(notes), sorted(set(skipped))))
say("вторая таблица: %d строк; заменено пометок первой таблицы: %d" % (len(add_notes), len(used_replace)))

# ---------- 5. verbatim columns: rules R1-R4 (SPEC r3 §2 п. 7) ----------
say("\n== правила для дословных колонок")
def variants(key):
    find(key, "x")
    return [t for name, t in sorted(_n[key], key=lambda x: "+hyphen_kept" in x[0])]
def spell(key, phrase, v):
    """v if the document has it as written; else the document's spelling of a case-only match; else ''."""
    if find(key, v): return v
    p = norm(v)
    if not p: return ""
    for t in [norm(phrase)] + variants(key):
        for m_ in re.finditer(re.escape(p), t, re.I):
            if find(key, m_.group(0)): return m_.group(0)
    return ""
def no_parens(v):
    s_ = v
    while True:
        t = re.sub(r"\s*(\([^()（）]*\)|（[^()（）]*）)", "", s_)
        if t == s_: break
        s_ = t
    return re.sub(r"\s+", " ", s_).strip(" ,;:") if s_ != v else v
def r3(key, phrase, v):
    cuts = [m_.start() for m_ in re.finditer(r"[,;，；]", v)] + [len(v)]
    for end in sorted(cuts, reverse=True):
        c_ = v[:end].strip()
        if not c_: continue
        pat = r"(?<!\w)" + re.escape(norm(c_)) + r"(?!\w)"
        for t in variants(key):
            if re.search(pat, t): return c_
        for t in [norm(phrase)] + variants(key):
            for m_ in re.finditer(pat, t, re.I):
                if find(key, m_.group(0)): return m_.group(0)
    return ""
LABEL = re.compile(r"\s*(%s)\s*:\s*" % "|".join(map(re.escape, GENRE)), re.I)
def r4(key, phrase, v):
    for base in (v, no_parens(v)):
        m_ = LABEL.match(base)
        if m_:
            got = spell(key, phrase, base[m_.end():].strip())
            if got: return got
    return ""
def html_title(key):
    raw = blob(*key)
    if raw[:4] == b"%PDF": return ""
    t = raw.decode("utf-8", "replace")
    if t.count("\ufffd") > 50: t = raw.decode("cp1251", "replace")
    t = re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", t)
    m_ = re.search(r"(?is)<title\b[^>]*>(.*?)</title>", t)
    return re.sub(r"\s+", " ", html.unescape(m_.group(1))).strip() if m_ else ""
RULES = []
for mid in sorted(reg):
    r = reg[mid]
    for col in RULE_COLS:
        v, key = r[col], r["_key"]
        if not v or find(key, v): continue
        rule, new = "R1", spell(key, r["phrase"], v)
        if not new:
            s2 = no_parens(v)
            got = spell(key, r["phrase"], s2) if s2 and s2 != v else ""
            if got: rule, new = "R2", got
        if not new and col == "attributed_to": rule, new = "R3", r3(key, r["phrase"], no_parens(v))
        if not new and col == "doc_title": rule, new = "R4", r4(key, r["phrase"], v)
        if not new:
            new = html_title(key) if col == "doc_title" else ""
            rule = "title" if new else "empty"
        basis = {"R1": "rule R1: spelling of the document (case only)", "R2": "rule R2: text in parentheses removed",
                 "R3": "rule R3: longest initial segment of whole parts found in the document", "R4": "rule R4: genre label removed",
                 "title": "not found in the document: replaced by the HTML <title>", "empty": "not found in the document: field emptied"}[rule]
        RULES.append({"mention_id": mid, "column": col, "rule": rule, "was": v, "became": new})
        fix(r, col, new, basis)
rc = Counter((x["column"], x["rule"]) for x in RULES)
for col in RULE_COLS:
    say(" ", col, "| правок:", sum(n_ for (c_, _), n_ in rc.items() if c_ == col), {k: n_ for (c_, k), n_ in sorted(rc.items()) if c_ == col},
        "| пустых после правил:", sum(not r[col] for r in reg.values()))

# ---------- 6. origin keys ----------
say("\n== стоп 6: origin_key, origin_type, iso3")
orig_key = {}
missing_key = sorted({r["origin_key"] for r in reg.values()} - set(types))
if missing_key: die("нет origin_type для ключей: %s" % missing_key)
for mid, r in reg.items():
    t = types[r["origin_key"]]; orig_key[mid] = r["origin_key"]
    r["origin_type"] = t["origin_type"]; r["origin_key"] = t["origin_key_en"]
    if r["origin_key"] != orig_key[mid]: log(mid, "origin_key", orig_key[mid], r["origin_key"], "English origin_key (RES table)")
conflict = {k for k in {r["origin_key"] for r in reg.values()} if len({r["origin_type"] for r in reg.values() if r["origin_key"] == k}) > 1}
if conflict: stop("у английского ключа два типа: %s" % sorted(conflict))
if any(r["iso3"] not in frame_iso for r in reg.values()): stop("iso3 вне каркаса")
if len(frame_iso) != 242: stop("в каркасе не 242 ADM0")
say("ключей (английских):", len({r["origin_key"] for r in reg.values()}), "| стран:", len({r["iso3"] for r in reg.values()}))

# ---------- 7. units, url, phrase ----------
say("\n== стоп 2, 3, 5: единицы, числа, фразы")
pc = []
for mid, r in reg.items():
    if r["unit"] not in UNITS: stop("%s: новое написание единицы «%s»" % (mid, r["unit"])); continue
    dim, std, mult = UNITS[r["unit"]]
    r["dimension"], r["unit_std"] = dim, std
    d_ = r["published_date"]
    prec = "" if not d_ else "day" if re.fullmatch(r"\d{4}-\d\d-\d\d", d_) else "month" if re.fullmatch(r"\d{4}-\d\d", d_) else "year" if re.fullmatch(r"\d{4}", d_) else None
    if prec is None: stop("%s: непонятный формат published_date «%s»" % (mid, d_)); prec = ""
    r["published_precision"] = prec
    r["value_low_std"], r["value_high_std"] = round(float(r["value_low"]) * mult, 6), round(float(r["value_high"]) * mult, 6)
    if not same_as_rule(r): stop("%s: value_low/high не совпали с value_as_written" % mid)
    u = quote(r["url"], safe=":/?#[]@!$&'()*+,;=%-._~")
    if u != r["url"]: fix(r, "url", u, "non-ASCII characters percent-encoded")
    if not re.match(r"https?://", r["url"]): stop("%s: нет открытого адреса: %s" % (mid, r["url"][:60]))
    h = find(r["_key"], r["phrase"])
    r["phrase_check"] = "FOUND" if h else "MISSING"
    nip = norm(r["value_as_written"]) in norm(r["phrase"])
    pc.append({"mention_id": mid, "phrase_check": r["phrase_check"], "variant": h, "value_in_phrase": nip})
    if not h: stop("%s: phrase_check MISSING" % mid)
    if not nip: stop("%s: числа нет во фразе" % mid)
say("FOUND:", sum(x["phrase_check"] == "FOUND" for x in pc), "из", len(pc), "| варианты:", dict(Counter(x["variant"] for x in pc)))

# ---------- 8. verbatim columns (stop 5a) ----------
say("\n== стоп 5а: непустые дословные значения есть в документе")
nf = []
for mid, r in reg.items():
    for col in ("scope_term", "attributed_to", "value_as_written", "doc_title"):
        if r[col] and not find(r["_key"], r[col]):
            nf.append({"mention_id": mid, "row_origin": r["row_origin"], "language": r["language"], "column": col, "value": r[col], "phrase": r["phrase"], "url": r["url"]})
say("не найдено значений:", len(nf))
if nf: stop("дословные колонки не FOUND после правил: %d значений (verbatim_not_found.csv)" % len(nf))

# ---------- period_year (SPEC r4 §4) ----------
say("\n== ref_period -> period_year")
Y = r"((?:19|20)\d\d)"
PERIOD = [("no year", r"(?:unspecified|past 12 months)?"),
          ("year", Y),
          ("within a year", Y + r"-(?:0[1-9]|1[0-2])(?:-\d\d)?"),
          ("within a year", Y + r"-end"),
          ("within a year", r"end of " + Y),
          ("within a year", r"(?:H[12]|[12]H|Q[1-4]|[1-4]T) " + Y),
          ("within a year", r"semester I{1,2} " + Y),
          ("within a year", r"mitten [a-z]+ " + Y),
          ("within a year", r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) " + Y),
          ("until a year", r"até " + Y),
          ("fiscal year", r"FY(\d\d)"),
          ("range", Y + r"-" + Y),
          ("range", Y + r"-(?:0[1-9]|1[0-2])~" + Y + r"-(?:0[1-9]|1[0-2])"),
          ("range", r"[a-z]+ " + Y + r" - [a-z]+ " + Y)]
def period_year(s_):
    """-> (kind, year or ''); None if the value has no rule. Ranges and fiscal years: the end year."""
    for kind, pat in PERIOD:
        m_ = re.fullmatch(pat, s_.strip())
        if not m_: continue
        if kind == "no year": return kind, ""
        y = m_.group(m_.lastindex)
        if kind == "fiscal year": y = "20" + y
        if kind == "range" and int(m_.group(1)) > int(y): return None
        return kind, y
    return None
PER, unparsed = [], []
for mid in sorted(reg):
    r = reg[mid]; got = period_year(r["ref_period"])
    if got is None: unparsed.append((mid, r["ref_period"])); r["period_year"] = ""; continue
    r["period_year"] = got[1]
    PER.append({"mention_id": mid, "ref_period": r["ref_period"], "kind": got[0], "period_year": got[1]})
say("разбор:", dict(Counter(x["kind"] for x in PER)))
say("значения ref_period без года:", dict(Counter(x["ref_period"] for x in PER if x["kind"] == "no year")))
say("не разобрано:", len(unparsed), unparsed)
if unparsed: stop("ref_period не разобран: %s" % unparsed)
TY = []
for mid in sorted(reg):
    r = reg[mid]; v = r["target_year"]
    if not v or re.fullmatch(Y, v): continue
    got = period_year(v)
    if got is None or not got[1]: stop("%s: target_year не по правилу: %s" % (mid, v)); continue
    TY.append((mid, v, got[1]))
    fix(r, "target_year", got[1], "target_year as a four-digit year, same rule as period_year (SPEC r5 §3)")
say("target_year переведён в год:", len(TY), TY)

# ---------- 9. language (G7) ----------
say("\n== стоп 8 (G7): нелатинские буквы только в дословных колонках")
g7 = [(mid, col, str(r.get(col, ""))) for mid, r in reg.items() for col in FIELDS if col not in VERBATIM and nonlatin(str(r.get(col, "")))]
say("нарушений в mentions:", len(g7))
for x in g7[:40]: say("  ", *x)
if g7: stop("G7: нелатиница вне дословных колонок: %d" % len(g7))
if len(reg) != N_ROWS: stop("строк %d, а SPEC r5 требует %d" % (len(reg), N_ROWS))

# ---------- outputs ----------
order = sorted(reg, key=lambda m_: (reg[m_]["iso3"], m_))
mentions = [{f: reg[m_].get(f, "") for f in FIELDS} for m_ in order]
for r in mentions:
    for f in ("value_low_std", "value_high_std"): r[f] = float(r[f])
    r["copies_seen"] = int(r["copies_seen"] or 0)

def skey(r, geo=True):
    rp = r["ref_period"] if r["quantity"] == "additions" else ""
    g_ = (r["geo_scope"], r["region"]) if geo else ("", "")
    return (r["iso3"], g_[0], g_[1], r["dc_scope"], r["quantity"], r["dimension"], r["period_year"], r["target_year"], rp)
def latest(ms):
    for prec in ("day", "month", "year"):
        v = [r["published_date"] for r in ms if r["published_precision"] == prec]
        if v: return max(v), prec
    return "", ""
def summarise(ms):
    groups = defaultdict(list)
    for r in ms: groups[skey(r)].append(r)
    out = []
    for key in sorted(groups):
        v = groups[key]; off = [r for r in v if r["publisher_type"] in OFFICIAL]
        stds = {r["unit_std"] for r in v}
        if len(stds) != 1: stop("в ключе сводки две единицы: %s" % (key,))
        last, prec = latest(v)
        lo, hi = min(r["value_low_std"] for r in v), max(r["value_high_std"] for r in v)
        out.append({"iso3": key[0], "geo_scope": key[1], "region": key[2], "dc_scope": key[3], "quantity": key[4], "dimension": key[5],
                    "period_year": key[6], "target_year": key[7], "ref_period": key[8],
                    "n_mentions": len(v), "n_origins": len({r["origin_key"] for r in v}),
                    "value_min": lo, "value_max": hi,
                    "min_ids": ";".join(sorted(r["mention_id"] for r in v if r["value_low_std"] == lo)),
                    "max_ids": ";".join(sorted(r["mention_id"] for r in v if r["value_high_std"] == hi)), "unit_std": stds.pop(),
                    "n_official": len(off), "official_min": min((r["value_low_std"] for r in off), default=None),
                    "official_max": max((r["value_high_std"] for r in off), default=None),
                    "latest_published": last, "latest_published_precision": prec, "status": "found"})
    return out
summary = summarise(mentions)
layer = []
by_iso = defaultdict(list)
for r in mentions: by_iso[r["iso3"]].append(r)
searched = {r["iso3"] for r in rows}
for iso in frame_iso:
    v = by_iso.get(iso, [])
    off = [r for r in v if r["publisher_type"] in OFFICIAL]
    if off: cat = "official"
    elif any(r["origin_type"] in OFFICIAL for r in v): cat = "official_via_media"
    elif v: cat = "non_official_only"
    else: cat = "not_found" if iso in searched else "not_checked"
    layer.append({"iso3": iso, "source_category": cat, "n_mentions": len(v), "n_origins": len({r["origin_key"] for r in v}),
                  "n_official": len(off), "latest_published": latest(v)[0], "latest_published_precision": latest(v)[1]})
unit_table = []
for u, (dim, std, mult) in sorted(UNITS.items(), key=lambda x: (x[1][0], x[0])):
    unit_table.append({"unit": u, "dimension": dim, "unit_std": std, "multiplier": mult, "n_mentions": sum(reg[r["mention_id"]]["unit"] == u for r in mentions)})

HIDDEN = "[non-Latin text: kept in the internal build log]"
public_log = []
for x in LOG:
    if x["mention_id"] not in reg: continue
    was, became = x["old"], x["new"]
    if nonlatin(was): was = HIDDEN
    if nonlatin(became) and not (x["field"] in VERBATIM and find(reg[x["mention_id"]]["_key"], became)): became = HIDDEN
    public_log.append({"mention_id": x["mention_id"], "field": x["field"], "was": was, "became": became, "basis": x["basis"]})
public_log.sort(key=lambda y: (y["mention_id"], y["field"]))          # stable: several edits of one field keep their order
for name, data in (("corrections_log", public_log), ("country_summary", summary), ("country_layer", layer)):
    for row in data:
        for col, v in row.items():
            if nonlatin(str(v)) and not (name == "corrections_log" and col == "became" and row["field"] in VERBATIM):
                stop("G7: нелатиница в %s.%s (%s)" % (name, col, row.get("mention_id", row.get("iso3"))))

say("\n== итоги")
say("mentions:", len(mentions), "| row_origin:", dict(Counter(r["row_origin"] for r in mentions)))
say("verification:", dict(Counter(r["verification"] for r in mentions)))
say("country_summary:", len(summary), "ключей | country_layer:", len(layer), dict(Counter(r["source_category"] for r in layer)))
say("журнал правок: публичный", len(public_log), "строк, внутренний", len(LOG))
multi = [x for x in summary if x["n_mentions"] > 1]
spread = [x for x in multi if x["value_min"] < x["value_max"]]
say("групп с несколькими строками:", len(multi), "| из них value_min < value_max:", len(spread),
    "| из них с двумя и более origin_key:", sum(x["n_origins"] > 1 for x in spread))
no_year = [r for r in mentions if not r["period_year"] and not r["target_year"]]
say("строк без period_year и без target_year:", len(no_year))
if len(no_year) != 101: stop("строк «год не указан» %d, а SPEC r5 ожидает 101" % len(no_year))
docs = defaultdict(list)
for r in mentions: docs[r["doc_sha256"]].append(r)
mixed = []
for h, v in sorted(docs.items(), key=lambda x: x[1][0]["mention_id"]):
    if len({(r["geo_scope"], r["region"]) for r in v}) > 1:
        mixed += [{"doc_sha256": h, "mention_id": r["mention_id"], "geo_scope": r["geo_scope"], "region": r["region"], "quantity": r["quantity"],
                   "value": g(r["value_low_std"]) + " " + r["unit_std"], "url": r["url"]} for r in v]
say("документов с разными geo_scope или region:", len({x["doc_sha256"] for x in mixed}), "| строк в них:", len(mixed))
say("published_precision:", dict(Counter(r["published_precision"] or "(empty)" for r in mentions)))

out = os.path.join(a.out, "draft_with_stops" if STOPS else "abf-dcpower-v" + VERSION)
internal = os.path.join(a.out, "internal")
for d in (out, internal):
    if os.path.isdir(d): shutil.rmtree(d)
    os.makedirs(d)
def write_csv(folder, name, data, cols=None, bom=False):
    cols = cols or (list(data[0]) if data else ["empty"])
    with open(os.path.join(folder, name), "w", newline="", encoding="utf-8-sig" if bom else "utf-8") as fh:
        w = csv.DictWriter(fh, cols, extrasaction="ignore", lineterminator="\n"); w.writeheader()
        for row in data:
            w.writerow({k: ("" if row.get(k) is None else g(row[k]) if isinstance(row.get(k), float) else row.get(k)) for k in cols})
def write_parquet(folder, name, data, floats, ints):
    cols = list(data[0])
    schema = pa.schema([(c_, pa.float64() if c_ in floats else pa.int64() if c_ in ints else pa.string()) for c_ in cols])
    pq.write_table(pa.Table.from_pylist(data, schema=schema), os.path.join(folder, name), compression="zstd")
write_csv(out, "mentions.csv", mentions, FIELDS)
write_parquet(out, "mentions.parquet", mentions, {"value_low_std", "value_high_std"}, {"copies_seen"})
write_csv(out, "country_summary.csv", summary)
write_parquet(out, "country_summary.parquet", summary, {"value_min", "value_max", "official_min", "official_max"}, {"n_mentions", "n_origins", "n_official"})
write_csv(out, "country_layer.csv", layer)
write_csv(internal, "unit_table.csv", unit_table, bom=True)
write_csv(out, "corrections_log.csv", public_log, ["mention_id", "field", "was", "became", "basis"])

# stop 7: the summary recomputed from the written mentions.csv
with open(os.path.join(out, "mentions.csv"), newline="", encoding="utf-8") as fh: back = list(csv.DictReader(fh))
for r in back:
    for f in ("value_low_std", "value_high_std"): r[f] = float(r[f])
again = summarise(back)
ok7 = again == summary
say("стоп 7: сводка, пересчитанная из записанного mentions.csv, совпадает:", ok7)
if not ok7: stop("сводка не совпала с пересчётом")

write_csv(internal, "corrections_log_internal.csv", LOG, ["mention_id", "field", "old", "new", "basis"], bom=True)
write_csv(internal, "verbatim_not_found.csv", nf, ["mention_id", "row_origin", "language", "column", "value", "phrase", "url"], bom=True)
write_csv(internal, "period_year.csv", PER, bom=True)
write_csv(internal, "rows_no_year.csv", no_year, ["mention_id", "iso3", "geo_scope", "region", "dc_scope", "quantity", "value_as_written", "ref_period", "publisher", "published_date", "url"], bom=True)
write_csv(internal, "rules_applied.csv", RULES, ["mention_id", "column", "rule", "was", "became"], bom=True)
write_csv(internal, "docs_mixed_geo.csv", mixed, ["doc_sha256", "mention_id", "geo_scope", "region", "quantity", "value", "url"], bom=True)
write_csv(internal, "units_internal.csv", [{"mention_id": m_, "unit": reg[m_]["unit"], "value_low": reg[m_]["value_low"], "value_high": reg[m_]["value_high"]} for m_ in order], bom=True)
write_csv(internal, "phrase_check.csv", pc, bom=True)
write_csv(internal, "origin_keys_map.csv", [{"mention_id": m_, "origin_key_source": orig_key[m_], "origin_key": reg[m_]["origin_key"]} for m_ in order], bom=True)
hashes = {n: {"bytes": os.path.getsize(os.path.join(out, n)), "sha256": sha(open(os.path.join(out, n), "rb").read())} for n in sorted(os.listdir(out))}
meta = {"dataset": "abf-dcpower", "version": VERSION, "status": "draft: stop checks failed" if STOPS else "built",
        "boundary_release": "abf-boundaries-v0.3.0", "tools": {"python": sys.version.split()[0], "pyarrow": pa.__version__, "poppler": POPPLER_VERSION},
        "inputs": inputs_log, "rows": {"mentions": len(mentions), "country_summary": len(summary), "country_layer": len(layer)}, "files": hashes}
with open(os.path.join(out, "build_meta.json"), "w", encoding="utf-8", newline="\n") as fh: json.dump(meta, fh, ensure_ascii=False, indent=1)
say("\n== выходы (SHA-256)")
for n, h in hashes.items(): say(" ", h["sha256"], h["bytes"], n)
say("\n== ИТОГ: стоп-замечаний", len(STOPS))
for s in STOPS: say(" -", s)
say("выпуск:" if not STOPS else "ЧЕРНОВИК (не выпуск):", os.path.abspath(out))
say("внутренние файлы:", os.path.abspath(internal))
with open(os.path.join(a.out, "build_report.txt"), "w", encoding="utf-8") as fh: fh.write("\n".join(LINES) + "\n")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if STOPS else 0)
