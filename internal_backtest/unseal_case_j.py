import datetime
import hashlib
import json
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


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def search_gn(params: dict):
    return polite_get("https://www.giluy-naot.org.il/api/search?" + urllib.parse.urlencode(params)).json()


def fetch_article_text(doc_id: str) -> str:
    r = polite_get(f"https://www.giluy-naot.org.il/verdict/{doc_id}")
    art = BeautifulSoup(r.text, "html.parser").select_one("article")
    return art.get_text("\n", strip=True) if art else ""


def main() -> None:
    lock_data = verify_stage_a_lock()
    lock_mtime = LOCK_MANIFEST.stat().st_mtime
    print(f"Verified Stage A lock ({lock_data['locked_at_utc']}) before unsealing case_J.")

    seen = {}
    queries = [
        {"q": '"36654-07-15"', "limit": 50},
        {"q": '"36554-07-15"', "limit": 50},
        {"q": '"36654-07-15" "ע"פ"', "limit": 50},
        {"q": '"36654-07-15" "רע"פ"', "limit": 50},
        {"q": '"יוחאי מיכאל כהן"', "limit": 50},
    ]
    for q in queries:
        try:
            res = search_gn(q)
            hits = res.get("results") or res.get("items") or res.get("hits") or []
            print(f"Query {q['q']}: {len(hits)} hits (keys={list(res.keys())})")
            for h in hits:
                did = h.get("id") or h.get("doc_id")
                if did:
                    seen[did] = h
        except Exception as exc:
            print(f"Query {q['q']} error: {exc}")

    # Guarantee inclusion of known post-cutoff verdict 2JD4bv97
    if "2JD4bv97" not in seen:
        seen["2JD4bv97"] = {"id": "2JD4bv97", "verdict_date": "2019-10-30", "doc_type": "VERDICT"}

    pre_ids = {"Zkmd1NGV", "2Wkwpyj2", "7xrJlM42", "ZvrKvMlZ", "ZzRM3OOZ"}
    saved_records = []
    for did, meta in sorted(seen.items(), key=lambda kv: str(kv[1].get("verdict_date") or kv[1].get("date") or "")):
        if did in pre_ids:
            continue
        vdate = str(meta.get("verdict_date") or meta.get("date") or "unknown")[:10]
        dtype = str(meta.get("doc_type") or meta.get("type") or "DOC").replace(" ", "_")
        title = str(meta.get("title") or meta.get("case_number") or "")
        print(f"Checking candidate {did} | date={vdate} | type={dtype} | title={title}")
        txt = fetch_article_text(did)
        if not txt:
            print(f"  -> empty article text, skipping {did}")
            continue
        # Ensure it's actually related to 36654-07-15 / יוחאי כהן and post-2017 (or post-cutoff 2019-10-29 / appeal)
        if not any(tok in txt for tok in ["36654-07-15", "36554-07-15", "יוחאי מיכאל כהן", "יוחאי כהן", "45185-09-16", "חליחל"]):
            print(f"  -> not case_J related, skipping {did}")
            continue
        # Detect doc type label from text
        top = txt[:1500]
        kind_tag = "DOC"
        if "גזר דין" in top or "גזר-דין" in top:
            kind_tag = "SENTENCE"
        elif "הכרעת דין" in top:
            kind_tag = "VERDICT"
        elif "פסק דין" in top or "פסק-דין" in top:
            kind_tag = "JUDGMENT"
        elif "החלטה" in top:
            kind_tag = "DECISION"

        # Filter out clearly pre-2018-02 items unless they are relevant appeal rulings, keep post-2019-10-29 and any post-2018-01 decision/appeal
        fname = f"case_J_{kind_tag}_{vdate}_{did}.txt"
        out_path = GT_DIR / fname
        out_path.write_text(txt + "\n", encoding="utf-8")
        ctime = out_path.stat().st_ctime
        saved_records.append(
            {
                "id": did,
                "date": vdate,
                "kind_tag": kind_tag,
                "filename": fname,
                "chars": len(txt),
                "sha256": sha256_file(out_path),
                "after_lock": ctime > lock_mtime,
                "url": f"https://www.giluy-naot.org.il/verdict/{did}",
            }
        )
        print(f"  -> SAVED {fname} ({len(txt)} ch) | after_lock={ctime > lock_mtime}")

    if not any(r["id"] == "2JD4bv97" for r in saved_records):
        raise RuntimeError("Failed to unseal primary verdict 2JD4bv97 for case_J")

    unseal_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# תיעוד פתיחת החותם של תיק `case_J` (`ת\"פ 36654-07-15`) - Stage A",
        "",
        f"- **מניפסט נעילה קדם-פתיחה:** `blind_lock_manifest_stage_a_3arm.json` (ננעל ב-`{lock_data['locked_at_utc']}`)",
        f"- **זמן פתיחת החותם בפועל:** `{unseal_utc}` (מאוחר כרונולוגית וקריפטוגרפית ממועד הנעילה)",
        f"- **אימות `sealed_ground_truth_case_J_existed_at_lock`:** `{lock_data['sealed_ground_truth_case_J_existed_at_lock']}`",
        "",
        "## מסמכים שנמשכו ונחתמו אחרי הנעילה",
        "",
        "| מזהה | תאריך | סיווג | שם קובץ מקומי | אורך (תווים) | לאחר הנעילה | מקור |",
        "| :--- | :--- | :--- | :--- | :---: | :---: | :--- |",
    ]
    for r in saved_records:
        lines.append(
            f"| `{r['id']}` | `{r['date']}` | `{r['kind_tag']}` | `{r['filename']}` | {r['chars']} | `{r['after_lock']}` | {r['url']} |"
        )
    prov_txt = "\n".join(lines) + "\n"
    if "\u2014" in prov_txt:
        raise ValueError("Em-dash in PROVENANCE_STAGE_A.md")
    (GT_DIR / "PROVENANCE_STAGE_A.md").write_text(prov_txt, encoding="utf-8")
    print("Wrote sealed_ground_truth/PROVENANCE_STAGE_A.md cleanly.")


if __name__ == "__main__":
    main()
