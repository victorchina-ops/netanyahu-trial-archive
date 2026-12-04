"""Partition 100% of extracted_text/*.txt into embedded clean batch_XXX.txt files (~230k chars each)."""

import glob
import json
import os
import re
import sys

ROOT = r"d:\netanyahu_trails"
EXTRACTED_DIR = os.path.join(ROOT, "extracted_text")
CATALOG_JSON = os.path.join(ROOT, "catalog", "catalog.json")
ANALYSIS_DIR = os.path.join(ROOT, "analysis")
BATCHES_OUT_DIR = os.path.join(ANALYSIS_DIR, "batches")
BATCH_INPUTS_DIR = os.path.join(ANALYSIS_DIR, "batch_inputs")
MANIFEST_OUT = os.path.join(ANALYSIS_DIR, "reading_batches_manifest.json")

TARGET_CHARS = 230000
MAX_SINGLE_CHARS = 270000

LINE_PREFIX_RE = re.compile(r"^\[L\d{4,6}\]\s*")
BOILERPLATE_LINES = {
    "בית המשפט המחוזי בירושלים",
    "נגד",
    "נ ג ד",
    "המאשימה",
    "המאשימה:",
    ":המאשימה",
    "מדינת ישראל",
    "הנאשמים",
    "הנאשמים:",
    ":הנאשמים",
    ".1",
    "1.",
    "בנימין נתניהו",
    "בנימין נתניהו ,ת\"ז",
    ".2",
    "2.",
    "שאול אלוביץ",
    "'שאול אלוביץ ,ת\"ז",
    "042089367",
    ".3",
    "3.",
    "איריס אלוביץ",
    "'איריס אלוביץ ,ת\"ז",
    "056381353",
    ".4",
    "4.",
    "ארנון מוזס ,ת\"ז",
    "051659159",
}
BOILERPLATE_SUBSTRS = (
    "לפני כב' השופטים רבקה פרידמן",
    "לפני כבוד השופטים רבקה פרידמן",
    "לפני כבוד השופטים: רבקה פרידמן",
    "67104-01-20",
    "'מדינת ישראל נ' נתניהו",
    "מדינת ישראל נ' נתניהו ואח",
)


def clean_extracted_text(raw_text, is_protocol):
    """Strip [Lxxxx] line prefixes and repeated page-2+ header templates while keeping page 1 & 100% content."""
    out_lines = []
    in_page_ge2 = False
    in_header_zone = False
    for raw_ln in raw_text.splitlines():
        if raw_ln.startswith("=== DOC_ID:"):
            out_lines.append(raw_ln)
            continue
        if raw_ln.startswith("=== PDF_PAGE="):
            out_lines.append(raw_ln)
            in_page_ge2 = is_protocol and not raw_ln.startswith("=== PDF_PAGE=1 ")
            in_header_zone = in_page_ge2
            continue
        ln = LINE_PREFIX_RE.sub("", raw_ln).strip()
        if not ln:
            continue
        if in_page_ge2 and in_header_zone:
            if (
                ln in BOILERPLATE_LINES
                or any(sub in ln for sub in BOILERPLATE_SUBSTRS)
                or re.fullmatch(r"\d{1,2}\s+ב?[א-ת]+\s*20\d{2}", ln)
            ):
                continue
            # Leave header zone once substantive line starts (note keep a guard of <=8 boilerplate lines)
            if len(ln) > 3 and not ln.isdigit():
                in_header_zone = False
        out_lines.append(ln)
    return "\n".join(out_lines) + "\n"


def split_clean_units(doc_id, txt_path, meta):
    with open(txt_path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    is_proto = meta.get("category", "") in ("04_protocols_summary", "05_protocols_verbatim")
    cleaned = clean_extracted_text(raw, is_proto)
    if len(cleaned) <= MAX_SINGLE_CHARS:
        return [{"doc_id": doc_id, "part": "full", "text": cleaned, "chars": len(cleaned), "meta": meta}]

    parts = []
    buf = []
    buf_len = 0
    part_idx = 1
    for ln in cleaned.splitlines(keepends=True):
        if buf_len >= TARGET_CHARS and ln.startswith("=== PDF_PAGE="):
            chunk_t = "".join(buf)
            parts.append({"doc_id": doc_id, "part": f"part{part_idx:02d}", "text": chunk_t, "chars": len(chunk_t), "meta": meta})
            part_idx += 1
            buf = [f"=== DOC_ID: {doc_id} (CONTINUED PART {part_idx}) | DATE: {meta.get('date','')} ===\n"]
            buf_len = len(buf[0])
        buf.append(ln)
        buf_len += len(ln)
    if buf:
        chunk_t = "".join(buf)
        parts.append({"doc_id": doc_id, "part": f"part{part_idx:02d}", "text": chunk_t, "chars": len(chunk_t), "meta": meta})
    return parts


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.makedirs(BATCHES_OUT_DIR, exist_ok=True)
    os.makedirs(BATCH_INPUTS_DIR, exist_ok=True)

    meta_map = {}
    if os.path.exists(CATALOG_JSON):
        with open(CATALOG_JSON, encoding="utf-8") as f:
            for d in json.load(f).get("documents", []):
                meta_map[d["doc_id"]] = d

    txt_files = sorted(glob.glob(os.path.join(EXTRACTED_DIR, "*.txt")))
    units = []
    for fp in txt_files:
        doc_id = os.path.splitext(os.path.basename(fp))[0]
        meta = meta_map.get(doc_id, {"doc_id": doc_id, "date": doc_id[:10], "category": "unknown", "title_he": ""})
        units.extend(split_clean_units(doc_id, fp, meta))

    def sort_key(u):
        cat = u["meta"].get("category", "")
        prio = 0 if cat in ("01_pleadings", "02_district_decisions", "03_supreme_decisions", "06_official_exhibits") else 1
        return (prio, u["meta"].get("date", "0000"), u["doc_id"], u["part"])

    units.sort(key=sort_key)

    batches = []
    cur_items = []
    cur_chars = 0

    def flush_batch(items):
        bid = f"batch_{len(batches)+1:03d}"
        in_txt = os.path.join(BATCH_INPUTS_DIR, f"{bid}.txt")
        combined = "\n\n".join(x["text"] for x in items)
        with open(in_txt, "w", encoding="utf-8") as wf:
            wf.write(combined)
        batches.append({
            "batch_id": bid,
            "input_txt": in_txt,
            "total_chars": len(combined),
            "files": [
                {
                    "doc_id": x["doc_id"],
                    "part": x["part"],
                    "chars": x["chars"],
                    "date": x["meta"].get("date", ""),
                    "title_he": x["meta"].get("title_he", ""),
                }
                for x in items
            ],
            "out_json": os.path.join(BATCHES_OUT_DIR, f"{bid}.json"),
        })

    for u in units:
        if cur_items and (cur_chars + u["chars"] > TARGET_CHARS):
            flush_batch(cur_items)
            cur_items = []
            cur_chars = 0
        cur_items.append(u)
        cur_chars += u["chars"]
    if cur_items:
        flush_batch(cur_items)

    manifest = {
        "total_extracted_txt_files": len(txt_files),
        "total_reading_units": len(units),
        "total_batches": len(batches),
        "total_cleaned_chars": sum(b["total_chars"] for b in batches),
        "batches": batches,
    }
    with open(MANIFEST_OUT, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"Prepared {len(batches)} single-turn embedded batches covering {len(txt_files)} files ({manifest['total_cleaned_chars']:,} cleaned chars).")


if __name__ == "__main__":
    main()
