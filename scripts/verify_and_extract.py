"""Provenance gate, deduplication, canonical classification, and UTF-8 text extraction for staged PDFs."""

import glob
import hashlib
import json
import os
import re
import shutil
import sys
import fitz

ROOT = r"d:\netanyahu_trails"
STAGING_TG = os.path.join(ROOT, "staging_telegram")
STAGING_SB = os.path.join(ROOT, "staging_site_b")
DOCS_ROOT = os.path.join(ROOT, "documents")
QUARANTINE_DIR = os.path.join(ROOT, "quarantine_rejected")
EXTRACTED_DIR = os.path.join(ROOT, "extracted_text")
CATALOG_DIR = os.path.join(ROOT, "catalog")

SITE_B_JSON = os.path.join(CATALOG_DIR, "site_b_docket.json")
TG_ALL_JSON = os.path.join(CATALOG_DIR, "telegram_files.json")
TG_MANIFEST = os.path.join(CATALOG_DIR, "staging_tg_manifest.json")
SB_MANIFEST = os.path.join(CATALOG_DIR, "staging_sb_manifest.json")

CAT_DIRS = {
    "01_pleadings": os.path.join(DOCS_ROOT, "01_pleadings"),
    "02_district_decisions": os.path.join(DOCS_ROOT, "02_district_decisions"),
    "03_supreme_decisions": os.path.join(DOCS_ROOT, "03_supreme_decisions"),
    "04_protocols_summary": os.path.join(DOCS_ROOT, "04_protocols_summary"),
    "05_protocols_verbatim": os.path.join(DOCS_ROOT, "05_protocols_verbatim"),
    "06_official_exhibits": os.path.join(DOCS_ROOT, "06_official_exhibits"),
}

HEBREW_MONTHS = {
    "ינואר": 1, "פברואר": 2, "מרץ": 3, "מרס": 3, "אפריל": 4,
    "מאי": 5, "יוני": 6, "יולי": 7, "אוגוסט": 8,
    "ספטמבר": 9, "אוקטובר": 10, "נובמבר": 11, "דצמבר": 12,
}
MONTH_ALT = "|".join(HEBREW_MONTHS.keys())
HEADER_RE = re.compile(rf"(\d{{1,2}})\s+ב?({MONTH_ALT})\s*(20\d{{2}})\s+(\d{{1,6}})\b", re.MULTILINE)
DATE_HE_RE = re.compile(rf"(\d{{1,2}})\s+ב?({MONTH_ALT})\s*(20\d{{2}})", re.MULTILINE)
RELATED_CASES_RE = re.compile(
    r"67104-01-20|8489-05-26|68293-06-21|33218-09-20|49960-11-20|50090-11-20|"
    r"58651-03-21|61156-03-21|35763-07-22|54464-12-22|7363-03-24|16527-05-25|"
    r"67146-01-20|3313/20|4421/20|8338/20|9287/20|9307/20|23/21|1682/21|"
    r"1965/21|1989/21|2459/21|3875/21|4368/21|40012-05-26"
)
JUDGES_RE = re.compile(r"פרידמן[\-–\s]*פלדמן|משה בר[\-–\s]*עם|עודד שחם")
SUPREME_RE = re.compile(r"בית המשפט העליון|בש[\"״]פ|ע[\"״]פ|עפ[\"״]א|בג[\"״]ץ")
FOREIGN_COURT_RE = re.compile(
    r"בית הדין האזורי לעבודה|בית הדין הארצי לעבודה|63029-06-20|"
    r"תאגיד השידור|ארגון העיתונאים|עמותת הצלחה|חוות דעת ועדת היתרים"
)
WITNESS_RE = re.compile(
    r'(?:העד(?:ה)?|ע"ת|ע"ה)\s*(?:מס[\'\.]?\s*\d+)?\s*[:,\-]?\s*([^\n<]{3,70})'
)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_dmy(s):
    m = re.search(r"(\d{1,2})[./_-](\d{1,2})[./_-](\d{2,4})", s or "")
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 100:
        y += 2000
    if 1 <= d <= 31 and 1 <= mo <= 12 and 2016 <= y <= 2027:
        return f"{y:04d}-{mo:02d}-{d:02d}"
    return None


def parse_header_date_proto(text):
    m = HEADER_RE.search(text[:900])
    if m:
        d, mon, y, p = int(m.group(1)), HEBREW_MONTHS.get(m.group(2), 0), int(m.group(3)), int(m.group(4))
        if 1 <= d <= 31 and 1 <= mon <= 12:
            return f"{y:04d}-{mon:02d}-{d:02d}", p
    m2 = DATE_HE_RE.search(text[:900])
    if m2:
        d, mon, y = int(m2.group(1)), HEBREW_MONTHS.get(m2.group(2), 0), int(m2.group(3))
        if 1 <= d <= 31 and 1 <= mon <= 12:
            return f"{y:04d}-{mon:02d}-{d:02d}", None
    return None, None


def load_metadata_maps():
    with open(SITE_B_JSON, encoding="utf-8") as f:
        sb = json.load(f)
    sb_ugc = {str(u["ugcdocid"]): u for u in sb.get("ugc", [])}
    sb_dec = {str(d["number"]): d for d in sb.get("documents", {}).get("decisions", [])}
    sb_ver = {str(v["number"]): v for v in sb.get("documents", {}).get("verdicts", [])}

    with open(TG_ALL_JSON, encoding="utf-8") as f:
        tg_all = {str(x.get("id")): x for x in json.load(f) if x.get("id")}
    with open(TG_MANIFEST, encoding="utf-8") as f:
        tg_man = json.load(f)
    return sb_ugc, sb_dec, sb_ver, tg_all, tg_man


def classify_sb_category(kind, meta, text_head, pages, is_verbatim):
    title = (meta.get("title") or "").strip()
    if kind == "verdict":
        return "03_supreme_decisions"
    if kind == "dec":
        if "בית המשפט העליון" in text_head[:600]:
            return "03_supreme_decisions"
        return "02_district_decisions"
    # ugc
    if title == "החלטה/פס\"ד של העליון" or ("בית המשפט העליון" in text_head[:400] and "מחוזי" not in text_head[:400]):
        return "03_supreme_decisions"
    if title == "החלטה":
        return "02_district_decisions"
    if title in ("מוצג", "מכתב"):
        return "06_official_exhibits"
    if title in (
        "כתב אישום", "כתב אישום מתוקן", "כתב חשדות", "בקשה לביטול כתב אישום",
        "בקשה", "בקשה בתיק", "בקשת", "בקשת הבהרה", "טענות מקדמיות",
        "תגובה/תשובה", "תשובה לבקשה",
    ):
        if "החלטה" in text_head[:400] and pages <= 10 and "תמליל" not in text_head[:500] and title in ("בקשה", "בקשה בתיק"):
            # Could be ruling stamped on motion; keep in 01_pleadings if title is motion, or check
            return "01_pleadings"
        return "01_pleadings"
    # "פרוטוקול", "פרוטוקול מוקלט", "מסמך", "אחר (מהאתר)", "אחר (מהמזכירות)"
    if is_verbatim or ("פרוטוקול" in text_head[:700] and pages >= 10):
        return "05_protocols_verbatim"
    if "פרוטוקול" in title or ("פרוטוקול" in text_head[:500] and pages < 10):
        return "04_protocols_summary"
    if "החלטה" in text_head[:400] and pages <= 15 and "בנימין נתניהו" in text_head:
        return "02_district_decisions"
    if pages <= 40 and ("בקשה" in text_head[:400] or "תגוב" in text_head[:400] or "מענה" in text_head[:500] or "כתב אישום" in text_head[:500]):
        return "01_pleadings"
    if pages >= 20 and ("תמליל" in text_head[:800] or "כב' הש" in text_head[:1200] or 'עו"ד' in text_head[:1200]):
        return "05_protocols_verbatim"
    return "01_pleadings" if title == "אחר (מהאתר)" or title == "מסמך" else "06_official_exhibits"


def classify_tg_category(orig_name, text_head, pages, is_verbatim):
    if is_verbatim or ("תמליל פרוטוקול מוקלט" in text_head[:800]):
        return "05_protocols_verbatim"
    if "פרוטוקול" in orig_name and pages >= 10:
        return "05_protocols_verbatim"
    if "פרוטוקול" in text_head[:600] and pages < 10:
        return "04_protocols_summary"
    if SUPREME_RE.search(text_head[:700]) and "בית המשפט המחוזי בירושלים" not in text_head[:400]:
        return "03_supreme_decisions"
    if "בית המשפט המחוזי בירושלים" in text_head[:500] and ("החלטה" in text_head[:500] or "החלטה" in orig_name):
        return "02_district_decisions"
    if "החלטה" in orig_name:
        return "02_district_decisions"
    if "כתב אישום" in text_head[:600] or "מענה" in text_head[:600] or "בקשה" in text_head[:600] or "תגובה" in text_head[:600]:
        return "01_pleadings"
    return "05_protocols_verbatim" if pages >= 25 else "01_pleadings"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    for d in list(CAT_DIRS.values()) + [QUARANTINE_DIR, EXTRACTED_DIR]:
        os.makedirs(d, exist_ok=True)

    sb_ugc, sb_dec, sb_ver, tg_all, tg_man = load_metadata_maps()

    staged_items = []

    # 1. Inspect all staging_site_b PDFs (trusted from 67104-01-20 docket)
    for fp in sorted(glob.glob(os.path.join(STAGING_SB, "*.pdf"))):
        fn = os.path.basename(fp)
        m = re.match(r"^(ugc|dec|verdict)_(\d+)\.pdf$", fn)
        if not m:
            continue
        kind, oid = m.group(1), m.group(2)
        meta = (sb_ugc if kind == "ugc" else (sb_dec if kind == "dec" else sb_ver)).get(oid, {})
        try:
            doc = fitz.open(fp)
        except Exception as exc:
            staged_items.append({"path": fp, "origin": "site_b", "oid": oid, "kind": kind, "corrupt": str(exc)})
            continue
        pages = len(doc)
        p_texts = [doc[i].get_text("text") or "" for i in range(pages)]
        total_chars = sum(len(t) for t in p_texts)
        head = "\n".join(p_texts[:min(3, pages)])[:4000]
        tail = p_texts[-1][:1500] if pages > 0 else ""

        d0, n0 = parse_header_date_proto(p_texts[0]) if pages > 0 else (None, None)
        d1, n1 = parse_header_date_proto(p_texts[1]) if pages > 1 else (None, None)
        _, nlast = parse_header_date_proto(p_texts[-1]) if pages > 0 else (None, None)
        if n0 is None and n1 is not None:
            d0 = d1
            n0 = max(1, n1 - 1) if pages > 1 else n1
        if nlast is None and n0 is not None:
            nlast = n0 + pages - 1

        meta_date = parse_dmy(meta.get("date") or meta.get("uploaded"))
        doc_date = d0 or meta_date or "0000-00-00"
        is_verbatim = ("תמליל פרוטוקול מוקלט" in head or "העתק תמליל פרוטוקול מוקלט" in head)
        cat = classify_sb_category(kind, meta, head, pages, is_verbatim)
        title_he = (meta.get("title") or "").strip() or (
            "פסק דין של העליון" if kind == "verdict" else ("החלטה" if kind == "dec" else "מסמך מהתיק")
        )
        wm = WITNESS_RE.search(head)
        doc.close()

        staged_items.append({
            "path": fp,
            "origin": "site_b",
            "source_tag": f"sb_{kind}_{oid}",
            "kind": kind,
            "oid": oid,
            "sha256": sha256_file(fp),
            "size": os.path.getsize(fp),
            "pages": pages,
            "total_chars": total_chars,
            "avg_chars": total_chars / max(1, pages),
            "needs_ocr": (total_chars / max(1, pages)) < 50,
            "date": doc_date,
            "proto_start": n0,
            "proto_end": nlast,
            "is_verbatim": is_verbatim,
            "closed_doors": "בדלתיים סגורות" in head or "איסור פרסום" in head,
            "category": cat,
            "title_he": title_he,
            "witness_hint": wm.group(0).strip()[:120] if wm else "",
            "accepted": True,
            "meta_extra": meta,
        })

    # 2. Inspect all staging_telegram PDFs (strict provenance gate!)
    for fp in sorted(glob.glob(os.path.join(STAGING_TG, "*.pdf"))):
        fn = os.path.basename(fp)
        m = re.match(r"^tg_(\d+)_", fn)
        oid = m.group(1) if m else fn
        tg_info = tg_all.get(oid, {})
        man_info = tg_man.get(oid, {})
        orig_name = man_info.get("originalName") or tg_info.get("name") or fn
        try:
            doc = fitz.open(fp)
        except Exception as exc:
            staged_items.append({"path": fp, "origin": "telegram", "oid": oid, "corrupt": str(exc), "accepted": False})
            continue
        pages = len(doc)
        p_texts = [doc[i].get_text("text") or "" for i in range(pages)]
        total_chars = sum(len(t) for t in p_texts)
        head = "\n".join(p_texts[:min(3, pages)])[:5000]
        full_probe = head + "\n" + (p_texts[-1][:1500] if pages > 0 else "")

        d0, n0 = parse_header_date_proto(p_texts[0]) if pages > 0 else (None, None)
        d1, n1 = parse_header_date_proto(p_texts[1]) if pages > 1 else (None, None)
        _, nlast = parse_header_date_proto(p_texts[-1]) if pages > 0 else (None, None)
        if n0 is None and n1 is not None:
            d0 = d1
            n0 = max(1, n1 - 1) if pages > 1 else n1
        if nlast is None and n0 is not None:
            nlast = n0 + pages - 1

        # Provenance gate check
        has_case = bool(RELATED_CASES_RE.search(full_probe))
        has_panel = bool(JUDGES_RE.search(head))
        has_netanyahu_court = ("בנימין נתניהו" in full_probe or "נתניהו" in head) and (
            "מדינת ישראל" in full_probe or "בית המשפט" in full_probe or "כתב אישום" in full_probe or "היועץ המשפטי" in full_probe
        )
        has_foreign = bool(FOREIGN_COURT_RE.search(head)) and not has_case and not has_panel
        name_hints_trial = bool(
            re.search(r"מולים|מו\"לים|נתניהו|67104|אלוביץ|מוזס|פילבר|חפץ|הדס|מילצ'ן|כתב אישום|1000|2000|4000|1682-21|21016820|9307-20", orig_name)
        )

        accepted = False
        reject_reason = None
        if has_foreign:
            accepted = False
            reject_reason = "Unrelated court/proceeding (e.g., labor court / press association)"
        elif has_case or has_panel or has_netanyahu_court:
            accepted = True
        elif (total_chars / max(1, pages)) < 50 and name_hints_trial:
            accepted = True  # Scanned PDF whose filename matches trial; will verify post-OCR
        else:
            accepted = False
            reject_reason = f"Missing 67104-01-20 / related-case / Netanyahu court provenance markers (orig={orig_name})"

        doc_date = d0 or parse_dmy(orig_name) or "0000-00-00"
        is_verbatim = ("תמליל פרוטוקול מוקלט" in head or "העתק תמליל פרוטוקול מוקלט" in head)
        cat = classify_tg_category(orig_name, head, pages, is_verbatim)
        title_he = orig_name.replace(".pdf", "")
        wm = WITNESS_RE.search(head)
        doc.close()

        staged_items.append({
            "path": fp,
            "origin": "telegram",
            "source_tag": f"tg_{oid}",
            "kind": "tg",
            "oid": oid,
            "orig_name": orig_name,
            "sha256": sha256_file(fp),
            "size": os.path.getsize(fp),
            "pages": pages,
            "total_chars": total_chars,
            "avg_chars": total_chars / max(1, pages),
            "needs_ocr": (total_chars / max(1, pages)) < 50,
            "date": doc_date,
            "proto_start": n0,
            "proto_end": nlast,
            "is_verbatim": is_verbatim,
            "closed_doors": "בדלתיים סגורות" in head or "איסור פרסום" in head,
            "category": cat,
            "title_he": title_he,
            "witness_hint": wm.group(0).strip()[:120] if wm else "",
            "accepted": accepted,
            "reject_reason": reject_reason,
            "meta_extra": tg_info,
        })

    # 3. Quarantine rejected / corrupt files
    rejected = []
    accepted_items = []
    for item in staged_items:
        if item.get("corrupt") or not item.get("accepted"):
            dst = os.path.join(QUARANTINE_DIR, os.path.basename(item["path"]))
            shutil.move(item["path"], dst)
            rejected.append({
                "original_path": item["path"],
                "quarantine_path": dst,
                "origin": item.get("origin"),
                "oid": item.get("oid"),
                "orig_name": item.get("orig_name"),
                "pages": item.get("pages"),
                "reason": item.get("corrupt") or item.get("reject_reason"),
            })
        else:
            accepted_items.append(item)

    with open(os.path.join(CATALOG_DIR, "rejected_files.json"), "w", encoding="utf-8") as f:
        json.dump(rejected, f, ensure_ascii=False, indent=2)

    # 4. Smart Deduplication
    # Pass A: identical SHA-256 -> keep best metadata (prefer Telegram name + Site B metadata merged; keep one copy)
    # Pass B: matching verbatim/same-day protocols with identical (date, pages, proto_start, proto_end) and pages >= 10
    sha_groups = {}
    for it in accepted_items:
        sha_groups.setdefault(it["sha256"], []).append(it)

    deduped = []
    dedup_log = []
    for sha, grp in sha_groups.items():
        if len(grp) == 1:
            it = grp[0]
            it["sources"] = [it["source_tag"]]
            deduped.append(it)
        else:
            # Prefer site_b metadata for docket accuracy if present, preserve tg source_tag too
            grp_sorted = sorted(grp, key=lambda x: (0 if x["origin"] == "site_b" else 1, -x["total_chars"]))
            keep = grp_sorted[0]
            keep["sources"] = [x["source_tag"] for x in grp]
            for rem in grp_sorted[1:]:
                dedup_log.append({
                    "rule": "identical_sha256",
                    "kept": keep["source_tag"],
                    "removed": rem["source_tag"],
                    "removed_path": rem["path"],
                })
                os.remove(rem["path"])
            deduped.append(keep)

    # Pass B: match verbatim / identical hearing protocols re-exported with different PDF compression across TG vs Site B
    proto_sigs = {}
    final_items = []
    for it in deduped:
        if (
            it["category"] == "05_protocols_verbatim"
            and it["date"] != "0000-00-00"
            and it["proto_start"] is not None
            and it["pages"] >= 10
        ):
            sig = (it["date"], it["pages"], it["proto_start"], it["proto_end"])
            proto_sigs.setdefault(sig, []).append(it)
        else:
            final_items.append(it)

    for sig, grp in proto_sigs.items():
        if len(grp) == 1:
            final_items.append(grp[0])
        else:
            # Keep the copy with richest embedded text (if tie, prefer corrected "מתוקן"/"נוסף קטע", then telegram name)
            def score(x):
                corr = 1 if ("נוסף קטע" in x["title_he"] or "מתוקן" in x["title_he"]) else 0
                return (corr, x["total_chars"], 1 if x["origin"] == "telegram" else 0)
            grp_sorted = sorted(grp, key=score, reverse=True)
            keep = grp_sorted[0]
            all_srcs = list(keep.get("sources", [keep["source_tag"]]))
            for rem in grp_sorted[1:]:
                # Ensure total_chars are actually close before treating as identical
                maxc = max(keep["total_chars"], rem["total_chars"], 1)
                if abs(keep["total_chars"] - rem["total_chars"]) / maxc <= 0.05:
                    for s in rem.get("sources", [rem["source_tag"]]):
                        if s not in all_srcs:
                            all_srcs.append(s)
                    dedup_log.append({
                        "rule": "identical_protocol_signature",
                        "signature": list(sig),
                        "kept": keep["source_tag"],
                        "removed": rem["source_tag"],
                        "removed_path": rem["path"],
                    })
                    os.remove(rem["path"])
                else:
                    final_items.append(rem)
            keep["sources"] = all_srcs
            final_items.append(keep)

    with open(os.path.join(CATALOG_DIR, "dedup_log.json"), "w", encoding="utf-8") as f:
        json.dump(dedup_log, f, ensure_ascii=False, indent=2)

    # 5. Assign unique doc_ids, move PDFs to canonical folders, and extract UTF-8 text
    cat_short = {
        "01_pleadings": "plead",
        "02_district_decisions": "dist_dec",
        "03_supreme_decisions": "sup_dec",
        "04_protocols_summary": "proto_sum",
        "05_protocols_verbatim": "proto_verb",
        "06_official_exhibits": "exhibit",
    }

    catalog_entries = []
    needs_ocr = []
    used_ids = set()

    # Sort chronologically then source_tag
    final_items.sort(key=lambda x: (x["date"], x["category"], str(x["oid"])))

    for it in final_items:
        short = cat_short[it["category"]]
        base_id = f"{it['date']}__{short}__{it['source_tag']}"
        doc_id = base_id
        idx = 2
        while doc_id in used_ids:
            doc_id = f"{base_id}_{idx}"
            idx += 1
        used_ids.add(doc_id)

        release_category = it["category"]
        pdf_dst = os.path.join(CAT_DIRS[release_category], f"{doc_id}.pdf")
        # The signed judgment (pp. 1 and 12) supersedes its original inferred metadata.
        # Keep the published identifier, stored filename and release grouping.
        if doc_id == "0000-00-00__plead__tg_1905":
            it.update(
                date="2021-04-25",
                category="03_supreme_decisions",
                title_he="ע״פ 1682/21 - קבלת ערעור רשת מדיה ורביב דרוקר והתרת פרסום תיעוד חקירתו של שעיה סגל",
            )
        shutil.move(it["path"], pdf_dst)

        txt_dst = os.path.join(EXTRACTED_DIR, f"{doc_id}.txt")
        extraction_method = "pending_visual_ocr" if it["needs_ocr"] else "pymupdf_text"

        if not it["needs_ocr"]:
            doc = fitz.open(pdf_dst)
            lines_out = [
                f"=== DOC_ID: {doc_id} | DATE: {it['date']} | CATEGORY: {it['category']} | TITLE: {it['title_he']} ==="
            ]
            line_counter = 1
            for pi in range(len(doc)):
                pt = doc[pi].get_text("text") or ""
                _, pnum = parse_header_date_proto(pt)
                pstr = str(pnum) if pnum is not None else "?"
                lines_out.append(f"=== PDF_PAGE={pi+1} PROTO_PAGE={pstr} ===")
                for raw_ln in pt.splitlines():
                    ln = raw_ln.strip()
                    if ln:
                        lines_out.append(f"[L{line_counter:04d}] {ln}")
                        line_counter += 1
            doc.close()
            with open(txt_dst, "w", encoding="utf-8") as f:
                f.write("\n".join(lines_out) + "\n")
        else:
            needs_ocr.append({
                "doc_id": doc_id,
                "date": it["date"],
                "category": it["category"],
                "title_he": it["title_he"],
                "pages": it["pages"],
                "total_chars": it["total_chars"],
                "pdf_path": pdf_dst,
                "txt_path": txt_dst,
                "sources": it.get("sources", [it["source_tag"]]),
            })

        catalog_entries.append({
            "doc_id": doc_id,
            "date": it["date"],
            "category": it["category"],
            "title_he": it["title_he"],
            "pages": it["pages"],
            "proto_page_start": it["proto_start"],
            "proto_page_end": it["proto_end"],
            "witness_hint": it["witness_hint"],
            "closed_doors_notice": it["closed_doors"],
            "sha256": it["sha256"],
            "size_bytes": it["size"],
            "total_chars": it["total_chars"],
            "extraction_method": extraction_method,
            "sources": it.get("sources", [it["source_tag"]]),
            "pdf_path": pdf_dst,
            "txt_path": txt_dst,
        })

        if release_category != it["category"]:
            catalog_entries[-1]["release_category"] = release_category

    with open(os.path.join(CATALOG_DIR, "needs_ocr.json"), "w", encoding="utf-8") as f:
        json.dump(needs_ocr, f, ensure_ascii=False, indent=2)

    catalog_entries.sort(key=lambda entry: entry["date"])
    with open(os.path.join(CATALOG_DIR, "catalog_raw.json"), "w", encoding="utf-8") as f:
        json.dump(catalog_entries, f, ensure_ascii=False, indent=2)

    # Check staging directories empty
    rem_tg = os.listdir(STAGING_TG) if os.path.exists(STAGING_TG) else []
    rem_sb = os.listdir(STAGING_SB) if os.path.exists(STAGING_SB) else []

    print(f"Total staged scanned: {len(staged_items)}")
    print(f"Quarantined/Rejected: {len(rejected)}")
    print(f"Deduplicated & removed alternate copies: {len(dedup_log)}")
    print(f"Canonical verified documents stored: {len(catalog_entries)}")
    print(f"Needs visual OCR (avg_chars < 50): {len(needs_ocr)} (total pages: {sum(x['pages'] for x in needs_ocr)})")
    print(f"Remaining in staging_telegram: {len(rem_tg)} | staging_site_b: {len(rem_sb)}")


if __name__ == "__main__":
    main()
