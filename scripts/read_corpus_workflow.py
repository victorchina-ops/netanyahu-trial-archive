"""run_workflow script: single-turn parallel analysis over 100% of corpus batches (Semaphore 20 + coroutine wait_for)."""

import asyncio
import json
import os

MANIFEST_PATH = r"d:\netanyahu_trails\analysis\reading_batches_manifest.json"
BATCHES_DIR = r"d:\netanyahu_trails\analysis\batches"

SCHEMA = {
    "type": "object",
    "properties": {
        "batch_id": {"type": "string"},
        "doc_ids_read": {"type": "array", "items": {"type": "string"}},
        "documents": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "doc_id": {"type": "string"},
                    "date": {"type": "string"},
                    "proto_page_range": {"type": "string"},
                    "witnesses": {"type": "array", "items": {"type": "string"}},
                    "case_tags": {"type": "array", "items": {"type": "string"}},
                    "prosecution_points": {"type": "array", "items": {"type": "string"}},
                    "defense_points": {"type": "array", "items": {"type": "string"}},
                    "judicial_remarks_and_decisions": {"type": "array", "items": {"type": "string"}},
                    "verbatim_quotes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "speaker": {"type": "string"},
                                "page_ref": {"type": "string"},
                                "side": {"type": "string"},
                                "quote_he": {"type": "string"},
                            },
                            "required": ["speaker", "page_ref", "quote_he"],
                        },
                    },
                    "summary_he": {"type": "string"},
                },
                "required": [
                    "doc_id",
                    "witnesses",
                    "case_tags",
                    "prosecution_points",
                    "defense_points",
                    "judicial_remarks_and_decisions",
                    "summary_he",
                ],
            },
        },
    },
    "required": ["batch_id", "doc_ids_read", "documents"],
}


def is_valid_batch_json(path, expected_doc_ids):
    if not os.path.exists(path):
        return False
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        read_ids = set(data.get("doc_ids_read") or [])
        return bool(expected_doc_ids) and all(d in read_ids for d in expected_doc_ids)
    except Exception:
        return False


async def run_reading_pool(todo):
    sem = asyncio.Semaphore(8)
    done_cnt = 0

    async def worker(batch):
        nonlocal done_cnt
        expected_ids = sorted({f["doc_id"] for f in batch["files"]})
        out_json = batch["out_json"]
        if is_valid_batch_json(out_json, expected_ids):
            return

        with open(batch["input_txt"], encoding="utf-8") as tf:
            embedded_text = tf.read()

        files_meta = "\n".join(
            f"- `doc_id={f['doc_id']}` (part={f['part']}, date={f['date']}): {f['title_he']}"
            for f in batch["files"]
        )

        prompt = f"""Exhaustive Archival Legal Analysis Batch: {batch['batch_id']} (Case ת"פ 67104-01-20)
ALL COMPLETE TEXT OF THE ASSIGNED OFFICIAL COURT DOCUMENTS IS EMBEDDED BELOW. DO NOT CALL read_file OR ANY OTHER TOOL — analyze every document and page below thoroughly and call `finish` immediately in a single turn!

DOCUMENTS INCLUDED IN THIS BATCH ({expected_ids}):
{files_meta}

EXTRACTION RULES (strictly neutral, objective, evidence-based Hebrew; no external commentary; cite PDF/proto page numbers):
1. Include EVERY `doc_id` from {expected_ids} in `doc_ids_read` and return an entry in `documents` for each document.
2. `witnesses`: Exact names/roles of witnesses heard or examined (e.g., שלמה פילבר, ניר חפץ, אילן ישועה, הדס קליין, ארנון מילצ'ן, ארנון מוזס, ארי הרו, בנימין נתניהו, אביחי מנדלבליט, גלי בהרב-מיארה, רוני אלשיך, כורש ברנור, עדי משרד התקשורת וכו').
3. `case_tags`: Choose from `["4000", "1000", "2000", "preliminary", "section17", "abuse_of_process", "pegasus", "section74", "procedural"]`.
4. `prosecution_points`: Specific factual findings, exhibits (`ת/...`), or testimony supporting Prosecution's case with page refs.
5. `defense_points`: Cross-examination admissions, contradictions, investigative flaws (`מחדלי חקירה`, `עדי מדינה`, `תרגילי חקירה`), exhibits (`נ/...`), or defense arguments for Defendant 1 (Benjamin Netanyahu) with page refs.
6. `judicial_remarks_and_decisions`: Rulings, panel questions, evidentiary remarks (Judges Friedman-Feldman, Bar-Am, Shaham).
7. `verbatim_quotes`: Key exact short Hebrew quotes with `speaker`, `page_ref`, and `side` (`prosecution` / `defense` / `court`).
8. `summary_he`: Concise legal-evidentiary summary in Hebrew.

=== BEGIN EMBEDDED OFFICIAL DOCUMENTS ===
{embedded_text}
=== END EMBEDDED OFFICIAL DOCUMENTS ==="""

        async with sem:
            for attempt in range(2):
                try:
                    async def _run_agent():
                        return await agent(
                            prompt,
                            schema=SCHEMA,
                            role=f"Reader {batch['batch_id']}",
                            type_name="self",
                            model="flash",
                        )

                    res = await asyncio.wait_for(_run_agent(), timeout=210)
                    os.makedirs(os.path.dirname(out_json), exist_ok=True)
                    with open(out_json, "w", encoding="utf-8") as f:
                        json.dump(res, f, ensure_ascii=False, indent=2)
                    done_cnt += 1
                    if done_cnt % 25 == 0 or done_cnt == len(todo):
                        log(f"Reading progress: {done_cnt}/{len(todo)} batches done")
                    return
                except Exception as exc:
                    if attempt == 0:
                        log(f"Retry Reader {batch['batch_id']}: {str(exc)[:140]}")
                    else:
                        log(f"FAILED Reader {batch['batch_id']}: {str(exc)[:180]}")
                        with open(out_json + ".err", "w", encoding="utf-8") as ef:
                            ef.write(str(exc))
                        return

    await parallel(todo, worker)


async def main():
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        manifest = json.load(f)

    batches = manifest["batches"]
    todo = [
        b
        for b in batches
        if not is_valid_batch_json(b["out_json"], sorted({f["doc_id"] for f in b["files"]}))
    ]
    phase("Single-Turn Parallel Reading of 100% Corpus (Semaphore 20)")
    log(f"Total batches: {len(batches)} | Already valid: {len(batches) - len(todo)} | Remaining: {len(todo)}")

    if todo:
        await run_reading_pool(todo)

    log("Corpus reading pool finished.")
    print(f"READ_WORKFLOW_TOTAL_BATCHES={len(batches)}")


await main()
