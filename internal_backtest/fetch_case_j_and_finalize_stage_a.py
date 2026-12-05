# -*- coding: utf-8 -*-
"""Step 1B: Prospectively fetch pre-cutoff docs for case_J (36654-07-15) & prior history for Judge Rut Shpilberg-Cohen, and audit Stage A manifest."""

import datetime
import glob
import json
import os
import re
import sys
import time
import urllib.parse

from bs4 import BeautifulSoup
import requests

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRE_CACHE = os.path.join(BASE_DIR, ".raw_pre_verdict_cache")
HIST_CACHE = os.path.join(BASE_DIR, ".raw_judge_history_cache")
MANIFEST_PATH = os.path.join(HIST_CACHE, "judge_history_stage_a_manifest.json")

# HARD SECURITY BARRIER: case_J ground truth MUST NOT exist before SHA-256 lock
GT_J = glob.glob(os.path.join(BASE_DIR, "sealed_ground_truth", "case_J*"))
if GT_J:
    raise RuntimeError(f"SECURITY BREACH: case_J ground truth already exists: {GT_J}")

HEADERS = {"User-Agent": "Mozilla/5.0"}

HEB_MONTHS = {
    "ינואר": 1, "בינואר": 1,
    "פברואר": 2, "בפברואר": 2,
    "מרץ": 3, "במרץ": 3, "מארס": 3, "במארס": 3,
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

# Verified pre-cutoff IDs ONLY for case_J (cutoff <= 2019-10-29; verdict 2JD4bv97 dated 2019-10-30 is EXCLUDED!)
CASE_J_PRE_DOCS = [
    ("Zkmd1NGV", "2016-02-01", "DECISION"),
    ("2Wkwpyj2", "2017-03-29", "DECISION"),
    ("7xrJlM42", "2017-04-23", "DECISION"),
    ("ZvrKvMlZ", "2017-10-23", "DECISION"),
    ("ZzRM3OOZ", "2018-01-18", "PROTOCOL"),
]


def polite_get(url):
    time.sleep(2.2)
    for att in range(2):
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code in (403, 429) and att == 0:
            print(f"  [HTTP {r.status_code}] cooling down 62s...", flush=True)
            time.sleep(62)
            continue
        r.raise_for_status()
        return r
    raise RuntimeError(f"HTTP failed after retry: {url}")


def search_gn(params):
    return polite_get("https://www.giluy-naot.org.il/api/search?" + urllib.parse.urlencode(params)).json()


def fetch_article(doc_id, out_path):
    if os.path.exists(out_path) and os.path.getsize(out_path) > 100:
        with open(out_path, "r", encoding="utf-8") as f:
            return f.read()
    r = polite_get(f"https://www.giluy-naot.org.il/verdict/{doc_id}")
    art = BeautifulSoup(r.text, "html.parser").select_one("article")
    txt = art.get_text("\n", strip=True) if art else ""
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(txt + "\n")
    return txt


def header_has_presiding_judge(txt, surname_tokens):
    """Strict header check confirming the target judge is actually sitting (not prosecutor/registry note)."""
    top = txt[:1200]
    lines = [ln.strip() for ln in top.splitlines() if ln.strip()]
    for i, ln in enumerate(lines[:18]):
        window = ln + " " + (lines[i + 1] if i + 1 < len(lines) else "")
        if any(p in ln for p in ("בפני", "לפני", "בכני", "בפני:")):
            if any(tok in window for tok in surname_tokens):
                return True
    return False


def parse_dockets_in_header(txt):
    head = txt[:1000]
    found = set()
    for m in re.findall(r"\b\d{3,6}-\d{2}-\d{2}\b", head):
        found.add(m)
    for m in re.findall(r"\b\d{3,5}/\d{2,4}\b", head):
        found.add(m)
    return sorted(found)


def extract_internal_decision_date(txt, max_date_obj):
    footer = txt[-2200:]
    header = txt[:1500]
    sig_dates = []
    other_dates = []

    def parse_num(d_s, m_s, y_s):
        d, mo, y = int(d_s), int(m_s), int(y_s)
        if y < 100:
            y += 2000 if y < 40 else 1900
        if 1 <= mo <= 12 and 1 <= d <= 31 and 1995 <= y <= 2026:
            try:
                return datetime.date(y, mo, d)
            except ValueError:
                return None
        return None

    for zone in (footer, header):
        for m in re.finditer(r"ניתן(?:ה)?(?:\s+והודע(?:ה)?)?(?:\s+היום)?[^0-9\n]{0,40}?(\d{1,2})[./](\d{1,2})[./](20\d{2}|19\d{2}|\d{2})", zone):
            dt = parse_num(m.group(1), m.group(2), m.group(3))
            if dt:
                sig_dates.append(dt)
        for m in re.finditer(r"ניתן(?:ה)?(?:\s+והודע(?:ה)?)?(?:\s+היום)?[^0-9\n]{0,40}?(\d{1,2})\s+ב?([א-ת]+)\s+(20\d{2}|19\d{2})", zone):
            mo = HEB_MONTHS.get(m.group(2)) or HEB_MONTHS.get("ב" + m.group(2))
            if mo:
                try:
                    sig_dates.append(datetime.date(int(m.group(3)), mo, int(m.group(1))))
                except ValueError:
                    pass

    if sig_dates:
        chosen = max(sig_dates)
        return ("AFTER_CUTOFF:" + chosen.isoformat()) if chosen > max_date_obj else chosen.isoformat()

    for zone in (header, footer):
        for ln in zone.splitlines():
            if any(skip in ln for skip in ("טיעונים לעונש", "קובע ל", "נדחה ל", "שירות המבחן")):
                continue
            for m in re.finditer(r"(\d{1,2})[./](\d{1,2})[./](20\d{2}|19\d{2})", ln):
                dt = parse_num(m.group(1), m.group(2), m.group(3))
                if dt:
                    other_dates.append(dt)
            for m in re.finditer(r"(\d{1,2})\s+ב?([א-ת]+)\s+(20\d{2}|19\d{2})", ln):
                mo = HEB_MONTHS.get(m.group(2)) or HEB_MONTHS.get("ב" + m.group(2))
                if mo:
                    try:
                        other_dates.append(datetime.date(int(m.group(3)), mo, int(m.group(1))))
                    except ValueError:
                        pass

    if not other_dates:
        return None
    chosen = max(other_dates)
    return ("AFTER_CUTOFF:" + chosen.isoformat()) if chosen > max_date_obj else chosen.isoformat()


def main():
    os.makedirs(PRE_CACHE, exist_ok=True)
    pre_items = []
    for did, dt, kind in CASE_J_PRE_DOCS:
        assert dt <= "2019-10-29"
        p = os.path.join(PRE_CACHE, f"case_J_{kind}_{dt}_{did}.txt")
        txt = fetch_article(did, p)
        assert "2JD4bv97" not in txt
        pre_items.append({"id": did, "date": dt, "kind": kind, "chars": len(txt), "cache_path": p})
        print(f"[case_J PRE] {kind} {dt} {did} -> {len(txt)} chars", flush=True)

    meta_j_path = os.path.join(PRE_CACHE, "stage_a_case_J_meta.json")
    with open(meta_j_path, "w", encoding="utf-8") as f:
        json.dump({"case_J": pre_items}, f, ensure_ascii=False, indent=2)

    # Fetch Judge רות שפילברג-כהן prior history <= 2019-10-29
    max_date = "2019-10-29"
    max_dt_obj = datetime.date.fromisoformat(max_date)
    excl_dockets = {"36654-07-15", "36554-07-15", "15- 36554-07"}
    seen_ids = set()
    seen_dockets = set()
    v_items = []

    print("\n=== FETCHING PRIOR RULINGS FOR case_J (רות שפילברג-כהן <= 2019-10-29) ===", flush=True)
    for phrase in ("רות שפילברג כהן", "רות שפילברג-כהן"):
        for pg in ("1", "2", "3", "4"):
            res = search_gn({
                "free_text": phrase,
                "match_mode": "phrase",
                "decision_type": "הכרעת דין",
                "date_to": max_date,
                "page": pg,
            })
            rows = res.get("results") or []
            if pg == "1":
                print(f"  phrase='{phrase}' HD total={res.get('total')}", flush=True)
            if not rows:
                break
            for row in rows:
                did = str(row.get("id") or "").strip()
                cnum = str(row.get("case_number") or "").strip()
                api_dt = str(row.get("decision_date") or "").strip()
                tlen = int(row.get("text_length") or 0)
                rj = str(row.get("judge") or "")
                if not did or not cnum or did in seen_ids or cnum in excl_dockets:
                    continue
                if api_dt and api_dt > max_date:
                    continue
                if tlen < 6500:
                    continue
                if rj and "שפילברג" not in rj:
                    continue
                out_p = os.path.join(HIST_CACHE, f"case_J_V_{did}_{api_dt}.txt")
                txt = fetch_article(did, out_p)
                if "לוחאי" in txt or "36654-07-15" in txt or "36554-07-15" in txt:
                    continue
                if not header_has_presiding_judge(txt, ["שפילברג"]):
                    continue
                if not any(k in txt for k in ("חקירה נגדית", "פרשת התביעה", "פרשת ההגנה", "שמיעת ראיות", "נשמעו ראיות", "עדי התביעה", "מהימנות", "הוכחות")):
                    continue
                if "הסדר טיעון" in txt[:1500] and "הודה" in txt[:1500] and "חקירה נגדית" not in txt:
                    continue
                internal_dt = extract_internal_decision_date(txt, max_dt_obj)
                if not internal_dt or internal_dt.startswith("AFTER_CUTOFF"):
                    continue
                sig = frozenset(parse_dockets_in_header(txt) or [cnum])
                if sig & excl_dockets or any(d in s for s in seen_dockets for d in sig):
                    continue
                seen_ids.add(did)
                seen_dockets.add(sig)
                v_items.append({
                    "id": did,
                    "case_number": cnum,
                    "dockets_in_header": sorted(sig),
                    "api_date": api_dt,
                    "internal_date": internal_dt,
                    "judge": rj or "רות שפילברג-כהן",
                    "court": str(row.get("court") or ""),
                    "matter": str(row.get("case_matter") or ""),
                    "chars": len(txt),
                    "source": "chronological",
                    "path": out_p,
                })
                print(f"  + case_J HD #{len(v_items)}: {cnum} | {internal_dt} | {len(txt)} ch | {str(row.get('case_matter') or '')[:45]}", flush=True)
                if len(v_items) >= 15:
                    break
            if len(v_items) >= 15:
                break
        if len(v_items) >= 15:
            break

    s_items = []
    seen_s_dockets = set()
    for phrase in ("רות שפילברג כהן", "רות שפילברג-כהן"):
        for pg in ("1", "2", "3", "4"):
            res = search_gn({
                "free_text": phrase,
                "match_mode": "phrase",
                "decision_type": "גזר דין",
                "date_to": max_date,
                "page": pg,
            })
            rows = res.get("results") or []
            if pg == "1":
                print(f"  phrase='{phrase}' GD total={res.get('total')}", flush=True)
            if not rows:
                break
            for row in rows:
                did = str(row.get("id") or "").strip()
                cnum = str(row.get("case_number") or "").strip()
                api_dt = str(row.get("decision_date") or "").strip()
                tlen = int(row.get("text_length") or 0)
                rj = str(row.get("judge") or "")
                if not did or not cnum or did in seen_ids or cnum in excl_dockets:
                    continue
                if api_dt and api_dt > max_date:
                    continue
                if tlen < 6500:
                    continue
                if rj and "שפילברג" not in rj:
                    continue
                out_p = os.path.join(HIST_CACHE, f"case_J_S_{did}_{api_dt}.txt")
                txt = fetch_article(did, out_p)
                if "לוחאי" in txt or "36654-07-15" in txt or "36554-07-15" in txt:
                    continue
                if not header_has_presiding_judge(txt, ["שפילברג"]):
                    continue
                if "הורשע" not in txt or "מתחם" not in txt:
                    continue
                internal_dt = extract_internal_decision_date(txt, max_dt_obj)
                if not internal_dt or internal_dt.startswith("AFTER_CUTOFF"):
                    continue
                sig = frozenset(parse_dockets_in_header(txt) or [cnum])
                if sig & excl_dockets or any(d in s for s in seen_s_dockets for d in sig):
                    continue
                seen_ids.add(did)
                seen_s_dockets.add(sig)
                s_items.append({
                    "id": did,
                    "case_number": cnum,
                    "dockets_in_header": sorted(sig),
                    "api_date": api_dt,
                    "internal_date": internal_dt,
                    "judge": rj or "רות שפילברג-כהן",
                    "matter": str(row.get("case_matter") or ""),
                    "chars": len(txt),
                    "source": "chronological",
                    "path": out_p,
                })
                print(f"  + case_J GD #{len(s_items)}: {cnum} | {internal_dt} | {len(txt)} ch", flush=True)
                if len(s_items) >= 7:
                    break
            if len(s_items) >= 7:
                break
        if len(s_items) >= 7:
            break

    # Audit and finalize judge_history_stage_a_manifest.json
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # Filter case_A & case_F strictly to rulings authored by the target sitting judge in header
    clean_a_v = []
    for it in manifest["case_A"]["verdicts"]:
        if it["id"] == "2Go1qlr2":
            continue
        with open(it["path"], "r", encoding="utf-8") as f:
            t = f.read()
        if header_has_presiding_judge(t, ["עינת רון"]):
            clean_a_v.append(it)
    clean_a_s = []
    for it in manifest["case_A"]["sentences"]:
        with open(it["path"], "r", encoding="utf-8") as f:
            t = f.read()
        if header_has_presiding_judge(t, ["עינת רון"]):
            clean_a_s.append(it)

    clean_f_v = []
    for it in manifest["case_F"]["verdicts"]:
        with open(it["path"], "r", encoding="utf-8") as f:
            t = f.read()
        if header_has_presiding_judge(t, ["דולב להמן", "דולב-להמן"]):
            clean_f_v.append(it)
    clean_f_s = []
    for it in manifest["case_F"]["sentences"]:
        with open(it["path"], "r", encoding="utf-8") as f:
            t = f.read()
        if header_has_presiding_judge(t, ["דולב להמן", "דולב-להמן"]):
            clean_f_s.append(it)

    manifest["case_A"]["verdicts"] = clean_a_v
    manifest["case_A"]["sentences"] = clean_a_s
    manifest["case_F"]["verdicts"] = clean_f_v
    manifest["case_F"]["sentences"] = clean_f_s
    manifest["case_D"] = {
        "status": "EXCLUDED_CORPUS_SPARSITY",
        "judge": "מורן מרגלית",
        "max_date": "2022-09-05",
        "verified_contested_verdicts_count": 1,
        "verified_verdicts_ids": ["7Lqm4qQV"],
        "verified_substantive_sentences_ids": ["71qEz6p7", "VK1OLmYZ"],
        "reason": "Only 1 contested criminal הכרעת דין prior to 2022-09-05 in public repository; earlier hits were prosecutorial appearances or brief plea/administrative orders. Replaced by case_J.",
    }
    manifest["case_J"] = {
        "judge": "רות שפילברג-כהן",
        "max_date": max_date,
        "verdicts": v_items,
        "sentences": s_items,
    }

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("\n=== FINAL STAGE A HISTORY MANIFEST SUMMARY ===")
    for ck in ("case_A", "case_F", "case_J"):
        print(f"  {ck}: HD={len(manifest[ck]['verdicts'])}, GD={len(manifest[ck]['sentences'])}")
    print(f"  case_D: {manifest['case_D']['status']} (HD=1)")


if __name__ == "__main__":
    main()
