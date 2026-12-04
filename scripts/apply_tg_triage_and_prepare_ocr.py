"""Quarantine the 49 visually-confirmed non-67104 TG scanned PDFs and rebuild OCR chunks for verified 67104 PDFs."""

import glob
import json
import os
import shutil
import sys
import fitz

ROOT = r"d:\netanyahu_trails"
CATALOG_DIR = os.path.join(ROOT, "catalog")
QUARANTINE_DIR = os.path.join(ROOT, "quarantine_rejected")
SCRATCH_CHUNKS = r"C:\Users\User\.gemini\antigravity\brain\e1382518-8e30-44fa-a5d7-17bba1e5c6c5\scratch\scanned_chunks"

KEEP_TG_SCANNED = {"1338", "1745", "1750", "1820", "1843", "1848", "1849", "1850"}
CHUNK_SIZE = 12


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    with open(os.path.join(CATALOG_DIR, "catalog_raw.json"), encoding="utf-8") as f:
        cat_raw = json.load(f)
    with open(os.path.join(CATALOG_DIR, "needs_ocr.json"), encoding="utf-8") as f:
        needs_ocr = json.load(f)
    with open(os.path.join(CATALOG_DIR, "rejected_files.json"), encoding="utf-8") as f:
        rejected = json.load(f)

    needs_ids = {x["doc_id"] for x in needs_ocr}
    to_quarantine = set()
    for x in needs_ocr:
        did = x["doc_id"]
        if "__tg_" in did:
            tg_id = did.split("__tg_")[-1]
            if tg_id not in KEEP_TG_SCANNED:
                to_quarantine.add(did)

    new_cat = []
    for d in cat_raw:
        did = d["doc_id"]
        if did in to_quarantine:
            src_pdf = d["pdf_path"]
            dst_pdf = os.path.join(QUARANTINE_DIR, os.path.basename(src_pdf))
            if os.path.exists(src_pdf):
                shutil.move(src_pdf, dst_pdf)
            rejected.append({
                "original_path": src_pdf,
                "quarantine_path": dst_pdf,
                "origin": "telegram",
                "oid": did.split("__tg_")[-1],
                "orig_name": d.get("title_he"),
                "pages": d.get("pages"),
                "reason": "Visually triaged on page-1 contact sheet: unrelated civil defamation/FOIA suit (not ת\"פ 67104-01-20)",
            })
        else:
            # Ensure 1849 (Friedman-Feldman decision) is categorized in 02_district_decisions
            if did.endswith("__tg_1849") and d["category"] != "02_district_decisions":
                new_did = did.replace("__plead__", "__dist_dec__")
                new_pdf = os.path.join(ROOT, "documents", "02_district_decisions", f"{new_did}.pdf")
                if os.path.exists(d["pdf_path"]):
                    shutil.move(d["pdf_path"], new_pdf)
                d["doc_id"] = new_did
                d["category"] = "02_district_decisions"
                d["pdf_path"] = new_pdf
                d["txt_path"] = os.path.join(ROOT, "extracted_text", f"{new_did}.txt")
            new_cat.append(d)

    new_needs = []
    for x in needs_ocr:
        if x["doc_id"] in to_quarantine:
            continue
        if x["doc_id"].endswith("__tg_1849"):
            new_did = x["doc_id"].replace("__plead__", "__dist_dec__")
            x["doc_id"] = new_did
            x["category"] = "02_district_decisions"
            x["pdf_path"] = os.path.join(ROOT, "documents", "02_district_decisions", f"{new_did}.pdf")
            x["txt_path"] = os.path.join(ROOT, "extracted_text", f"{new_did}.txt")
        new_needs.append(x)

    with open(os.path.join(CATALOG_DIR, "catalog_raw.json"), "w", encoding="utf-8") as f:
        json.dump(new_cat, f, ensure_ascii=False, indent=2)
    with open(os.path.join(CATALOG_DIR, "needs_ocr.json"), "w", encoding="utf-8") as f:
        json.dump(new_needs, f, ensure_ascii=False, indent=2)
    with open(os.path.join(CATALOG_DIR, "rejected_files.json"), "w", encoding="utf-8") as f:
        json.dump(rejected, f, ensure_ascii=False, indent=2)

    # Rebuild clean <=12-page OCR chunks in scratch
    if os.path.exists(SCRATCH_CHUNKS):
        shutil.rmtree(SCRATCH_CHUNKS)
    os.makedirs(os.path.join(SCRATCH_CHUNKS, "results"), exist_ok=True)

    chunks = []
    for doc_info in new_needs:
        doc_id = doc_info["doc_id"]
        doc = fitz.open(doc_info["pdf_path"])
        n_pages = len(doc)
        for start in range(0, n_pages, CHUNK_SIZE):
            end = min(n_pages, start + CHUNK_SIZE)
            chunk_id = f"{doc_id}__p{start+1:04d}_{end:04d}"
            chunk_pdf = os.path.join(SCRATCH_CHUNKS, f"{chunk_id}.pdf")
            sub = fitz.open()
            sub.insert_pdf(doc, from_page=start, to_page=end - 1)
            sub.save(chunk_pdf)
            sub.close()
            chunks.append({
                "chunk_id": chunk_id,
                "doc_id": doc_id,
                "date": doc_info["date"],
                "category": doc_info["category"],
                "title_he": doc_info["title_he"],
                "page_start_1based": start + 1,
                "page_end_1based": end,
                "num_pages": end - start,
                "chunk_pdf_path": chunk_pdf,
                "txt_path": doc_info["txt_path"],
                "result_json_path": os.path.join(SCRATCH_CHUNKS, "results", f"{chunk_id}.json"),
            })
        doc.close()

    with open(os.path.join(CATALOG_DIR, "scanned_chunks_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=2)

    print(f"Quarantined non-67104 scanned TG PDFs: {len(to_quarantine)} (total rejected: {len(rejected)})")
    print(f"Remaining verified canonical docs: {len(new_cat)}")
    print(f"Verified official scanned PDFs needing OCR: {len(new_needs)} ({sum(x['pages'] for x in new_needs)} pages) -> {len(chunks)} chunks (<=12p)")


if __name__ == "__main__":
    main()
