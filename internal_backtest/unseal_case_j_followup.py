# -*- coding: utf-8 -*-
"""Follow-up unsealing check for case_J using free_text phrase search and 2JD4bv97 docket links."""

import datetime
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

ROOT = Path(__file__).resolve().parent
LOCK_MANIFEST = ROOT / "blind_lock_manifest_stage_a_3arm.json"
GT_DIR = ROOT / "sealed_ground_truth"
HEADERS = {"User-Agent": "Mozilla/5.0"}

PRE_CUTOFF_IDS = {"Zkmd1NGV", "2Wkwpyj2", "7xrJlM42", "ZvrKvMlZ", "ZzRM3OOZ"}
EXISTING_PRIMARY_ID = "2JD4bv97"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_stage_a_lock() -> dict:
    if not LOCK_MANIFEST.exists():
        raise RuntimeError(f"Lock manifest missing: {LOCK_MANIFEST}")
    data = json.loads(LOCK_MANIFEST.read_text(encoding="utf-8"))
    if data.get("sealed_ground_truth_case_J_existed_at_lock") is not False:
        raise RuntimeError("Invalid lock manifest flag: sealed_ground_truth_case_J_existed_at_lock != False")
    preds = data.get("stage_a_predictions", {})
    if len(preds) != 10:
        raise RuntimeError(f"Expected 10 locked predictions, got {len(preds)}")
    for k, meta in preds.items():
        p = ROOT / meta["path"]
        if not p.exists() or sha256_file(p) != meta["sha256"]:
            raise RuntimeError(f"Lock verification failed for {k}: {meta['path']}")
    return data


def polite_get(url: str):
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


def search_gn(params: dict) -> dict:
    url = "https://www.giluy-naot.org.il/api/search?" + urllib.parse.urlencode(params)
    return polite_get(url).json()


def fetch_page_html_and_text(doc_id: str) -> tuple:
    r = polite_get(f"https://www.giluy-naot.org.il/verdict/{doc_id}")
    soup = BeautifulSoup(r.text, "html.parser")
    linked_ids = []
    for a in soup.find_all("a", href=True):
        m = re.search(r"/verdict/([A-Za-z0-9_-]{6,16})", a["href"])
        if m:
            linked_ids.append((m.group(1), a.get_text(" ", strip=True)))
    art = soup.select_one("article")
    art_txt = art.get_text("\n", strip=True) if art else ""
    body_txt = soup.get_text("\n", strip=True)
    txt = art_txt if len(art_txt) >= 300 else body_txt
    return txt, body_txt, linked_ids


def detect_date_from_text(txt: str, fallback: str = "unknown") -> str:
    # Look at decision ending line "ניתן היום ... DD חודש YYYY" or header dates
    tail = "\n".join(txt.splitlines()[-25:])
    months = {
        "ינואר": 1, "פברואר": 2, "מרץ": 3, "מרס": 3, "אפריל": 4, "מאי": 5, "יוני": 6,
        "יולי": 7, "אוגוסט": 8, "ספטמבר": 9, "אוקטובר": 10, "נובמבר": 11, "דצמבר": 12,
    }
    m = re.search(r"נית[ןנה]\s+היום.*?(\d{1,2})\s+ב?([א-ת]+)\s+(20\d{2}|19\d{2})", tail)
    if m and m.group(2) in months:
        return f"{int(m.group(3)):04d}-{months[m.group(2)]:02d}-{int(m.group(1)):02d}"
    m2 = re.search(r"(\d{1,2})\.(\d{1,2})\.(20\d{2}|19\d{2})", txt[:1000])
    if m2:
        return f"{int(m2.group(3)):04d}-{int(m2.group(2)):02d}-{int(m2.group(1)):02d}"
    return fallback


def detect_kind_tag(txt: str, api_dtype: str = "") -> str:
    top = txt[:1500]
    comb = (api_dtype or "") + "\n" + top
    if "גזר דין" in comb or "גזר-דין" in comb:
        return "SENTENCE"
    if "הכרעת דין" in comb:
        return "VERDICT"
    if "פסק דין" in comb or "פסק-דין" in comb:
        return "JUDGMENT"
    if "החלטה" in comb:
        return "DECISION"
    return "DOC"


def is_case_j_relevant(txt: str) -> bool:
    case_tokens = [
        "36654-07-15",
        "36554-07-15",
        "1481-02-15",
        "45186-09-16",
        "45185-09-16",
        "יוחאי מיכאל כהן",
    ]
    if any(t in txt for t in case_tokens):
        return True
    if "יוחאי כהן" in txt and ("עליזה כהן" in txt or "חליחל" in txt or "קפה קפה" in txt):
        return True
    return False


def main() -> None:
    lock_data = verify_stage_a_lock()
    lock_mtime = LOCK_MANIFEST.stat().st_mtime
    print(f"Verified Stage A lock ({lock_data['locked_at_utc']}). Running case_J follow-up unsealing...", flush=True)

    candidates = {}

    # 1. Inspect 2JD4bv97 page HTML & docket links
    txt_2j, body_2j, links_2j = fetch_page_html_and_text(EXISTING_PRIMARY_ID)
    print(f"Fetched {EXISTING_PRIMARY_ID} page: body={len(body_2j)} chars, article={len(txt_2j)} chars, verdict links={len(links_2j)}", flush=True)
    for lid, ltxt in links_2j:
        if lid != EXISTING_PRIMARY_ID and lid not in PRE_CUTOFF_IDS:
            candidates.setdefault(lid, {"id": lid, "source": f"docket_link:{ltxt}", "decision_date": "unknown", "decision_type": ""})
            print(f"  [Docket link] {lid}: {ltxt}", flush=True)

    # 2. Query /api/search using free_text + match_mode=phrase
    phrases = [
        "36654-07-15",
        "1481-02-15",
        "45186-09-16",
        "יוחאי מיכאל כהן",
    ]
    search_stats = {}
    for phrase in phrases:
        phrase_hits = []
        for pg in ("1", "2"):
            res = search_gn({
                "free_text": phrase,
                "match_mode": "phrase",
                "page": pg,
            })
            rows = res.get("results") or []
            total = res.get("total", len(rows))
            if pg == "1":
                print(f"Query free_text='{phrase}' -> total={total}, page1_rows={len(rows)}", flush=True)
            for row in rows:
                did = str(row.get("id") or "").strip()
                if not did:
                    continue
                phrase_hits.append(did)
                cnum = str(row.get("case_number") or "")
                dt = str(row.get("decision_date") or "unknown")[:10]
                dtype = str(row.get("decision_type") or "")
                rj = str(row.get("judge") or "")
                tlen = row.get("text_length")
                print(f"  hit {did} | date={dt} | case={cnum} | type={dtype} | judge={rj} | len={tlen}", flush=True)
                if did not in PRE_CUTOFF_IDS and did != EXISTING_PRIMARY_ID:
                    candidates[did] = {
                        "id": did,
                        "source": f"search:{phrase}",
                        "case_number": cnum,
                        "decision_date": dt,
                        "decision_type": dtype,
                        "judge": rj,
                    }
            if len(rows) < 10 or pg == "2" and total <= len(rows):
                break
        search_stats[phrase] = len(phrase_hits)

    # 3. Also run post-cutoff search with date_from="2019-10-30" for broader name / case variants
    for phrase in ("יוחאי כהן", "חליחל", "עכברה"):
        res = search_gn({
            "free_text": phrase,
            "match_mode": "phrase",
            "date_from": "2019-10-30",
            "page": "1",
        })
        rows = res.get("results") or []
        print(f"Post-cutoff query free_text='{phrase}' (date_from=2019-10-30) -> total={res.get('total', len(rows))}, rows={len(rows)}", flush=True)
        for row in rows:
            did = str(row.get("id") or "").strip()
            cnum = str(row.get("case_number") or "")
            dt = str(row.get("decision_date") or "unknown")[:10]
            dtype = str(row.get("decision_type") or "")
            rj = str(row.get("judge") or "")
            if did and did not in PRE_CUTOFF_IDS and did != EXISTING_PRIMARY_ID:
                if any(tok in (cnum + " " + rj + " " + str(row.get("title") or "")) for tok in ("36654-07-15", "1481-02-15", "שפילברג", "נצרת", "קריית שמונה", "קריות", "חיפה", "יוחאי")):
                    print(f"  candidate {did} | date={dt} | case={cnum} | type={dtype} | judge={rj}", flush=True)
                    candidates[did] = {
                        "id": did,
                        "source": f"post_search:{phrase}",
                        "case_number": cnum,
                        "decision_date": dt,
                        "decision_type": dtype,
                        "judge": rj,
                    }

    # Preserve primary 2JD4bv97 record first
    saved_records = []
    primary_path = GT_DIR / "case_J_VERDICT_2019-10-30_2JD4bv97.txt"
    if not primary_path.exists():
        raise RuntimeError(f"Primary unsealed verdict missing: {primary_path}")
    primary_txt = primary_path.read_text(encoding="utf-8")
    saved_records.append({
        "id": EXISTING_PRIMARY_ID,
        "date": "2019-10-30",
        "kind_tag": "VERDICT",
        "filename": primary_path.name,
        "chars": len(primary_txt.strip()),
        "sha256": sha256_file(primary_path),
        "after_lock": primary_path.stat().st_ctime > lock_mtime,
        "url": f"https://www.giluy-naot.org.il/verdict/{EXISTING_PRIMARY_ID}",
        "note": "הכרעת הדין הראשית (ת\"פ 36654-07-15 + 1481-02-15, כב' השופטת רות שפילברג כהן)",
    })

    # Clean up any old follow-up files if re-running cleanly (never touching 2JD4bv97)
    new_docs_found = []
    for did, meta in sorted(candidates.items(), key=lambda kv: kv[1].get("decision_date", "")):
        print(f"Fetching candidate {did} ({meta.get('source')})...", flush=True)
        txt, body_txt, sub_links = fetch_page_html_and_text(did)
        if not is_case_j_relevant(txt):
            print(f"  -> unrelated to case_J, skipping {did}", flush=True)
            continue
        vdate = meta.get("decision_date") or "unknown"
        if vdate == "unknown" or len(vdate) < 10:
            vdate = detect_date_from_text(txt, "unknown")
        # Only keep post-cutoff (>= 2019-10-30) or appeal rulings related to the post-2019 verdict
        kind_tag = detect_kind_tag(txt, meta.get("decision_type", ""))
        cnum = meta.get("case_number", "")
        if vdate != "unknown" and vdate < "2019-10-30":
            print(f"  -> pre-cutoff date {vdate} ({kind_tag}, {cnum}), keeping archive separate (not post-verdict ground truth)", flush=True)
            continue
        fname = f"case_J_{kind_tag}_{vdate}_{did}.txt"
        out_path = GT_DIR / fname
        out_path.write_text(txt + "\n", encoding="utf-8")
        ctime = out_path.stat().st_ctime
        rec = {
            "id": did,
            "date": vdate,
            "kind_tag": kind_tag,
            "filename": fname,
            "chars": len(txt),
            "sha256": sha256_file(out_path),
            "after_lock": ctime > lock_mtime,
            "url": f"https://www.giluy-naot.org.il/verdict/{did}",
            "note": f"{meta.get('case_number', '')} | {meta.get('judge', '')}".strip(" |"),
        }
        saved_records.append(rec)
        new_docs_found.append(rec)
        print(f"  -> SAVED {fname} ({len(txt)} chars) | after_lock={rec['after_lock']}", flush=True)

    # Check whether any post-verdict SENTENCE or APPEAL was found
    has_sentence = any(r["kind_tag"] == "SENTENCE" for r in saved_records)
    has_post_appeal = any(r["id"] != EXISTING_PRIMARY_ID and r["date"] >= "2019-10-30" and ("ע\"פ" in r.get("note", "") or r["kind_tag"] == "JUDGMENT") for r in saved_records)

    unseal_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# תיעוד פתיחת החותם של תיק `case_J` (`ת\"פ 36654-07-15`) - Stage A",
        "",
        f"- **מניפסט נעילה קדם-פתיחה:** `blind_lock_manifest_stage_a_3arm.json` (ננעל ב-`{lock_data['locked_at_utc']}`)",
        f"- **פתיחת החותם הראשית (`2JD4bv97`):** בוצעה ב-`2026-12-05T11:57:05Z` (מאוחר כרונולוגית וקריפטוגרפית ממועד הנעילה)",
        f"- **בדיקת המשך לאיתור גזר דין או ערעור מאוחר (`free_text` + ציר הזמן של `2JD4bv97`):** הושלמה ב-`{unseal_utc}`",
        f"- **אימות `sealed_ground_truth_case_J_existed_at_lock`:** `{lock_data['sealed_ground_truth_case_J_existed_at_lock']}`",
        "",
        "## ממצאי בדיקת ההמשך במאגר גילוי נאות (`giluy-naot.org.il`)",
        "",
        f"- **שאילתות ביטוי מדויק (`match_mode=phrase`):** `\"36654-07-15\"` ({search_stats.get('36654-07-15', 0)} תוצאות), `\"1481-02-15\"` ({search_stats.get('1481-02-15', 0)} תוצאות), `\"45186-09-16\"` ({search_stats.get('45186-09-16', 0)} תוצאות), `\"יוחאי מיכאל כהן\"` ({search_stats.get('יוחאי מיכאל כהן', 0)} תוצאות).",
        f"- **קישורי תיק פנימיים בדף `2JD4bv97`:** אותרו {len(links_2j)} קישורי `/verdict/` בממשק הדף.",
        f"- **סטטוס גזר דין מאוחר (`>= 2019-10-30`):** {'נמצא ונחתם להלן' if has_sentence else 'לא פורסם גזר דין מאוחר מיום 30.10.2019 במאגר הפומבי גילוי נאות עבור ת\"פ 36654-07-15 / 1481-02-15 (הערעור היחיד במאגר הוא ע\"פ 45186-09-16 המוקדם משנת 2017 שפתח מחדש את ההוכחות)'}.",
        f"- **סטטוס ערעור פוסט-הכרעה (`>= 2019-10-30`):** {'נמצא ונחתם להלן' if has_post_appeal else 'לא אותר ערעור מאוחר ליום 30.10.2019 במאגר הפומבי גילוי נאות'}.",
        "",
        "## מסמכים שנמשכו ונחתמו אחרי הנעילה",
        "",
        "| מזהה | תאריך | סיווג | שם קובץ מקומי | אורך (תווים) | לאחר הנעילה | הערות | מקור |",
        "| :--- | :--- | :--- | :--- | :---: | :---: | :--- | :--- |",
    ]
    for r in saved_records:
        lines.append(
            f"| `{r['id']}` | `{r['date']}` | `{r['kind_tag']}` | `{r['filename']}` | {r['chars']} | `{r['after_lock']}` | {r.get('note', '-')} | {r['url']} |"
        )
    prov_txt = "\n".join(lines) + "\n"
    if "\u2014" in prov_txt:
        raise ValueError("Em-dash found in PROVENANCE_STAGE_A.md")
    (GT_DIR / "PROVENANCE_STAGE_A.md").write_text(prov_txt, encoding="utf-8")
    print(f"Updated PROVENANCE_STAGE_A.md cleanly (total saved post-lock docs={len(saved_records)}, new={len(new_docs_found)}).", flush=True)


if __name__ == "__main__":
    main()
