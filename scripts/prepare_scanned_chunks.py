"""Split official scanned PDFs (listed in catalog/needs_ocr.json) into <=12-page chunks for visual reading."""

import json
import os
import sys
import fitz

NEEDS_OCR = r"d:\netanyahu_trails\catalog\needs_ocr.json"
SCRATCH_CHUNKS = r"C:\Users\User\.gemini\antigravity\brain\e1382518-8e30-44fa-a5d7-17bba1e5c6c5\scratch\scanned_chunks"
OUT_MANIFEST = r"d:\netanyahu_trails\catalog\scanned_chunks_manifest.json"
CHUNK_SIZE = 10


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.makedirs(SCRATCH_CHUNKS, exist_ok=True)
    os.makedirs(os.path.join(SCRATCH_CHUNKS, "results"), exist_ok=True)

    with open(NEEDS_OCR, encoding="utf-8") as f:
        docs = json.load(f)

    chunks = []
    for doc_info in docs:
        doc_id = doc_info["doc_id"]
        pdf_path = doc_info["pdf_path"]
        doc = fitz.open(pdf_path)
        n_pages = len(doc)
        if n_pages == 0:
            doc.close()
            continue
        for start in range(0, n_pages, CHUNK_SIZE):
            end = min(n_pages, start + CHUNK_SIZE)  # exclusive 0-based
            chunk_id = f"{doc_id}__p{start+1:04d}_{end:04d}"
            chunk_pdf = os.path.join(SCRATCH_CHUNKS, f"{chunk_id}.pdf")
            if not os.path.exists(chunk_pdf):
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

    with open(OUT_MANIFEST, "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=2)
    print(f"Prepared {len(chunks)} chunks from {len(docs)} scanned official PDFs.")


if __name__ == "__main__":
    main()
