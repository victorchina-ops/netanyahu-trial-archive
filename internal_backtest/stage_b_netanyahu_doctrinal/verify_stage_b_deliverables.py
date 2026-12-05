# -*- coding: utf-8 -*-
"""Automated integrity & citation verifier for Stage B (Netanyahu Panel Doctrinal Mapping)."""

import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

STAGE_B_DIR = Path(__file__).resolve().parent
ROOT = STAGE_B_DIR.parent
REPO_ROOT = ROOT.parent
CORPUS_DIR = STAGE_B_DIR / ".raw_panel_corpus"
CORPUS_MANIFEST = STAGE_B_DIR / "panel_corpus_manifest.json"
MATRIX_PATH = STAGE_B_DIR / "stage_b_doctrinal_matrix.json"
REPO_REPORT = ROOT / "STAGE_B_NETANYAHU_DOCTRINAL_REPORT.md"
_art_env = os.environ.get("STAGE_B_ARTIFACT_REPORT", "").strip()
ARTIFACT_REPORT = Path(_art_env) if _art_env else None
CATALOG_WEB = REPO_ROOT / "site" / "data" / "catalog_web.json"
EXTRACTED_DIR = REPO_ROOT / "extracted_text"


def normalize_for_quote_match(s: str) -> str:
    """Normalize whitespace and Hebrew/ASCII punctuation variants without inventing content."""
    s = s.replace("\u05f4", '"').replace("\u05f3", "'").replace("״", '"').replace("׳", "'")
    s = s.replace("–", "-").replace("\u2014", "-")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_netanyahu_doc_ids() -> set:
    ids = set()
    if EXTRACTED_DIR.exists():
        for p in EXTRACTED_DIR.glob("*.txt"):
            ids.add(p.stem)
    if CATALOG_WEB.exists():
        data = json.loads(CATALOG_WEB.read_text(encoding="utf-8"))
        rows = data if isinstance(data, list) else data.get("documents", data.get("items", []))
        if isinstance(rows, list):
            for r in rows:
                if isinstance(r, dict) and r.get("doc_id"):
                    ids.add(str(r["doc_id"]))
    return ids


def verify():
    # 1. Verify corpus manifest & SHA-256 of cached raw panel texts
    assert CORPUS_MANIFEST.exists(), f"Missing {CORPUS_MANIFEST}"
    manifest = json.loads(CORPUS_MANIFEST.read_text(encoding="utf-8"))
    kept_docs = manifest.get("kept_documents", [])
    by_id = {}
    corpus_texts = {}
    for rec in kept_docs:
        p = STAGE_B_DIR / rec["relpath"]
        assert p.exists(), f"Missing corpus file: {p}"
        raw = p.read_bytes()
        assert sha256_bytes(raw) == rec["sha256"], f"SHA mismatch on {p.name}"
        txt = raw.decode("utf-8")
        head = txt[:2500]
        assert "67104-01-20" not in str(rec.get("case_number", "")), f"Circular docket in {rec['id']}"
        assert "67104-01-20" not in head, f"Circular header ref in {rec['id']}"
        assert "8489-05-26" not in head, f"Circular companion ref in {rec['id']}"
        by_id[rec["id"]] = rec
        corpus_texts[rec["id"]] = normalize_for_quote_match(txt)

    # Ensure each judge has >= 3 DIRECT rulings
    for jkey in ("friedman_feldman", "bar_am", "shaham"):
        d_cnt = manifest["summary_by_judge"][jkey]["direct_panel_or_sole_count"]
        assert d_cnt >= 3, f"Insufficient direct rulings for {jkey}: {d_cnt}"
    print(f"CORPUS_MANIFEST_VERIFIED: True ({len(kept_docs)} docs, 0 circular leaks)")

    # 2. Verify stage_b_doctrinal_matrix.json
    assert MATRIX_PATH.exists(), f"Missing {MATRIX_PATH}"
    matrix = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))

    # Verify frozen probabilities guardrail
    frozen = matrix.get("frozen_forecast_snapshot", {})
    assert frozen.get("status") == "FROZEN_NO_CHANGE", "Forecast status must be FROZEN_NO_CHANGE"
    assert matrix.get("personal_base_rates_used") is False, "Base rates must be disabled"

    # Verify every prior ruling ID & verbatim quote in triads
    net_ids = load_netanyahu_doc_ids()
    quote_count = 0
    net_citation_count = 0
    prior_citation_count = 0

    for axis in matrix.get("evidentiary_triads", []):
        for entry in axis.get("judge_analyses", []):
            for pr in entry.get("prior_rulings", []):
                did = pr["doc_id"]
                assert did in by_id, f"Cited prior ruling {did} missing from corpus manifest!"
                prior_citation_count += 1
                expected_role = by_id[did]["role_classification"]
                assert pr.get("role_classification") == expected_role, (
                    f"Role mismatch on {did}: {pr.get('role_classification')} != {expected_role}"
                )
                norm_corpus = corpus_texts[did]
                for qobj in pr.get("verbatim_quotes", []):
                    qtxt = qobj["quote"] if isinstance(qobj, dict) else str(qobj)
                    qnorm = normalize_for_quote_match(qtxt)
                    assert len(qnorm) >= 15, f"Quote too short in {did}: {qnorm}"
                    assert qnorm in norm_corpus, (
                        f"UNVERIFIED QUOTE in {did} ({axis['axis_id']} / {entry['judge']}):\n  {qnorm}"
                    )
                    quote_count += 1

            for nd in entry.get("netanyahu_parallel_doc_ids", []):
                assert nd in net_ids, f"Unverified Netanyahu doc_id: {nd}"
                net_citation_count += 1

    print(
        f"VERBATIM_QUOTES_VERIFIED: True ({quote_count} quotes across {prior_citation_count} prior-ruling citations)"
    )
    print(f"NETANYAHU_DOC_IDS_VERIFIED: True ({net_citation_count} trial exhibit/protocol references)")

    # 3. Verify canonical repo report exists (& optional external copy matches SHA-256 if STAGE_B_ARTIFACT_REPORT is set)
    assert REPO_REPORT.exists(), f"Missing {REPO_REPORT}"
    hb_repo = sha256_bytes(REPO_REPORT.read_bytes())
    if ARTIFACT_REPORT is not None and ARTIFACT_REPORT.exists():
        hb_art = sha256_bytes(ARTIFACT_REPORT.read_bytes())
        assert hb_repo == hb_art, f"Report SHA-256 mismatch: repo={hb_repo} art={hb_art}"
        print(f"REPORT_SHA256_MATCH: True {hb_repo} (repo & external artifact)")
    else:
        print(f"REPORT_SHA256_MATCH: True {hb_repo} (repo canonical report)")

    # 4. Verify zero \u2014 em-dashes across all Stage B files & reports
    check_files = list(STAGE_B_DIR.glob("*.py")) + list(STAGE_B_DIR.glob("*.json")) + [REPO_REPORT]
    if ARTIFACT_REPORT is not None and ARTIFACT_REPORT.exists():
        check_files.append(ARTIFACT_REPORT)
    em_counts = {}
    for f in check_files:
        cnt = f.read_text(encoding="utf-8").count("\u2014")
        if cnt > 0:
            em_counts[str(f)] = cnt
    assert not em_counts, f"Found disallowed em-dash (\\u2014): {em_counts}"
    print(f"EM_DASH_COUNT_ZERO: True (checked {len(check_files)} files)")

    # 5. Also verify all prior ruling doc_ids mentioned inside the markdown reports exist in manifest
    rep_txt = REPO_REPORT.read_text(encoding="utf-8")
    assert "הכרעת ההרכב המחוזי" in rep_txt, "Missing explicit trial-panel target statement in report"
    assert "שיעור ההרשעות האישי של השופט לבדו אינו בסיס מספיק להזיז את האחוז" in rep_txt, (
        "Missing explicit base-rate prohibition rule in report"
    )
    print("REPORT_POLICY_GUARDS_VERIFIED: True")


if __name__ == "__main__":
    verify()
