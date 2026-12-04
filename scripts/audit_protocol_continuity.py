"""Audit continuous Jerusalem District Court protocol page numbering (1..61,118+) across staged PDFs."""

import glob
import json
import os
import re
import sys
import fitz

STAGING_TG = r"d:\netanyahu_trails\staging_telegram"
STAGING_SB = r"d:\netanyahu_trails\staging_site_b"
SITE_B_JSON = r"d:\netanyahu_trails\catalog\site_b_docket.json"
SB_MANIFEST = r"d:\netanyahu_trails\catalog\staging_sb_manifest.json"
TG_MANIFEST = r"d:\netanyahu_trails\catalog\staging_tg_manifest.json"
DOWNLOAD_QUEUES = r"d:\netanyahu_trails\catalog\download_queues.json"
OUT_JSON = r"d:\netanyahu_trails\catalog\protocol_continuity_audit.json"

HEBREW_MONTHS = {
    "ינואר": 1,
    "פברואר": 2,
    "מרץ": 3,
    "מרס": 3,
    "אפריל": 4,
    "מאי": 5,
    "יוני": 6,
    "יולי": 7,
    "אוגוסט": 8,
    "ספטמבר": 9,
    "אוקטובר": 10,
    "נובמבר": 11,
    "דצמבר": 12,
}

MONTH_ALT = "|".join(HEBREW_MONTHS.keys())
HEADER_RE = re.compile(
    rf"(\d{{1,2}})\s+ב?({MONTH_ALT})\s*(20\d{{2}})\s+(\d{{1,6}})\b",
    re.MULTILINE,
)
CASE_RE = re.compile(r"67104-01-20|8489-05-26")
WITNESS_RE = re.compile(r'(?:העד(?:ה)?|ע"ת|ע"ה)\s*(?:מס[\'\.]?\s*\d+)?\s*[:,\-]?\s*([^\n<]{3,60})')


def parse_header_date_and_proto(text):
    """Extract normalized date (YYYY-MM-DD) and continuous protocol page number from a PDF page."""
    m = HEADER_RE.search(text[:800])
    if not m:
        return None, None
    day = int(m.group(1))
    mon = HEBREW_MONTHS.get(m.group(2), 0)
    year = int(m.group(3))
    pnum = int(m.group(4))
    if not (1 <= day <= 31 and 1 <= mon <= 12):
        return None, None
    return f"{year:04d}-{mon:02d}-{day:02d}", pnum


def parse_date_from_dmy_str(s):
    m = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", s or "")
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 100:
        y += 2000
    if 1 <= d <= 31 and 1 <= mo <= 12 and 2018 <= y <= 2027:
        return f"{y:04d}-{mo:02d}-{d:02d}"
    return None


def inspect_pdf(path, source):
    info = {
        "path": path,
        "filename": os.path.basename(path),
        "source": source,
        "size": os.path.getsize(path),
        "pages": 0,
        "is_67104": False,
        "is_protocol": False,
        "is_verbatim": False,
        "closed_doors_banner": False,
        "header_date": None,
        "proto_start": None,
        "proto_end": None,
        "witness_hint": "",
    }
    try:
        doc = fitz.open(path)
    except Exception as exc:
        info["error"] = str(exc)
        return info

    info["pages"] = len(doc)
    if len(doc) == 0:
        doc.close()
        return info

    p0_text = doc[0].get_text("text") or ""
    p1_text = doc[min(1, len(doc) - 1)].get_text("text") or ""
    plast_text = doc[-1].get_text("text") or ""
    combined_head = p0_text[:1500] + "\n" + p1_text[:1000]

    info["is_67104"] = bool(CASE_RE.search(combined_head))
    info["closed_doors_banner"] = "בדלתיים סגורות" in p0_text or "איסור פרסום" in p0_text[:500]
    info["is_verbatim"] = (
        "תמליל פרוטוקול מוקלט" in combined_head
        or "העתק תמליל פרוטוקול מוקלט" in combined_head
        or (len(doc) >= 10 and "פרוטוקול" in combined_head)
    )
    info["is_protocol"] = info["is_verbatim"] or ("פרוטוקול" in p0_text and "בית המשפט המחוזי בירושלים" in p0_text)

    d0, n0 = parse_header_date_and_proto(p0_text)
    d1, n1 = parse_header_date_and_proto(p1_text)
    _, nlast = parse_header_date_and_proto(plast_text)

    # Sometimes page 0 is a scanned cover page; try page 1 and back-calculate start
    if n0 is None and n1 is not None:
        d0 = d1
        n0 = max(1, n1 - 1) if len(doc) > 1 else n1
    if nlast is None and len(doc) > 2:
        _, nprev = parse_header_date_and_proto(doc[-2].get_text("text") or "")
        if nprev is not None:
            nlast = nprev + 1

    info["header_date"] = d0 or parse_date_from_dmy_str(os.path.basename(path))
    info["proto_start"] = n0
    info["proto_end"] = nlast if nlast is not None else (n0 + len(doc) - 1 if n0 is not None else None)

    wm = WITNESS_RE.search(p0_text + "\n" + p1_text[:600])
    if wm:
        info["witness_hint"] = wm.group(0).strip()[:120]

    doc.close()
    return info


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    records = []
    for p in sorted(glob.glob(os.path.join(STAGING_TG, "*.pdf"))):
        records.append(inspect_pdf(p, "telegram"))
    for p in sorted(glob.glob(os.path.join(STAGING_SB, "*.pdf"))):
        records.append(inspect_pdf(p, "site_b"))

    proto_67104 = [r for r in records if r["is_67104"] and r["is_protocol"] and r["proto_start"] is not None]

    # Identify master continuous stream vs local reset sessions (1..N after 2022)
    covered_pages = set()
    resets = []
    continuous = []
    for r in proto_67104:
        s, e = r["proto_start"], r["proto_end"]
        dt = r["header_date"] or ""
        if s is None or e is None or e < s or (e - s) > 2000:
            continue
        # Detect reset numbering (e.g., s == 1 on a 2022+ date)
        if dt >= "2021-06-01" and s <= 10:
            resets.append(r)
            continue
        continuous.append(r)
        for pg in range(s, e + 1):
            covered_pages.add(pg)

    max_pg = max(covered_pages) if covered_pages else 0
    gaps = []
    in_gap = False
    gstart = 0
    for pg in range(1, max_pg + 1):
        if pg not in covered_pages:
            if not in_gap:
                in_gap = True
                gstart = pg
        else:
            if in_gap:
                gaps.append({"start": gstart, "end": pg - 1, "count": pg - gstart})
                in_gap = False
    if in_gap:
        gaps.append({"start": gstart, "end": max_pg, "count": max_pg - gstart + 1})

    # Map dates covered by continuous protocols
    covered_dates = sorted({r["header_date"] for r in proto_67104 if r["header_date"]})

    # Cross-check Site B docket for uncovered protocol/large UGC items
    with open(SITE_B_JSON, encoding="utf-8") as f:
        sb_docket = json.load(f)
    with open(SB_MANIFEST, encoding="utf-8") as f:
        sb_man = json.load(f)

    downloaded_ugc_ids = {k.split("_", 1)[1] for k in sb_man if k.startswith("ugc_")}
    for fname in os.listdir(STAGING_SB):
        m = re.match(r"ugc_(\d+)\.pdf$", fname)
        if m:
            downloaded_ugc_ids.add(m.group(1))

    # Candidate missing large protocols or documents in Site B
    sb_gap_candidates = []
    for u in sb_docket.get("ugc", []):
        if not u.get("available"):
            continue
        uid = str(u["ugcdocid"])
        if uid in downloaded_ugc_ids:
            continue
        pages = u.get("pages") or 0
        title = u.get("title") or ""
        up_date = parse_date_from_dmy_str(u.get("uploaded"))
        # Flag if uploaded date isn't in covered_dates (allowing uploaded to be +0..+7 days after hearing), or >= 25 pages and date uncovered
        if title in ("פרוטוקול", "פרוטוקול מוקלט", "מסמך", "אחר (מהאתר)") and pages >= 5:
            # Check exact date match (often Site B uploaded date == hearing date or +1..2 days)
            is_cov = False
            if up_date in covered_dates:
                is_cov = True
            sb_gap_candidates.append({
                "ugcdocid": uid,
                "uploaded": u.get("uploaded"),
                "up_date": up_date,
                "pages": pages,
                "title": title,
                "date_exact_in_covered": is_cov,
            })

    summary = {
        "total_staged_pdfs": len(records),
        "proto_67104_count": len(proto_67104),
        "continuous_count": len(continuous),
        "reset_numbered_sessions": len(resets),
        "max_master_proto_page": max_pg,
        "covered_master_pages": len(covered_pages),
        "missing_master_pages_total": sum(g["count"] for g in gaps),
        "gaps_ge_5_pages": [g for g in gaps if g["count"] >= 5],
        "all_gaps": gaps,
        "covered_dates_count": len(covered_dates),
        "sb_uncovered_exact_date_ge15p": [
            c for c in sb_gap_candidates if not c["date_exact_in_covered"] and c["pages"] >= 15
        ],
        "sb_uncovered_exact_date_5_14p": [
            c for c in sb_gap_candidates if not c["date_exact_in_covered"] and 5 <= c["pages"] < 15
        ],
        "records": records,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"Total staged PDFs scanned: {len(records)}")
    print(f"67104-01-20 protocols with parsed page ranges: {len(proto_67104)} (resets={len(resets)})")
    print(f"Master protocol sequence: 1..{max_pg} | covered={len(covered_pages)} | missing={sum(g['count'] for g in gaps)}")
    print(f"Gaps >= 5 pages ({len(summary['gaps_ge_5_pages'])}):")
    for g in summary["gaps_ge_5_pages"]:
        print(f"  pages {g['start']}..{g['end']} ({g['count']}p)")
    print(f"Uncovered exact-date Site B docs (>=15p): {len(summary['sb_uncovered_exact_date_ge15p'])}")
    print(f"Uncovered exact-date Site B docs (5-14p): {len(summary['sb_uncovered_exact_date_5_14p'])}")


if __name__ == "__main__":
    main()
