"""Keep all completed OCR chunk JSONs and re-split remaining un-OCRed pages into fast <=5p chunks."""

import glob
import json
import os
import sys
import fitz

CATALOG_DIR = r"d:\netanyahu_trails\catalog"
NEEDS_OCR = os.path.join(CATALOG_DIR, "needs_ocr.json")
SCRATCH_CHUNKS = r"C:\Users\User\.gemini\antigravity\brain\e1382518-8e30-44fa-a5d7-17bba1e5c6c5\scratch\scanned_chunks"
RESULTS_DIR = os.path.join(SCRATCH_CHUNKS, "results")
OUT_MANIFEST = os.path.join(CATALOG_DIR, "scanned_chunks_manifest.json")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # Map already completed pages per doc_id from existing results/*.json
    done_pages_by_doc = {}
    existing_chunks = []
    for jp in sorted(glob.glob(os.path.join(RESULTS_DIR, "*.json"))):
        try:
            with open(jp, encoding="utf-8") as f:
                data = json.load(f)
            cid = data.get("chunk_id") or os.path.splitext(os.path.basename(jp))[0]
            doc_id = cid.split("__p")[0]
            pages = data.get("pages") or []
            if pages:
                s = done_pages_by_doc.setdefault(doc_id, set())
                for pg in pages:
                    if isinstance(pg.get("pdf_page"), int):
                        s.add(pg["pdf_page"])
                existing_chunks.append({
                    "chunk_id": cid,
                    "doc_id": doc_id,
                    "page_start_1based": min(pg.get("pdf_page", 1) for pg in pages),
                    "page_end_1based": max(pg.get("pdf_page", 1) for pg in pages),
                    "num_pages": len(pages),
                    "chunk_pdf_path": os.path.join(SCRATCH_CHUNKS, f"{cid}.pdf"),
                    "result_json_path": jp,
                    "already_done": True,
                })
        except Exception:
            pass

    # Clean stale .err files
    for ep in glob.glob(os.path.join(RESULTS_DIR, "*.err")):
        os.remove(ep)

    with open(NEEDS_OCR, encoding="utf-8") as f:
        docs = json.load(f)

    manifest = list(existing_chunks)
    new_chunks = 0
    for d in docs:
        doc_id = d["doc_id"]
        pdf_path = d["pdf_path"]
        doc = fitz.open(pdf_path)
        n_pages = len(doc)
        done_set = done_pages_by_doc.get(doc_id, set())
        remaining_pages = [p for p in range(1, n_pages + 1) if p not in done_set]
        if not remaining_pages:
            doc.close()
            continue

        # Group contiguous remaining pages into slices (<=2p for sb_ugc_590 pages 37..48, else <=5p)
        step = 5
        idx = 0
        while idx < len(remaining_pages):
            # Build contiguous run up to slice size
            p0 = remaining_pages[idx]
            cur_step = 2 if ("sb_ugc_590" in doc_id and 37 <= p0 <= 48) else step
            run = [p0]
            while (
                idx + len(run) < len(remaining_pages)
                and len(run) < cur_step
                and remaining_pages[idx + len(run)] == run[-1] + 1
            ):
                run.append(remaining_pages[idx + len(run)])
            idx += len(run)

            s_p, e_p = run[0], run[-1]
            cid = f"{doc_id}__p{s_p:04d}_{e_p:04d}_s"
            res_p = os.path.join(RESULTS_DIR, f"{cid}.json")
            chunk_pdf = os.path.join(SCRATCH_CHUNKS, f"{cid}.pdf")
            if not os.path.exists(chunk_pdf):
                sub = fitz.open()
                sub.insert_pdf(doc, from_page=s_p - 1, to_page=e_p - 1)
                sub.save(chunk_pdf)
                sub.close()
            manifest.append({
                "chunk_id": cid,
                "doc_id": doc_id,
                "date": d["date"],
                "category": d["category"],
                "title_he": d["title_he"],
                "page_start_1based": s_p,
                "page_end_1based": e_p,
                "num_pages": len(run),
                "chunk_pdf_path": chunk_pdf,
                "txt_path": d["txt_path"],
                "result_json_path": res_p,
                "already_done": False,
            })
            new_chunks += 1
        doc.close()

    with open(OUT_MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(
        f"Preserved {len(existing_chunks)} done chunks ({sum(len(v) for v in done_pages_by_doc.values())} pages). "
        f"Created {new_chunks} fast <=5p chunks for remaining pages. Total manifest entries: {len(manifest)}"
    )


if __name__ == "__main__":
    main()
