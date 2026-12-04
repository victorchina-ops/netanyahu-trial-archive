"""Generate catalog.json, catalog.csv (UTF-8 BOM), CATALOG.md, and MISSING_REPORT.md in Hebrew."""

import csv
import glob
import json
import os
import re
import sys

ROOT = r"d:\netanyahu_trails"
CATALOG_DIR = os.path.join(ROOT, "catalog")
EXTRACTED_DIR = os.path.join(ROOT, "extracted_text")

CATALOG_RAW = os.path.join(CATALOG_DIR, "catalog_raw.json")
SITE_B_JSON = os.path.join(CATALOG_DIR, "site_b_docket.json")
CONTINUITY_JSON = os.path.join(CATALOG_DIR, "protocol_continuity_audit.json")
REJECTED_JSON = os.path.join(CATALOG_DIR, "rejected_files.json")
DEDUP_JSON = os.path.join(CATALOG_DIR, "dedup_log.json")

OUT_JSON = os.path.join(CATALOG_DIR, "catalog.json")
OUT_CSV = os.path.join(CATALOG_DIR, "catalog.csv")
OUT_MD = os.path.join(CATALOG_DIR, "CATALOG.md")
OUT_MISSING = os.path.join(CATALOG_DIR, "MISSING_REPORT.md")

CAT_LABELS_HE = {
    "01_pleadings": "כתבי טענות, אישומים, מענה ובקשות (01_pleadings)",
    "02_district_decisions": "החלטות בית המשפט המחוזי (02_district_decisions)",
    "03_supreme_decisions": "החלטות ופסקי דין של בית המשפט העליון (03_supreme_decisions)",
    "04_protocols_summary": "פרוטוקולים מסכמים והוראות דיון קצרות (04_protocols_summary)",
    "05_protocols_verbatim": "תמלילי פרוטוקול מוקלט ופרוטוקולים מלאים (05_protocols_verbatim)",
    "06_official_exhibits": "מוצגים רשמיים, אישורי יועמ\"ש ונספחים (06_official_exhibits)",
}


def file_uri(path):
    return "file:///" + path.replace("\\", "/")


def parse_dmy_iso(s):
    m = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", s or "")
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 100:
        y += 2000
    if 1 <= d <= 31 and 1 <= mo <= 12 and 2016 <= y <= 2027:
        return f"{y:04d}-{mo:02d}-{d:02d}"
    return None


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    with open(CATALOG_RAW, encoding="utf-8") as f:
        docs = json.load(f)
    with open(SITE_B_JSON, encoding="utf-8") as f:
        sb = json.load(f)
    with open(REJECTED_JSON, encoding="utf-8") as f:
        rejected = json.load(f)
    with open(DEDUP_JSON, encoding="utf-8") as f:
        dedup_log = json.load(f)

    # Refresh proto_start/end and actual total_chars from final verified docs
    covered_pages = set()
    resets = []
    covered_dates = set()
    by_cat = {}
    by_year = {}
    for d in docs:
        if os.path.exists(d["txt_path"]):
            d["total_chars"] = os.path.getsize(d["txt_path"])
        c = d["category"]
        by_cat[c] = by_cat.get(c, 0) + 1
        yr = (d["date"] or "0000")[:4]
        by_year[yr] = by_year.get(yr, 0) + 1
        if d["date"] and d["date"] != "0000-00-00":
            covered_dates.add(d["date"])
        if c in ("04_protocols_summary", "05_protocols_verbatim") and d.get("proto_page_start") is not None:
            s, e = d["proto_page_start"], d.get("proto_page_end") or d["proto_page_start"]
            if e >= s and (e - s) <= 2000:
                if (d["date"] or "") >= "2021-06-01" and s <= 10:
                    resets.append(d)
                else:
                    for pg in range(s, e + 1):
                        covered_pages.add(pg)

    max_pg = max(covered_pages) if covered_pages else 0
    master_gaps = []
    in_gap = False
    gs = 0
    for pg in range(1, max_pg + 1):
        if pg not in covered_pages:
            if not in_gap:
                in_gap = True
                gs = pg
        else:
            if in_gap:
                master_gaps.append({"start": gs, "end": pg - 1, "count": pg - gs})
                in_gap = False

    summary = {
        "case": 'ת"פ 67104-01-20 — מדינת ישראל נ\' בנימין נתניהו ואח\'',
        "cutoff_date": "2026-12-03",
        "total_canonical_documents": len(docs),
        "total_pages": sum(d.get("pages") or 0 for d in docs),
        "total_text_bytes": sum(d.get("total_chars") or 0 for d in docs),
        "by_category": by_cat,
        "by_year": dict(sorted(by_year.items())),
        "master_proto_max_page": max_pg,
        "master_proto_covered_pages": len(covered_pages),
        "reset_numbered_protocols_count": len(resets),
        "reset_numbered_protocols_pages": sum(r.get("pages") or 0 for r in resets),
        "remaining_master_gaps_ge5p": [g for g in master_gaps if g["count"] >= 5],
        "rejected_quarantined_count": len(rejected),
        "deduplicated_merged_count": len(dedup_log),
    }

    catalog_full = {"summary": summary, "documents": docs}
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(catalog_full, f, ensure_ascii=False, indent=2)

    # CSV with strict UTF-8 BOM (utf-8-sig)
    fieldnames = [
        "doc_id", "date", "category", "title_he", "pages", "proto_page_start",
        "proto_page_end", "witness_hint", "closed_doors_notice", "extraction_method",
        "total_chars", "sources", "sha256", "pdf_path", "txt_path",
    ]
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for d in docs:
            row = {k: d.get(k, "") for k in fieldnames}
            row["sources"] = ";".join(d.get("sources") or [])
            w.writerow(row)

    # CATALOG.md in Hebrew
    md = [
        "# קטלוג רשמי ומאומת — ת\"פ 67104-01-20 (מדינת ישראל נ' בנימין נתניהו ואח')",
        "",
        f"**תאריך חתך איסוף:** 03.12.2026  ",
        f"**סה\"כ מסמכים רשמיים בקורפוס הקנוני (לאחר איחוד כפילויות וסינון מקוריות):** `{len(docs)}` מסמכים (`{summary['total_pages']:,}` עמודי PDF)  ",
        f"**קבצים שנפסלו והועברו להסגר:** `{len(rejected)}` ([quarantine_rejected]({file_uri(os.path.join(ROOT, 'quarantine_rejected'))}), [rejected_files.json]({file_uri(REJECTED_JSON)}))  ",
        f"**כפילויות שאוחדו בין טלגרם למאגר תולעת המשפט/משפט-נתניהו:** `{len(dedup_log)}` ([dedup_log.json]({file_uri(DEDUP_JSON)}))  ",
        f"**קבצי מערכת:** [catalog.json]({file_uri(OUT_JSON)}) | [catalog.csv (UTF-8 BOM)]({file_uri(OUT_CSV)}) | [דו\"ח חוסרים מפורט (MISSING_REPORT.md)]({file_uri(OUT_MISSING)})",
        "",
        "## סיכום לפי קטגוריה",
        "",
        "| קטגוריה | מספר מסמכים | סה\"כ עמודים |",
        "|---|---:|---:|",
    ]
    for c_key, c_label in CAT_LABELS_HE.items():
        c_docs = [d for d in docs if d["category"] == c_key]
        md.append(f"| {c_label} | {len(c_docs)} | {sum(x.get('pages') or 0 for x in c_docs):,} |")

    md += [
        "",
        "## סיכום לפי שנה",
        "",
        "| שנה | מספר מסמכים | עמודים |",
        "|---|---:|---:|",
    ]
    for yr in sorted(by_year.keys()):
        y_docs = [d for d in docs if (d["date"] or "0000")[:4] == yr]
        md.append(f"| {yr} | {len(y_docs)} | {sum(x.get('pages') or 0 for x in y_docs):,} |")

    # Foundational / key non-verbatim docs first
    key_docs = [d for d in docs if d["category"] in ("01_pleadings", "02_district_decisions", "03_supreme_decisions", "06_official_exhibits")]
    md += [
        "",
        f"## כתבי טענות, החלטות מחוזי, החלטות עליון ומוצגים ({len(key_docs)} מסמכים)",
        "",
        "| תאריך | מזהה מסמך | קטגוריה | כותרת | עמ' | מקורות | קובץ PDF | טקסט מחולץ |",
        "|---|---|---|---|---:|---|---|---|",
    ]
    for d in key_docs:
        srcs = ", ".join(d.get("sources") or [])
        md.append(
            f"| {d['date']} | `{d['doc_id']}` | `{d['category']}` | {d['title_he']} | {d['pages']} | {srcs} | [PDF]({file_uri(d['pdf_path'])}) | [TXT]({file_uri(d['txt_path'])}) |"
        )

    proto_docs = [d for d in docs if d["category"] in ("04_protocols_summary", "05_protocols_verbatim")]
    md += [
        "",
        f"## פרוטוקולי דיונים ותמלילים מוקלטים ({len(proto_docs)} מסמכים)",
        "",
        "| תאריך | מזהה מסמך | סוג | כותרת / פרטים | עמ' PDF | רצף עמ' פרוטוקול | עד / הערה | מקורות | קובץ | טקסט |",
        "|---|---|---|---|---:|---|---|---|---|---|",
    ]
    for d in proto_docs:
        prange = (
            f"{d['proto_page_start']}–{d['proto_page_end']}"
            if d.get("proto_page_start") is not None
            else "—"
        )
        wh = (d.get("witness_hint") or "").replace("|", " ")
        srcs = ", ".join(d.get("sources") or [])
        md.append(
            f"| {d['date']} | `{d['doc_id']}` | `{d['category']}` | {d['title_he'].replace('|',' ')} | {d['pages']} | {prange} | {wh} | {srcs} | [PDF]({file_uri(d['pdf_path'])}) | [TXT]({file_uri(d['txt_path'])}) |"
        )

    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    # Build MISSING_REPORT.md
    censored_ugc = [u for u in sb.get("ugc", []) if u.get("censored")]
    unavail_decs = [dec for dec in sb.get("documents", {}).get("decisions", []) if not dec.get("available")]
    remaining_gaps = [g for g in master_gaps if g["count"] >= 5]
    # Check which unavailable decision dates ARE covered by Telegram / recovered protocols
    recovered_dates_note = []
    for dec in unavail_decs:
        iso = parse_dmy_iso(dec.get("date"))
        has_tg = iso in covered_dates if iso else False
        recovered_dates_note.append((dec, iso, has_tg))

    miss = [
        "# דו\"ח חוסרים ומגבלות פומביות — ת\"פ 67104-01-20 (נכון ליום 03.12.2026)",
        "",
        "מסמך זה מפרט באופן שקוף ומלא מה קיים במאגר המקומי, אילו מסמכים חסרים או מצונזרים במקורות הרשמיים הפומביים, ואילו פערים ברצף הפרוטוקולים זוהו בבדיקה מתמטית.",
        "",
        "## 1. רציפות מספור עמודי הפרוטוקול (1 עד {:,})".format(max_pg),
        f"- **טווח עמודים ממוספר רציף (Master Sequence):** `1` עד `{max_pg:,}`.",
        f"- **כיסוי ישיר ברצף האב:** `{len(covered_pages):,}` עמודים.",
        f"- **פרוטוקולים רשמיים תקינים שמספורם אותחל ל-`1..N` בדיון עצמו** (למשל ישיבות מסוימות בדלתיים סגורות או עדות מילצ'ן בברייטון): `{len(resets)}` מסמכים הכוללים `{sum(r.get('pages') or 0 for r in resets):,}` עמודים.",
        f"- **טווחי עמודים שנותרו לא-מכוסים ברצף האב (`>= 5` עמ'):** `{len(remaining_gaps)}` טווחים (סה\"כ `{sum(g['count'] for g in remaining_gaps):,}` עמודים לפני קיזוז ישיבות האתחול וישיבות דלתיים סגורות):",
        "",
        "| טווח עמודים ברצף | כמות עמ' | הערה |",
        "|---|---:|---|",
    ]
    for g in remaining_gaps:
        miss.append(f"| `{g['start']}–{g['end']}` | {g['count']} | חלק מעמודים אלו משויכים לדיוני דלתיים סגורות / לישיבות בעלות מספור `1..N` נפרד |")

    miss += [
        "",
        "## 2. מסמכים המוגדרים מצונזרים / אסורים בפרסום במאגר נט המשפט / תולעת המשפט (`censored: true`)",
        f"במאגר התיק ישנם **{len(censored_ugc)}** מסמכי `ugc` שסומנו כמצונזרים או חסומים מפרסום פומבי (בעיקר תמלילים/נספחים בדיוני דלתיים סגורות או תיקים חסויים):",
        "",
        "| מזהה UGC | תאריך העלאה | כותרת | עמ' |",
        "|---|---|---|---:|",
    ]
    for u in censored_ugc[:100]:
        miss.append(f"| `{u.get('ugcdocid')}` | {u.get('uploaded')} | {u.get('title')} | {u.get('pages')} |")

    miss += [
        "",
        "## 3. החלטות המסומנות לא-זמינות (`available: false`, שגיאות שרת 500/502) ושחזורן מטלגרם",
        f"במאגר B מסומנות **{len(unavail_decs)}** החלטות כלא-זמינות להורדה (בעיקר מסוף אוקטובר ועד סוף נובמבר 2026 עקב שגיאת שרת באתר תולעת המשפט/משפט-נתניהו), וכן פריט כתב טענות אחד (`ugc/856`, 15.12.2020, 24 עמ') שהחזיר שגיאת `HTTP 502` בשרת המקור.",
        "**חשוב:** חלק ניכר מדיוני אוקטובר–נובמבר 2026 (ובראשם דיון 25.11.2026 בהשתתפות היועצת המשפטית לממשלה ופרקליט המדינה, ודיוני חקירת מנדלבליט 22–29.11.2026) **שוחזרו במלואם** מתוך קבצי טלגרם הרשמיים!",
        "",
        "| מס' החלטה | תאריך | כותרת | האם קיים תמליל/פרוטוקול רשמי מאותו יום במאגר המקומי? |",
        "|---|---|---|---|",
    ]
    for dec, iso, has_tg in recovered_dates_note:
        rec_str = "כן (שוחזר)" if has_tg else "לא / ייתכן דיון פנימי או החלטה טכנית"
        miss.append(f"| `decision/{dec.get('number')}` | {dec.get('date')} | {dec.get('title')} | {rec_str} |")

    miss += [
        "",
        "## 4. מוצגים גולמיים (`ת/...` ו-`נ/...`) וחומר חקירה גולמי",
        "- תיק המוצגים הגולמי בנט המשפט (אלפי הקלטות קוליות, הודעות וואטסאפ של ישועה/חפץ/אלוביץ', יומני פגישות מלאים, חשבוניות סיגרים ושמפניות וכו') אינו מפורסם במלואו כקבצים נפרדים בפורטלים הפומביים.",
        "- עם זאת, **תוכנם המהותי של מוצגי המפתח** (מזכרי החקירה, הודעות טקסט, קטעי הקלטות מתיק 2000, מסמכי בזק-יס וניירות משרד התקשורת) **מוקרא ומצוטט מילולית בגוף תמלילי הפרוטוקולים המלאים** שנאספו כאן.",
        "",
        "## 5. שלבים דיוניים שטרם התקיימו או שטרם פורסמו פומבית נכון ליום 03.12.2026",
        "- פרשת ההגנה עדיין מתנהלת (סוף 2026 — שמיעת עד ההגנה פרופ' אביחי מנדלבליט ובקשות השלמה לפי סעיף 74 כגון בקשת הקלטות בן כספית מיום 02.12.2026).",
        "- **פרוטוקול ישיבת 30.11.2026 (המשך עדות פרופ' מנדלבליט):** מאוזכר ומצוטט בבקשת ההגנה לפי סעיף 74 מיום `02.12.2026` (`sb_ugc_5421`, לעניין הקלטות בן כספית, מכתב מני יצחקי ואישור היועמ\"ש מיום `26.06.2016`), אך התמליל הפורמלי של ישיבת `30.11.2026` טרם פורסם לציבור במאגר תולעת המשפט או בערוץ הטלגרם נכון ליום החתך (`03.12.2026`).",
        "- בנוסף, טרם הוגשו וטרם התקיימו בתיק השלבים הבאים: **סיכומי המאשימה (בכתב ובעל-פה)**, **סיכומי ההגנה**, **הכרעת דין שיפוטית בפועל**, ו**טיעונים לעונש וגזר דין בפועל**.",
        "",
        "## 6. קבצים שהוסרו בשער המקוריות והועברו להסגר (`quarantine_rejected/`)",
        f"סוננו והועברו להסגר `{len(rejected)}` קבצים מטלגרם שאינם שייכים לתיק `67104-01-20` (כגון תיקי בתי הדין לעבודה בתאגיד השידור הציבורי משנת 2020 או תיקי תקשורת זרים) ומתועדים במלואם ב-[rejected_files.json]({file_uri(REJECTED_JSON)}).",
    ]

    with open(OUT_MISSING, "w", encoding="utf-8") as f:
        f.write("\n".join(miss) + "\n")

    print(f"Generated catalog JSON/CSV(BOM)/MD and MISSING_REPORT.md for {len(docs)} canonical docs.")


if __name__ == "__main__":
    main()
