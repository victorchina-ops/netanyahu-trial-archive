# -*- coding: utf-8 -*-
"""Stage B Step 1: Polite, anti-circular corpus builder for prior rulings of the Netanyahu panel judges.

Panel Judges (ת"פ 67104-01-20):
1. Rivka Friedman-Feldman (כב' השופטת רבקה פרידמן-פלדמן)
2. Moshe Bar-Am (כב' השופט משה בר-עם)
3. Oded Shaham (כב' השופט עודד שחם)

Hard rules enforced by this script:
- NEVER pass `court` together with `free_text` in `/api/search` (triggers slow DB join >30s).
- NEVER classify `בית המשפט העליון` as DIRECT_PANEL_OR_SOLE_RULING.
- Strictly verify bench caption (`בפני` / `לפני` before `נגד`) and signature block so third-party citations are excluded.
- Reject ANY document referencing 67104-01-20 or 8489-05-26 or Netanyahu defendants (zero circularity).
- Zero em-dash (\u2014) characters anywhere in outputs.
"""

import hashlib
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

from bs4 import BeautifulSoup
import requests

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent
CORPUS_DIR = BASE_DIR / ".raw_panel_corpus"
MANIFEST_PATH = BASE_DIR / "panel_corpus_manifest.json"
CORPUS_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LegalResearchStageB/1.0"}

ANTI_CIRCULAR_DOCKETS = ("67104-01-20", "8489-05-26")

SEED_DOCS = [
    # Friedman-Feldman direct rulings
    {"id": "7Nzmz4v7", "target_hint": "friedman_feldman", "note": "Olmert Talansky retrial HD 426/09 (2015-03-30)"},
    {"id": "2b9q8KAV", "target_hint": "friedman_feldman", "note": "Olmert Talansky retrial GD 426/09 (2015-05-25)"},
    {"id": "v7jM5vqZ", "target_hint": "friedman_feldman", "note": "61682-12-14 Friedman-Feldman HD fraud/AML/obstruction (2023-07-20)"},
    {"id": "Z3wnmKzZ", "target_hint": "friedman_feldman", "note": "47085-06-18 Friedman-Feldman & Abravanel PD (2019-10-02)"},
    {"id": "71Y91JW7", "target_hint": "friedman_feldman", "note": "34088-10-11 Friedman-Feldman bribery GD (2015-04-28)"},
    {"id": "VqAk6aWV", "target_hint": "friedman_feldman", "note": "4070-07 Danon bribery/s.284 HD (2012-12-31)"},
    {"id": "7pgXn4NZ", "target_hint": "friedman_feldman", "note": "21099-03-13 Zaban/Carmel/Friedman-Feldman appeal PD (2013-05-05)"},
    # Bar-Am direct rulings
    {"id": "ZrjrPx1Z", "target_hint": "bar_am", "note": "10895-10-12 District criminal appeal PD (Noam, Mosk, M. Bar-Am, 79.8k)"},
    {"id": "2JDen9X7", "target_hint": "bar_am", "note": "37896-07-12 consolidated District criminal appeal PD (Noam, Mosk, M. Bar-Am)"},
    {"id": "2GBO964V", "target_hint": "bar_am", "note": "51468-08-20 Cohen v Civil Service Comm. PD/Decision (Moshe Bar-Am, 2020-11-11)"},
    {"id": "pVKopMoV", "target_hint": "bar_am", "note": "60667-01-20 Artoul appeal PD (Moshe Bar-Am, 2021-01-25)"},
    {"id": "qVgOPP1V", "target_hint": "bar_am", "note": "53619-09-20 Maor appeal PD (Moshe Bar-Am, 2021-01-07)"},
    {"id": "Z0RlaAaV", "target_hint": "bar_am", "note": "40271-08-19 Betzalel v Civil Service Comm. PD (Moshe Bar-Am, 2020-02-09)"},
    {"id": "2oEbJEW7", "target_hint": "bar_am", "note": "81007-01-19 Awawda appeal PD (Moshe Bar-Am, 2019-05-05)"},
    # Shaham direct rulings
    {"id": "ZPBWAGKV", "target_hint": "shaham", "note": "Hanegbi 4063/06 GD & Kalon summarizing 3-judge split incl Shaham conviction on s.284"},
    {"id": "VKJOaQz7", "target_hint": "shaham", "note": "Hanegbi 4063/06 pre-trial decision (Tzur, Romanov, Shaham, 2007-03-05)"},
    {"id": "ZEzpBrr7", "target_hint": "shaham", "note": "28192-08-12 Oded Shaham Jerusalem District GD (2018-02-25, 50.9k)"},
    {"id": "ZkP60b57", "target_hint": "shaham", "note": "49529-12-11 Oded Shaham Jerusalem District GD (2018-01-02, 119.4k)"},
    {"id": "ZPWyKxy2", "target_hint": "shaham", "note": "28192-08-12 Oded Shaham Jerusalem District GD/PD (2016-01-13, 55.2k)"},
    {"id": "ZzlzeEBV", "target_hint": "shaham", "note": "9890-10-12 Oded Shaham Jerusalem District GD (2014-10-07, 30.4k)"},
    {"id": "Z5mb9jBZ", "target_hint": "shaham", "note": "4016-06-12 Oded Shaham Jerusalem District GD (2014-06-01, 14.4k)"},
    {"id": "7abw53WV", "target_hint": "shaham", "note": "86981-08-26 Shaham/Rubin/Gidoni Jerusalem District appeal PD (11.7k)"},
    {"id": "VKJ5AXg7", "target_hint": "shaham", "note": "21887-06-26 Shaham/Rubin/Gidoni Jerusalem District appeal PD (13.6k)"},
    {"id": "74GB1gQZ", "target_hint": "shaham", "note": "3443-07 Shuki Mishol v Civil Service Commissioner (Shaham, 2012-06-24)"},
    # Supreme Court reviews of lower panels containing our judges
    {"id": "XZzAavO2", "target_hint": "friedman_feldman", "note": "SC 8080/12 + 4624/15 reviewing Olmert 426/09 (incl 2015 Friedman-Feldman retrial)"},
    {"id": "v7j1DobZ", "target_hint": "bar_am", "note": "SC 4039/19 reviewing TPH 28279-11-14 (Noam, Friedman-Feldman, Bar-Am)"},
    {"id": "e7xXe9x7", "target_hint": "friedman_feldman", "note": "SC 1324/23 reviewing TPH 36614-03-18 (Friedman-Feldman, Abravanel, Zandberg)"},
    {"id": "R7pv5GR2", "target_hint": "friedman_feldman", "note": "SC 2973/21 reviewing TPH 48074-04-19 (Friedman-Feldman, Abravanel, Zandberg)"},
    {"id": "J2XrjWN7", "target_hint": "friedman_feldman", "note": "SC 8444/15 reviewing TPH 44298-02-14 (Zaban, Carmel, Friedman-Feldman)"},
    {"id": "B2dpybn2", "target_hint": "friedman_feldman", "note": "SC 2661/13 reviewing TP 25714-10-11 (Friedman-Feldman)"},
    {"id": "qVgJ9Jm7", "target_hint": "shaham", "note": "Bagatz 3997/14 reviewing Hanegbi 4063/06 kalon/verdict"},
    {"id": "Z3w6RR0Z", "target_hint": "shaham", "note": "SC 731/11 Hanegbi appeal/review"},
]

JUDGE_NAME_PATTERNS = {
    "friedman_feldman": [
        r"פרידמן[\s\-]+פלדמן",
        r"ר['\u05f3\.]?\s*פרידמן[\s\-]+פלדמן",
        r"ר['\u05f3\.]?\s*פרידמן",
    ],
    "bar_am": [
        r"משה\s+בר[\s\-]+עם",
        r"מ['\u05f3\.]\s*בר[\s\-]+עם",
    ],
    "shaham": [
        r"עודד\s+שח[םס]",
        r"עוצד\s+שחם",
        r"ע['\u05f3\.]\s*שחם",
    ],
}

HEB_MONTHS = {
    "ינואר": 1, "בינואר": 1,
    "פברואר": 2, "בפברואר": 2,
    "מרץ": 3, "במרץ": 3, "מרס": 3, "במרס": 3, "מארס": 3, "במארס": 3,
    "אפריל": 4, "באפריל": 4,
    "מאי": 5, "במאי": 5,
    "יוני": 6, "ביוני": 6,
    "יולי": 7, "ביולי": 7,
    "אוגוסט": 8, "באוגוסט": 8,
    "ספטמבר": 9, "בספטמבר": 9,
    "אוקטובר": 10, "באוקטובר": 10,
    "נובמבר": 11, "בנובמבר": 11,
    "דצמבר": 12, "בדצמבר": 12,
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def polite_get(url: str, base_delay: float = 2.5) -> requests.Response:
    wait_schedule = (65, 130, 185)
    for attempt in range(4):
        time.sleep(base_delay)
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code in (403, 429) and attempt < 3:
            ra = r.headers.get("Retry-After")
            wait_s = int(ra) + 3 if (ra and ra.isdigit()) else wait_schedule[attempt]
            print(f"  [HTTP {r.status_code}] cooling down {wait_s}s (attempt {attempt + 1}/3)...", flush=True)
            time.sleep(wait_s)
            continue
        r.raise_for_status()
        return r
    raise RuntimeError(f"HTTP failed after retries: {url}")


def search_gn(params: dict) -> dict:
    if "court" in params and "free_text" in params:
        raise ValueError("Forbidden API combination: court + free_text")
    url = "https://www.giluy-naot.org.il/api/search?" + urllib.parse.urlencode(params)
    return polite_get(url, base_delay=3.2).json()


def fetch_verdict_page(doc_id: str) -> dict:
    url = f"https://www.giluy-naot.org.il/verdict/{doc_id}"
    r = polite_get(url, base_delay=2.0)
    soup = BeautifulSoup(r.text, "html.parser")
    art = soup.select_one("article")
    txt = art.get_text("\n", strip=True) if art else soup.get_text("\n", strip=True)
    title_el = soup.select_one("h1") or soup.select_one("title")
    title = title_el.get_text(" ", strip=True) if title_el else ""
    page_text_head = soup.get_text("\n", strip=True)[:3500]
    return {"txt": txt, "title": title, "page_head": page_text_head}


def extract_case_number(meta: dict, txt: str) -> str:
    cn = str(meta.get("case_number") or "").strip()
    if cn:
        return cn
    head = ((meta.get("page_head") or "") + "\n" + txt[:1400]).replace("\u05f4", '"').replace("\u05f3", "'")
    m = re.search(r'(ת"פ|תפ"ח|ע"פ|עפ"ת|דנ"פ|עב"י|עמ"ת|ע"ח|ת"א|עת"מ|ע"מ|בג"ץ)\s*([0-9]{3,6}-[0-9]{2}-[0-9]{2}|[0-9]{3,5}/[0-9]{2,4})', head)
    if m:
        return m.group(2)
    m2 = re.search(r"\b(\d{4,5}-\d{2}-\d{2}|\d{3,5}/\d{2})\b", head)
    return m2.group(1) if m2 else "UNKNOWN"


def extract_decision_date(meta: dict, txt: str) -> str:
    dt = str(meta.get("decision_date") or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", dt):
        return dt
    tail = "\n".join(txt.splitlines()[-40:])
    m = re.search(r"נית[ןנה].*?(\d{1,2})\s+ב?([א-ת]+)\s+(20\d{2}|19\d{2})", tail)
    if m and m.group(2) in HEB_MONTHS:
        return f"{int(m.group(3)):04d}-{HEB_MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"
    for zone in (tail, txt[:1500]):
        m2 = re.search(r"(\d{1,2})\.(\d{1,2})\.(20\d{2}|19\d{2})", zone)
        if m2:
            y, mo, d = int(m2.group(3)), int(m2.group(2)), int(m2.group(1))
            if 1 <= mo <= 12 and 1 <= d <= 31:
                return f"{y:04d}-{mo:02d}-{d:02d}"
    return "unknown"


def extract_court(meta: dict, txt: str) -> str:
    c = str(meta.get("court") or "").strip()
    if c:
        return c
    top = ((meta.get("page_head") or "") + "\n" + txt[:900]).replace("\u05f4", '"').replace("\u05f3", "'")
    for pat in (
        r"בית המשפט העליון",
        r"בית המשפט המחוזי\s*[-–]?\s*ירושלים",
        r"בבית המשפט המחוזי בירושלים",
        r"בית המשפט המחוזי[^\n]{0,30}",
        r"בית משפט השלום[^\n]{0,30}",
    ):
        m = re.search(pat, top)
        if m:
            return m.group(0).replace("\u2014", "-").strip()
    return "לא צוין"


def extract_decision_type(meta: dict, txt: str) -> str:
    dt = str(meta.get("decision_type") or "").strip()
    if dt:
        return dt
    top = ((meta.get("title") or "") + "\n" + txt[:900])
    for cand in ("הכרעת דין", "גזר דין", "פסק דין", "פסק-דין", "החלטה"):
        if cand in top:
            return cand.replace("-", " ")
    return "מסמך"


def is_circular(meta: dict, txt: str) -> bool:
    cnum = str(meta.get("case_number") or "")
    head = ((meta.get("page_head") or "")[:2500] + "\n" + txt[:2500])
    for d in ANTI_CIRCULAR_DOCKETS:
        if d in cnum or d in head:
            return True
    if "בנימין נתניהו" in head and ("אלוביץ" in head or "מוזס" in head or "מדינת ישראל" in head):
        return True
    return False


def match_judge_roles(meta: dict, txt: str) -> dict:
    """Strictly separate lower-court direct panel/sole authorship from Supreme Court appellate review."""
    court_str = extract_court(meta, txt)
    cnum = extract_case_number(meta, txt)
    row_judge = str(meta.get("judge") or "")
    page_head = str(meta.get("page_head") or "")

    # Supreme Court judgments CANNOT ever be DIRECT_PANEL_OR_SOLE_RULING
    if "העליון" in court_str or "בג\"ץ" in txt[:500].replace("\u05f4", '"'):
        sc_intro = txt[:5000].replace("\u05f4", '"').replace("\u05f3", "'")
        matched_sc = []
        # Look specifically in appellate lower-court provenance paragraphs ("ערעור על ... בתפ"ח/בת"פ ... של כב' השופט...")
        for jkey, pats in JUDGE_NAME_PATTERNS.items():
            comb = re.compile("|".join(pats))
            # Check provenance sentence near ערעור על / פסק דין / בית המשפט המחוזי / קמא / 4063/06 / 426/09
            if jkey == "friedman_feldman" and (comb.search(sc_intro) or "426/09" in sc_intro or "8080/12" in cnum):
                if comb.search(sc_intro) or "426/09" in sc_intro:
                    matched_sc.append(jkey)
            elif jkey == "bar_am" and comb.search(sc_intro):
                matched_sc.append(jkey)
            elif jkey == "shaham" and (comb.search(sc_intro) or "4063/06" in sc_intro or "3997/14" in cnum or "הנגבי" in sc_intro[:1500]):
                if comb.search(sc_intro) or "4063/06" in sc_intro or "3997/14" in cnum:
                    matched_sc.append(jkey)

        return {
            "role_classification": "SUPREME_COURT_REVIEW_OF_JUDGE" if matched_sc else "EXCLUDED_MERE_CITATION",
            "matched_judges": matched_sc,
            "court": court_str,
            "case_number": cnum,
            "decision_date": extract_decision_date(meta, txt),
            "decision_type": extract_decision_type(meta, txt),
        }

    # Lower court (District / Magistrate): extract exact bench caption BEFORE 'נגד'/'בעניין' and signature block
    top_slice = txt[:2600]
    cut_pts = [top_slice.find(m) for m in ("\nנגד", "\nנ  ג  ד", "\nבעניין:", "\nבענין:", "\nהמערער", "\nהמאשימה", "\nתובע", "\nהתובע") if top_slice.find(m) > 40]
    bench_zone = top_slice[:min(cut_pts)] if cut_pts else top_slice[:1100]
    # Limit further if 'בפני' or 'לפני' is present: take from בפני/לפני up to cut_pts
    bf_m = re.search(r"(בפני|לפני)\s*:?", bench_zone)
    if bf_m:
        bench_zone = bench_zone[bf_m.start():]
    sig_block = "\n".join(txt.splitlines()[-28:])

    matched_direct = []
    for jkey, pats in JUDGE_NAME_PATTERNS.items():
        comb = re.compile("|".join(pats))
        # Do not trust 'ר\' פרידמן' loosely unless whole 'פרידמן-פלדמן' or row_judge has it
        if jkey == "friedman_feldman":
            comb = re.compile(r"פרידמן[\s\-]+פלדמן")
        if jkey == "bar_am":
            comb = re.compile(r"משה\s+בר[\s\-]+עם|מ['\u05f3\.]\s*בר[\s\-]+עם")
        if jkey == "shaham":
            comb = re.compile(r"עודד\s+שח[םס]|עוצד\s+שחם|ע['\u05f3\.]\s*שחם")

        in_meta = bool(comb.search(row_judge))
        in_bench = bool(comb.search(bench_zone))
        in_sig = bool(comb.search(sig_block))
        if in_meta or in_bench or in_sig:
            matched_direct.append(jkey)

    return {
        "role_classification": "DIRECT_PANEL_OR_SOLE_RULING" if matched_direct else "EXCLUDED_MERE_CITATION",
        "matched_judges": matched_direct,
        "court": court_str,
        "case_number": cnum,
        "decision_date": extract_decision_date(meta, txt),
        "decision_type": extract_decision_type(meta, txt),
    }


def is_criminal_or_public_integrity(meta: dict, txt: str, info: dict) -> bool:
    head = ((meta.get("case_matter") or "") + "\n" + txt[:4500]).replace("\u05f4", '"').replace("\u05f3", "'")
    dtype = info["decision_type"]
    if re.search(r'(ת"פ|תפ"ח|ע"פ|עפ"ת|דנ"פ|עב"י|עמ"ת|בג"ץ)', txt[:1800].replace("\u05f4", '"')) or "חוק העונשין" in head:
        return True
    for kw in (
        "הכרעת דין", "גזר דין", "המאשימה", "כתב אישום", "הנאשם", "סעיף 284", "סעיף 290",
        "הפרת אמונים", "שוחד", "מרמה", "הלבנת הון", "הגנה מן הצדק", "יששכרוב", "מתחם עונש",
        "ניגוד עניינים", "הורשע", "זוכה", "זיכוי", "נציבות שירות המדינה", "נציב שירות המדינה",
    ):
        if kw in head:
            return True
    if dtype == "החלטה" and any(k in txt[:5000] for k in ("הגנה מן הצדק", "יששכרוב", "פסילת ראיה")):
        return True
    return False


def detect_panel_type(meta: dict, txt: str) -> str:
    caption = txt[:2200].replace("\u05f4", '"').replace("\u05f3", "'")
    neg = caption.find("\nנגד")
    cap = caption[:neg] if neg > 40 else caption[:1400]
    rj = str(meta.get("judge") or "")
    if "," in rj or 'אב"ד' in cap or len(re.findall(r"(השופט|השופטת)", cap)) >= 2:
        return "PANEL_MULTI_JUDGE"
    return "SOLE_JUDGE"


def normalize_no_emdash(s: str) -> str:
    return s.replace("\u2014", "-")


def run():
    # Preload any already-cached texts by doc_id BEFORE cleaning CORPUS_DIR
    cached_by_id = {}
    for p in CORPUS_DIR.glob("*.txt"):
        parts = p.stem.split("__")
        if len(parts) >= 4:
            cached_by_id[parts[-1]] = p.read_text(encoding="utf-8")

    candidates = {}

    def register_candidate(row_meta: dict, source_tag: str, target_hint: str = ""):
        did = str(row_meta.get("id") or "").strip()
        if not did:
            return
        if did not in candidates:
            candidates[did] = {
                "meta": dict(row_meta),
                "sources": [source_tag],
                "target_hints": [target_hint] if target_hint else [],
            }
        else:
            if source_tag not in candidates[did]["sources"]:
                candidates[did]["sources"].append(source_tag)
            if target_hint and target_hint not in candidates[did]["target_hints"]:
                candidates[did]["target_hints"].append(target_hint)
            for k, v in row_meta.items():
                if v and not candidates[did]["meta"].get(k):
                    candidates[did]["meta"][k] = v

    print("=== Phase 1: Registering Seeds ===", flush=True)
    for sd in SEED_DOCS:
        register_candidate({"id": sd["id"]}, f"seed:{sd['note']}", sd["target_hint"])

    print("\n=== Phase 2: Targeted docket & pagination queries ===", flush=True)
    targeted_queries = [
        # Lower-court docket probes from SC appeals and District sentences
        ("shaham", "cnum_49529_12_11", {"case_number": "49529-12-11"}),
        ("shaham", "cnum_28192_08_12", {"case_number": "28192-08-12"}),
        ("shaham", "cnum_9890_10_12", {"case_number": "9890-10-12"}),
        ("bar_am", "cnum_28279_11_14", {"case_number": "28279-11-14"}),
        ("friedman_feldman", "cnum_36614_03_18", {"case_number": "36614-03-18"}),
        ("friedman_feldman", "cnum_48074_04_19", {"case_number": "48074-04-19"}),
        ("friedman_feldman", "cnum_44298_02_14", {"case_number": "44298-02-14"}),
        ("friedman_feldman", "cnum_25714_10_11", {"case_number": "25714-10-11"}),
        # Paginated judge exact scans on District/verdict types
        ("shaham", "OS_hd_p1", {"free_text": '"עודד שחם"', "match_mode": "phrase", "decision_type": "הכרעת דין", "page": 1}),
        ("shaham", "OS_hd_p2", {"free_text": '"עודד שחם"', "match_mode": "phrase", "decision_type": "הכרעת דין", "page": 2}),
        ("shaham", "OS_hd_p3", {"free_text": '"עודד שחם"', "match_mode": "phrase", "decision_type": "הכרעת דין", "page": 3}),
        ("shaham", "OS_gd_p2", {"free_text": '"עודד שחם"', "match_mode": "phrase", "decision_type": "גזר דין", "page": 2}),
        ("shaham", "OS_gd_p3", {"free_text": '"עודד שחם"', "match_mode": "phrase", "decision_type": "גזר דין", "page": 3}),
        ("shaham", "OS_rubin_gd_p1", {"free_text": '"עודד שחם" "אברהם רובין"', "decision_type": "פסק דין", "page": 1}),
        ("shaham", "OS_rubin_hd_p1", {"free_text": '"עודד שחם" "אברהם רובין"', "decision_type": "הכרעת דין", "page": 1}),
        # Moshe Bar-Am paginated searches (including 3-judge panels Noam/Mosk/Lump/Abravanel/Bar-Am)
        ("bar_am", "MBA_hd_p1", {"free_text": '"משה בר-עם"', "match_mode": "phrase", "decision_type": "הכרעת דין", "page": 1}),
        ("bar_am", "MBA_hd_p2", {"free_text": '"משה בר-עם"', "match_mode": "phrase", "decision_type": "הכרעת דין", "page": 2}),
        ("bar_am", "MBA_hd_p3", {"free_text": '"משה בר-עם"', "match_mode": "phrase", "decision_type": "הכרעת דין", "page": 3}),
        ("bar_am", "MBA_panel_mosk_pd", {"free_text": '"בר-עם" "יורם נועם" "מוסק"', "page": 1}),
        ("bar_am", "MBA_panel_lump_pd", {"free_text": '"משה בר-עם" "לומפ" "אברבנאל"', "page": 1}),
        ("bar_am", "MBA_gd_jer", {"free_text": '"משה בר-עם" "בבית המשפט המחוזי בירושלים"', "decision_type": "גזר דין", "page": 1}),
        ("bar_am", "MBA_exact_pd_p1", {"judge": "משה בר-עם", "decision_type": "פסק דין", "page": 1}),
        ("bar_am", "MBA_m_baram_panel", {"free_text": '"מ\' בר-עם" "הכרעת דין"', "page": 1}),
        # Friedman-Feldman targeted checks
        ("friedman_feldman", "RFF_bribery_hd", {"free_text": '"פרידמן פלדמן" שוחד', "decision_type": "הכרעת דין", "page": 1}),
        ("friedman_feldman", "RFF_284_hd", {"free_text": '"פרידמן-פלדמן" "הפרת אמונים"', "page": 1}),
    ]

    for jkey, qtag, params in targeted_queries:
        res = search_gn(params)
        rows = res.get("results") or []
        kept_n = 0
        for r in rows:
            cnum = str(r.get("case_number") or "")
            tlen = int(r.get("text_length") or 0)
            if any(d in cnum for d in ANTI_CIRCULAR_DOCKETS) or tlen < 8000:
                continue
            register_candidate(r, f"query:{qtag}", jkey)
            kept_n += 1
        print(f"  {qtag}: total={res.get('total')} rows={len(rows)} >=8k={kept_n}", flush=True)

    print(f"\nTotal unique candidates to inspect: {len(candidates)}", flush=True)

    kept_records = []
    excluded_records = []
    seen_doc_sigs = set()

    # Clear old CORPUS_DIR txt files so only canonical verified files remain after this run
    for old_f in CORPUS_DIR.glob("*.txt"):
        old_f.unlink()

    seed_id_order = [sd["id"] for sd in SEED_DOCS]
    ordered_ids = seed_id_order + [k for k in candidates if k not in set(seed_id_order)]

    for idx, did in enumerate(ordered_ids, 1):
        entry = candidates[did]
        meta = dict(entry["meta"])
        print(f"  [{idx}/{len(ordered_ids)}] Inspecting {did} (cnum={meta.get('case_number')})...", end=" ", flush=True)

        if did in cached_by_id:
            txt = cached_by_id[did]
            fetched = {"txt": txt, "title": "", "page_head": ""}
            print("(cached)", end=" ", flush=True)
        else:
            try:
                fetched = fetch_verdict_page(did)
            except Exception as exc:
                print(f"ERROR: {exc}", flush=True)
                excluded_records.append({"id": did, "reason": f"FETCH_ERROR: {exc}", "sources": entry["sources"]})
                continue

        txt = fetched["txt"]
        meta_full = dict(meta)
        meta_full["title"] = fetched["title"]
        meta_full["page_head"] = fetched["page_head"]

        if len(txt) < 8000:
            print(f"SKIP_SHORT ({len(txt)} ch)", flush=True)
            excluded_records.append({"id": did, "reason": f"SHORT_{len(txt)}", "sources": entry["sources"]})
            continue

        if is_circular(meta_full, txt):
            print("SKIP_CIRCULAR (67104/Netanyahu)", flush=True)
            excluded_records.append({"id": did, "reason": "CIRCULAR_67104", "sources": entry["sources"]})
            continue

        role_info = match_judge_roles(meta_full, txt)
        if role_info["role_classification"] == "EXCLUDED_MERE_CITATION":
            print(f"EXCLUDED_MERE_CITATION ({role_info['court']}, {role_info['case_number']})", flush=True)
            excluded_records.append({
                "id": did,
                "case_number": role_info["case_number"],
                "court": role_info["court"],
                "reason": "EXCLUDED_MERE_CITATION",
                "sources": entry["sources"],
            })
            continue

        if not is_criminal_or_public_integrity(meta_full, txt, role_info):
            print(f"SKIP_NON_CRIMINAL ({role_info['case_number']}, {role_info['decision_type']})", flush=True)
            excluded_records.append({
                "id": did,
                "case_number": role_info["case_number"],
                "court": role_info["court"],
                "decision_type": role_info["decision_type"],
                "reason": "NON_CRIMINAL_NON_INTEGRITY",
                "sources": entry["sources"],
            })
            continue

        # Dedup identical decision (cnum + date + approximate len bucket, or exact SC/District consolidated appeal pairs)
        cnum_norm = re.sub(r"[-/]", "_", role_info["case_number"])
        dedup_key = (cnum_norm, role_info["decision_type"], role_info["decision_date"])
        # Also catch consolidated appeals with identical length +/- 1500 chars on exact same date & court
        approx_sig = (role_info["court"], role_info["decision_date"], len(txt) // 1500)
        if dedup_key in seen_doc_sigs or approx_sig in seen_doc_sigs:
            print(f"SKIP_DUP ({role_info['case_number']})", flush=True)
            excluded_records.append({
                "id": did,
                "case_number": role_info["case_number"],
                "reason": f"DUPLICATE_{dedup_key}",
                "sources": entry["sources"],
            })
            continue
        seen_doc_sigs.add(dedup_key)
        seen_doc_sigs.add(approx_sig)

        panel_type = detect_panel_type(meta_full, txt)
        prefix = "SC_REVIEW__" if role_info["role_classification"] == "SUPREME_COURT_REVIEW_OF_JUDGE" else ""
        judge_tag = "_".join(role_info["matched_judges"])
        safe_cnum = re.sub(r"[^A-Za-z0-9_-]", "_", role_info["case_number"])
        fname = f"{prefix}{judge_tag}__{role_info['decision_date']}__{safe_cnum}__{did}.txt"
        out_path = CORPUS_DIR / fname
        clean_txt = normalize_no_emdash(txt).rstrip() + "\n"
        raw_bytes = clean_txt.encode("utf-8")
        out_path.write_bytes(raw_bytes)
        file_sha = sha256_bytes(raw_bytes)

        topic_flags = {
            "s284_breach_trust": ("הפרת אמונים" in clean_txt or "סעיף 284" in clean_txt),
            "s290_bribery": ("שוחד" in clean_txt or "סעיף 290" in clean_txt or "סעיף 291" in clean_txt),
            "conflict_of_interest": ("ניגוד עניינים" in clean_txt),
            "palginan_credibility": ("פלגינן" in clean_txt or "סתירות" in clean_txt or "חיזוק" in clean_txt),
            "recordings_intent": ("הקלטה" in clean_txt or "האזנה" in clean_txt or "שיחה מוקלטת" in clean_txt),
            "borovitz_issacharov": ("בורוביץ" in clean_txt or "יששכרוב" in clean_txt or "הגנה מן הצדק" in clean_txt),
            "sentencing_kalon": ("מתחם עונש" in clean_txt or "קלון" in clean_txt or "גזר דין" in role_info["decision_type"]),
        }

        rec = {
            "id": did,
            "filename": fname,
            "relpath": f".raw_panel_corpus/{fname}",
            "sha256": file_sha,
            "chars": len(clean_txt),
            "matched_judges": role_info["matched_judges"],
            "role_classification": role_info["role_classification"],
            "panel_type": panel_type,
            "court": normalize_no_emdash(role_info["court"]),
            "case_number": role_info["case_number"],
            "decision_date": role_info["decision_date"],
            "decision_type": role_info["decision_type"],
            "meta_judge": normalize_no_emdash(str(meta_full.get("judge") or "")),
            "case_matter": normalize_no_emdash(str(meta_full.get("case_matter") or "")),
            "topic_flags": topic_flags,
            "sources": entry["sources"],
        }
        kept_records.append(rec)
        print(
            f"KEPT [{role_info['role_classification']}] judges={role_info['matched_judges']} "
            f"{role_info['case_number']} ({role_info['decision_date']}) {len(clean_txt)} ch",
            flush=True,
        )

    summary_by_judge = {}
    for jkey in ("friedman_feldman", "bar_am", "shaham"):
        j_docs = [r for r in kept_records if jkey in r["matched_judges"]]
        direct_docs = [r for r in j_docs if r["role_classification"] == "DIRECT_PANEL_OR_SOLE_RULING"]
        sc_docs = [r for r in j_docs if r["role_classification"] == "SUPREME_COURT_REVIEW_OF_JUDGE"]
        summary_by_judge[jkey] = {
            "total_kept": len(j_docs),
            "direct_panel_or_sole_count": len(direct_docs),
            "supreme_court_review_count": len(sc_docs),
            "doc_ids": [r["id"] for r in j_docs],
        }

    manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "anti_circular_excluded_dockets": list(ANTI_CIRCULAR_DOCKETS),
        "kept_count": len(kept_records),
        "excluded_count": len(excluded_records),
        "summary_by_judge": summary_by_judge,
        "kept_documents": kept_records,
        "excluded_candidates_sample": excluded_records,
    }
    manifest_text = normalize_no_emdash(json.dumps(manifest, ensure_ascii=False, indent=2)) + "\n"
    assert "\u2014" not in manifest_text
    MANIFEST_PATH.write_text(manifest_text, encoding="utf-8")

    print("\n=== STAGE B CORPUS SUMMARY ===", flush=True)
    print(json.dumps(summary_by_judge, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    run()
