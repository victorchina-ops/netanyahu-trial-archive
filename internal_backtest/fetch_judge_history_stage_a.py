# -*- coding: utf-8 -*-
"""Step 1 of Stage A: Polite pre-cutoff prior ruling fetcher for criminal judges of case_A, case_D, case_F."""

import datetime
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
CACHE_DIR = os.path.join(BASE_DIR, ".raw_judge_history_cache")
os.makedirs(CACHE_DIR, exist_ok=True)
MANIFEST_PATH = os.path.join(CACHE_DIR, "judge_history_stage_a_manifest.json")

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

REQUEST_COUNT = 0


def polite_get(url):
    global REQUEST_COUNT
    time.sleep(2.2)
    REQUEST_COUNT += 1
    for attempt in range(2):
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code in (403, 429) and attempt == 0:
            print(f"  [HTTP {r.status_code}] sleeping 62s before retry...", flush=True)
            time.sleep(62)
            REQUEST_COUNT += 1
            continue
        r.raise_for_status()
        return r
    raise RuntimeError(f"Failed request after retry: {url}")


def search_gn(params):
    url = "https://www.giluy-naot.org.il/api/search?" + urllib.parse.urlencode(params)
    return polite_get(url).json()


def fetch_article(doc_id, out_path):
    if os.path.exists(out_path) and os.path.getsize(out_path) > 500:
        with open(out_path, "r", encoding="utf-8") as f:
            return f.read()
    url = f"https://www.giluy-naot.org.il/verdict/{doc_id}"
    r = polite_get(url)
    soup = BeautifulSoup(r.text, "html.parser")
    art = soup.select_one("article")
    txt = art.get_text("\n", strip=True) if art else ""
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(txt + "\n")
    return txt


def parse_dockets_in_header(txt):
    """Extract normalized docket identifiers in the top 1000 chars for deduplication and exclusion."""
    head = txt[:1000]
    found = set()
    for m in re.findall(r"\b\d{3,6}-\d{2}-\d{2}\b", head):
        found.add(m)
    for m in re.findall(r"\b\d{3,5}/\d{2,4}\b", head):
        found.add(m)
    return sorted(found)


def extract_internal_decision_date(txt, max_date_obj):
    """Extract internal signature/header decision date from article text; return ISO str if verified <= max_date."""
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

    # Priority 1: Explicit signature formula 'ניתן היום ... DD.MM.YYYY' or Hebrew month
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
        # Use signature date directly; if multiple signature lines, take latest signature date
        chosen = max(sig_dates)
        if chosen > max_date_obj:
            return "AFTER_CUTOFF:" + chosen.isoformat()
        return chosen.isoformat()

    # Fallback: Header dates or standalone 'היום DD.MM.YYYY' (ignoring sentencing scheduling lines like 'טיעונים לעונש ליום ...')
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
    if chosen > max_date_obj:
        return "AFTER_CUTOFF:" + chosen.isoformat()
    return chosen.isoformat()


def check_target_leak(txt, cnum, cfg):
    if cnum in cfg["exclude_dockets"]:
        return True
    head_dockets = set(parse_dockets_in_header(txt))
    if head_dockets & cfg["exclude_dockets"]:
        return True
    for pat in cfg["exclude_text_regex"]:
        if re.search(pat, txt):
            return True
    return False


def is_contested_verdict(txt):
    markers = (
        "חקירה נגדית",
        "פרשת התביעה",
        "פרשת ההגנה",
        "שמיעת ראיות",
        "נשמעו ראיות",
        "עדי התביעה",
        "מהימנות",
        "הוכחות",
        "סיכומים",
    )
    if not any(k in txt for k in markers):
        return False
    intro = txt[:1600]
    if "הסדר טיעון" in intro and "הודה" in intro and "חקירה נגדית" not in txt and "שמיעת ראיות" not in txt:
        return False
    return True


def is_penal_relevant(txt, row):
    matter = str(row.get("case_matter") or "")
    head = txt[:2000]
    # Filter out pure administrative/planning/licensing unless violent/penal
    if "חוק העונשין" in matter or "פקודת הסמים" in matter or "חוק העונשין" in head or "פקודת הסמים" in head:
        return True
    # Keep cases involving Assault / Police / Protection order even if matter field is blank
    for kw in ("תקיפה", "חבלה", "תקיפת שוטר", "הפרעה לשוטר", "אלימות", "איומים", "הפרת הוראה חוקית", "צו הגנה", "סמים", "הגנה מן הצדק", "אכיפה בררנית", "העלבת עובד ציבור", "פציעה"):
        if kw in head[:1500]:
            return True
    return False


CONFIGS = {
    "case_A": {
        "judge": "עינת רון",
        "query_phrase": "עינת רון",
        "judge_verify_tokens": ["עינת רון", "רון"],
        "max_date": "2022-06-21",
        "exclude_dockets": {"70314-11-20", "47594-09-22"},
        "exclude_text_regex": [r"גואטה", r"גו\s*אטה", r"גורביץ", r"70314-11-20", r"47594-09-22"],
        "min_hd_len": 9000,
        "min_gd_len": 8000,
        "want_hd": 15,
        "want_gd": 6,
        "hd_pages": 6,
        "gd_pages": 5,
        "domain_queries": [
            '"עינת רון" תקיפה שוטר',
            '"עינת רון" הגנה מן הצדק אכיפה בררנית',
            '"עינת רון" תקיפה סתם 379',
        ],
        "gd_domain_queries": [
            '"עינת רון" ביטול הרשעה הלכת כתב',
            '"עינת רון" תקיפת שוטר מתחם',
        ],
    },
    "case_D": {
        "judge": "מורן מרגלית",
        "query_phrase": "מורן מרגלית",
        "judge_verify_tokens": ["מורן מרגלית", "מרגלית"],
        "max_date": "2022-09-05",
        "exclude_dockets": {"33913-10-21", "39385-10-22"},
        "exclude_text_regex": [r"שמעון\s+הגר", r"שמעון\s+אגר", r"אבולא?פיה", r"תולסן", r"33913-10-21", r"39385-10-22"],
        "min_hd_len": 4500,
        "min_gd_len": 4500,
        "want_hd": 15,
        "want_gd": 6,
        "hd_pages": 5,
        "gd_pages": 4,
        "domain_queries": [
            '"מורן מרגלית" תקיפה חבלה',
            '"מורן מרגלית" שוטר סמים',
        ],
        "gd_domain_queries": [
            '"מורן מרגלית" מתחם עבודות שירות',
        ],
    },
    "case_F": {
        "judge": "זהר דולב להמן",
        "query_phrase": "דולב להמן",
        "judge_verify_tokens": ["דולב להמן", "דולב-להמן"],
        "max_date": "2025-07-18",
        "exclude_dockets": {"70182-09-24", "39149-06-25", "49167-10-25"},
        "exclude_text_regex": [r"מיכאל\s+שיין", r"מריה\s+שיין", r"זורבין", r"70182-09-24", r"39149-06-25", r"49167-10-25"],
        "min_hd_len": 8000,
        "min_gd_len": 7000,
        "want_hd": 15,
        "want_gd": 6,
        "hd_pages": 7,
        "gd_pages": 6,
        "domain_queries": [
            '"דולב להמן" בת זוג 382',
            '"דולב להמן" צו הגנה הפרת הוראה חוקית',
            '"דולב להמן" תקיפה 380 חבלה',
        ],
        "gd_domain_queries": [
            '"דולב להמן" אלימות במשפחה מתחם',
            '"דולב להמן" בת זוג מאסר מתחם',
        ],
    },
}


def judge_matches(row, txt, cfg):
    rj = str(row.get("judge") or "")
    header = txt[:1500] + "\n" + txt[-800:]
    for tok in cfg["judge_verify_tokens"]:
        if tok in rj:
            return True
    # Also check header/signature if judge metadata truncated or multi-judge
    return any(tok in header for tok in cfg["judge_verify_tokens"])


def run_for_case(ck, cfg):
    max_date_obj = datetime.date.fromisoformat(cfg["max_date"])
    print(f"\n================ {ck}: {cfg['judge']} (cutoff <= {cfg['max_date']}) ================", flush=True)

    hd_items = []
    seen_doc_ids = set()
    seen_docket_keys = set()

    def process_hd_row(row, source_tag):
        doc_id = str(row.get("id") or "").strip()
        cnum = str(row.get("case_number") or "").strip()
        api_dt = str(row.get("decision_date") or "").strip()
        tlen = int(row.get("text_length") or 0)
        if not doc_id or not cnum or doc_id in seen_doc_ids or cnum in cfg["exclude_dockets"]:
            return False
        if api_dt and api_dt > cfg["max_date"]:
            return False
        if tlen < cfg["min_hd_len"]:
            return False
        rj = str(row.get("judge") or "")
        if rj and not any(tok in rj for tok in cfg["judge_verify_tokens"]):
            # In panel or mis-indexed metadata, allow only if domain query and will verify inside header
            if source_tag == "chronological":
                return False

        out_path = os.path.join(CACHE_DIR, f"{ck}_V_{doc_id}_{api_dt or 'nodate'}.txt")
        txt = fetch_article(doc_id, out_path)
        if not judge_matches(row, txt, cfg):
            return False
        if check_target_leak(txt, cnum, cfg):
            print(f"  [SKIP LEAK/EXCLUDED] {cnum} ({doc_id})", flush=True)
            return False
        if not is_contested_verdict(txt):
            return False
        if not is_penal_relevant(txt, row):
            return False

        internal_dt = extract_internal_decision_date(txt, max_date_obj)
        if not internal_dt or internal_dt.startswith("AFTER_CUTOFF"):
            print(f"  [SKIP DATE CHECK] {cnum} ({doc_id}) api_dt={api_dt} internal={internal_dt}", flush=True)
            return False

        docket_sig = frozenset(parse_dockets_in_header(txt) or [cnum])
        if any(d in s for s in seen_docket_keys for d in docket_sig):
            print(f"  [SKIP JOINED DUP] {cnum} ({doc_id}) sig={sorted(docket_sig)}", flush=True)
            return False

        seen_doc_ids.add(doc_id)
        seen_docket_keys.add(docket_sig)
        hd_items.append({
            "id": doc_id,
            "case_number": cnum,
            "dockets_in_header": sorted(docket_sig),
            "api_date": api_dt,
            "internal_date": internal_dt,
            "judge": str(row.get("judge") or "").strip(),
            "court": str(row.get("court") or "").strip(),
            "matter": str(row.get("case_matter") or "").strip(),
            "chars": len(txt),
            "source": source_tag,
            "path": out_path,
        })
        print(f"  + HD #{len(hd_items)} [{source_tag}]: {cnum} | api={api_dt} internal={internal_dt} | {len(txt)} ch | {str(row.get('case_matter') or '')[:48]}", flush=True)
        return True

    # Phase 1: Unbiased chronological scan
    for pg in range(1, cfg["hd_pages"] + 1):
        res = search_gn({
            "free_text": cfg["query_phrase"],
            "match_mode": "phrase",
            "decision_type": "הכרעת דין",
            "date_to": cfg["max_date"],
            "page": str(pg),
        })
        rows = res.get("results") or []
        if pg == 1:
            print(f"  Chronological HD total={res.get('total')}", flush=True)
        if not rows:
            break
        for row in rows:
            process_hd_row(row, "chronological")
            if len(hd_items) >= cfg["want_hd"]:
                break
        if len(hd_items) >= cfg["want_hd"]:
            break

    # Phase 2: Targeted domain queries for analogous criminal offenses (tagged domain_supplement)
    for dq in cfg["domain_queries"]:
        res = search_gn({
            "free_text": dq,
            "decision_type": "הכרעת דין",
            "date_to": cfg["max_date"],
            "page": "1",
        })
        rows = res.get("results") or []
        for row in rows[:8]:
            process_hd_row(row, "domain_supplement")
            if len(hd_items) >= cfg["want_hd"] + 4:
                break

    # Phase 3: Sentencing (גזר דין)
    gd_items = []
    seen_gd_dockets = set()

    def process_gd_row(row, source_tag):
        doc_id = str(row.get("id") or "").strip()
        cnum = str(row.get("case_number") or "").strip()
        api_dt = str(row.get("decision_date") or "").strip()
        tlen = int(row.get("text_length") or 0)
        if not doc_id or not cnum or doc_id in seen_doc_ids or cnum in cfg["exclude_dockets"]:
            return False
        if api_dt and api_dt > cfg["max_date"]:
            return False
        if tlen < cfg["min_gd_len"]:
            return False
        out_path = os.path.join(CACHE_DIR, f"{ck}_S_{doc_id}_{api_dt or 'nodate'}.txt")
        txt = fetch_article(doc_id, out_path)
        if not judge_matches(row, txt, cfg):
            return False
        if check_target_leak(txt, cnum, cfg):
            return False
        if "הורשע" not in txt or "מתחם" not in txt:
            return False
        internal_dt = extract_internal_decision_date(txt, max_date_obj)
        if not internal_dt or internal_dt.startswith("AFTER_CUTOFF"):
            return False
        docket_sig = frozenset(parse_dockets_in_header(txt) or [cnum])
        if any(d in s for s in seen_gd_dockets for d in docket_sig):
            return False
        seen_doc_ids.add(doc_id)
        seen_gd_dockets.add(docket_sig)
        gd_items.append({
            "id": doc_id,
            "case_number": cnum,
            "dockets_in_header": sorted(docket_sig),
            "api_date": api_dt,
            "internal_date": internal_dt,
            "judge": str(row.get("judge") or "").strip(),
            "matter": str(row.get("case_matter") or "").strip(),
            "chars": len(txt),
            "source": source_tag,
            "path": out_path,
        })
        print(f"  + GD #{len(gd_items)} [{source_tag}]: {cnum} | api={api_dt} internal={internal_dt} | {len(txt)} ch", flush=True)
        return True

    for pg in range(1, cfg["gd_pages"] + 1):
        res = search_gn({
            "free_text": cfg["query_phrase"],
            "match_mode": "phrase",
            "decision_type": "גזר דין",
            "date_to": cfg["max_date"],
            "page": str(pg),
        })
        rows = res.get("results") or []
        if pg == 1:
            print(f"  Chronological GD total={res.get('total')}", flush=True)
        if not rows:
            break
        for row in rows:
            process_gd_row(row, "chronological")
            if len(gd_items) >= cfg["want_gd"]:
                break
        if len(gd_items) >= cfg["want_gd"]:
            break

    for dq in cfg["gd_domain_queries"]:
        res = search_gn({
            "free_text": dq,
            "decision_type": "גזר דין",
            "date_to": cfg["max_date"],
            "page": "1",
        })
        for row in (res.get("results") or [])[:6]:
            process_gd_row(row, "domain_supplement")
            if len(gd_items) >= cfg["want_gd"] + 2:
                break

    return {
        "judge": cfg["judge"],
        "max_date": cfg["max_date"],
        "verdicts": hd_items,
        "sentences": gd_items,
    }


def main():
    manifest = {}
    for ck, cfg in CONFIGS.items():
        manifest[ck] = run_for_case(ck, cfg)
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"\nDONE! Total HTTP requests={REQUEST_COUNT}. Saved manifest to {MANIFEST_PATH}", flush=True)
    for ck, data in manifest.items():
        print(f"  {ck}: HD={len(data['verdicts'])} (chron={sum(1 for x in data['verdicts'] if x['source']=='chronological')}, supp={sum(1 for x in data['verdicts'] if x['source']=='domain_supplement')}) | GD={len(data['sentences'])}", flush=True)


if __name__ == "__main__":
    main()
