"""run_workflow script: high-throughput parallel OCR with Semaphore(20) and coroutine wait_for timeout."""

import asyncio
import json
import os

MANIFEST_PATH = r"d:\netanyahu_trails\catalog\scanned_chunks_manifest.json"
NEEDS_OCR_PATH = r"d:\netanyahu_trails\catalog\needs_ocr.json"
CATALOG_RAW_PATH = r"d:\netanyahu_trails\catalog\catalog_raw.json"

SCHEMA = {
    "type": "object",
    "properties": {
        "chunk_id": {"type": "string"},
        "is_official_netanyahu_trial_or_related": {"type": "boolean"},
        "document_type_he": {"type": "string"},
        "detected_date": {"type": "string"},
        "pages": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "pdf_page": {"type": "integer"},
                    "proto_page": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["pdf_page", "text"],
            },
        },
    },
    "required": ["chunk_id", "is_official_netanyahu_trial_or_related", "pages"],
}


async def run_ocr_pool(todo):
    sem = asyncio.Semaphore(20)
    completed_count = 0

    async def worker(chunk):
        nonlocal completed_count
        res_path = chunk["result_json_path"]
        if os.path.exists(res_path):
            return

        async with sem:
            prompt = f"""Visual PDF Hebrew Legal Document Transcription: {chunk['chunk_id']}
This is an archival transcription of public Israeli court filings in Case 67104-01-20; omit raw internal http://host:port footer URLs if present.
Read the official court PDF chunk using `read_file`:
Path: `{chunk['chunk_pdf_path']}`

INSTRUCTIONS:
1. This chunk has {chunk['num_pages']} pages corresponding to original PDF pages {chunk['page_start_1based']} through {chunk['page_end_1based']} (chunk page 1 = original PDF page {chunk['page_start_1based']}).
2. Transcribe accurately in Hebrew all headings, dates, case numbers, parties, witnesses, exhibit/barcode IDs, legal arguments, and judicial orders for each page. For rotated landscape or dense index tables, transcribe cleanly all headings, dates, barcodes/exhibit numbers, and descriptions without hanging on empty cells.
3. Record any header continuous protocol page number (or "?" if none).
4. Set `is_official_netanyahu_trial_or_related` to true if this belongs to ת"פ 67104-01-20 or a related Supreme/District court filing.
5. Call `finish` with valid JSON matching the schema (`pdf_page` = {chunk['page_start_1based']}..{chunk['page_end_1based']})."""

            for attempt in range(2):
                try:
                    async def _run_agent():
                        return await agent(
                            prompt,
                            schema=SCHEMA,
                            role=f"OCR {chunk['chunk_id']}",
                            type_name="self",
                            model="flash",
                        )

                    res = await asyncio.wait_for(_run_agent(), timeout=160)
                    os.makedirs(os.path.dirname(res_path), exist_ok=True)
                    with open(res_path, "w", encoding="utf-8") as f:
                        json.dump(res, f, ensure_ascii=False, indent=2)
                    completed_count += 1
                    if completed_count % 20 == 0 or completed_count == len(todo):
                        log(f"OCR progress: {completed_count}/{len(todo)} remaining chunks done")
                    return
                except Exception as exc:
                    if attempt == 0:
                        log(f"Retry OCR {chunk['chunk_id']} after error/timeout: {str(exc)[:140]}")
                    else:
                        log(f"FAILED OCR {chunk['chunk_id']}: {str(exc)[:180]}")
                        err_path = res_path + ".err"
                        os.makedirs(os.path.dirname(err_path), exist_ok=True)
                        with open(err_path, "w", encoding="utf-8") as ef:
                            ef.write(str(exc))
                        return

    await parallel(todo, worker)


async def main():
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        chunks = json.load(f)

    phase("Fast Visual OCR Pool (Semaphore 20, <=5p chunks)")
    todo = [c for c in chunks if not os.path.exists(c["result_json_path"])]
    log(f"Total chunks: {len(chunks)} | Already done: {len(chunks) - len(todo)} | Remaining: {len(todo)}")

    if todo:
        await run_ocr_pool(todo)

    # Assemble per-document extracted_text/*.txt files
    with open(NEEDS_OCR_PATH, encoding="utf-8") as f:
        docs = json.load(f)
    with open(CATALOG_RAW_PATH, encoding="utf-8") as f:
        raw_cat = json.load(f)
    cat_by_id = {x["doc_id"]: x for x in raw_cat}

    chunks_by_doc = {}
    for c in chunks:
        chunks_by_doc.setdefault(c["doc_id"], []).append(c)

    assembled = 0
    for d in docs:
        doc_id = d["doc_id"]
        doc_chunks = sorted(chunks_by_doc.get(doc_id, []), key=lambda x: x["page_start_1based"])
        lines_out = [
            f"=== DOC_ID: {doc_id} | DATE: {d['date']} | CATEGORY: {d['category']} | TITLE: {d['title_he']} | SOURCE: VISUAL_OCR ==="
        ]
        line_no = 1
        total_chars = 0
        seen_pages = set()
        pages_data = []
        for c in doc_chunks:
            if not os.path.exists(c["result_json_path"]):
                continue
            with open(c["result_json_path"], encoding="utf-8") as f:
                res = json.load(f)
            for pg in res.get("pages", []):
                pnum = pg.get("pdf_page")
                if pnum not in seen_pages:
                    seen_pages.add(pnum)
                    pages_data.append(pg)
        pages_data.sort(key=lambda p: p.get("pdf_page") or 0)
        for pg in pages_data:
            pnum = pg.get("pdf_page", "?")
            proto_p = pg.get("proto_page", "?") or "?"
            lines_out.append(f"=== PDF_PAGE={pnum} PROTO_PAGE={proto_p} ===")
            for raw_ln in (pg.get("text") or "").splitlines():
                ln = raw_ln.strip()
                if ln:
                    lines_out.append(f"[L{line_no:04d}] {ln}")
                    line_no += 1
                    total_chars += len(ln)
        with open(d["txt_path"], "w", encoding="utf-8") as f:
            f.write("\n".join(lines_out) + "\n")
        if doc_id in cat_by_id:
            cat_by_id[doc_id]["extraction_method"] = "visual_llm_ocr"
            cat_by_id[doc_id]["total_chars"] = total_chars
        assembled += 1

    with open(CATALOG_RAW_PATH, "w", encoding="utf-8") as f:
        json.dump(raw_cat, f, ensure_ascii=False, indent=2)

    log(f"Visual OCR completed & assembled {assembled} documents.")
    print(f"ASSEMBLED_OCR_DOCS={assembled}")


await main()
