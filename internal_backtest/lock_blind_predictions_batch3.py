# -*- coding: utf-8 -*-
"""Cryptographic pre-unsealing SHA-256 lock for Batch 3 Pilot (A/B Judge Profile Experiment)."""

from datetime import datetime, timezone
import glob
import hashlib
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.abspath(__file__))
CASES_DIR = os.path.join(ROOT, "cases")
SIM_DIR = os.path.join(ROOT, "simulated_verdicts")
SEALED_DIR = os.path.join(ROOT, "sealed_ground_truth")
OUT_MANIFEST = os.path.join(ROOT, "blind_lock_manifest_batch3_pilot.json")

BATCH3_CASES = ("case_G", "case_H", "case_I")
PRED_FILES = [
    ("case_G_base", os.path.join(SIM_DIR, "case_G_base_blind_prediction.md")),
    ("case_G_profile", os.path.join(SIM_DIR, "case_G_profile_blind_prediction.md")),
    ("case_H_base", os.path.join(SIM_DIR, "case_H_base_blind_prediction.md")),
    ("case_H_profile", os.path.join(SIM_DIR, "case_H_profile_blind_prediction.md")),
    ("case_I_base", os.path.join(SIM_DIR, "case_I_base_blind_prediction.md")),
    ("case_I_profile", os.path.join(SIM_DIR, "case_I_profile_blind_prediction.md")),
]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def verify_prior_lock(lock_path, label):
    with open(lock_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    mismatches = []
    for cid, meta in data["predictions"].items():
        if not os.path.exists(meta["path"]) or sha256_file(meta["path"]) != meta["sha256"]:
            mismatches.append((cid, "prediction", meta["path"]))
    for cid, files in data["blind_inputs"].items():
        # prior batches used cases/case_X/blind_inputs/
        inp_dir = os.path.join(CASES_DIR, cid, "blind_inputs")
        for fn, meta in files.items():
            fp = os.path.join(inp_dir, fn)
            if not os.path.exists(fp) or sha256_file(fp) != meta["sha256"]:
                mismatches.append((cid, fn, fp))
    if mismatches:
        raise RuntimeError(f"{label} integrity verification FAILED: {mismatches}")
    print(f"Verified {label}: sha256_match=True (0 mismatches)")
    return True


def audit_prediction_tables(key, path):
    with open(path, "r", encoding="utf-8") as f:
        txt = f.read()
    if "\u2014" in txt:
        raise ValueError(f"Em-dash found in {path}")
    # Inspect markdown table rows inside 5.1 / 5.2 / 5.3 sections (before 5.4)
    checked_rows = 0
    for line in txt.splitlines():
        s = line.strip()
        if not s.startswith("|") or ":---" in s or "---" in s:
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not cells:
            continue
        # Extract percentage cells from outcome rows (skip 5.4 ranges/currency tables)
        pct_vals = []
        has_range_or_currency = False
        for c in cells:
            if "ש\"ח" in c or "חודשים" in c or "שעות" in c or re.search(r"\d+\s*-\s*\d+%", c) or "0% אחריות" in c or "0% אשם" in c or "100% הנזק" in c or "15%-50%" in c or ">=51%" in c:
                has_range_or_currency = True
            m = re.fullmatch(r"(?:[^:]*:\s*)?\*{0,2}`?(\d{1,3})%`?\*{0,2}", c)
            if m:
                pct_vals.append(int(m.group(1)))
        if has_range_or_currency:
            continue
        # Only audit rows where >=2 probability cells appear
        if len(pct_vals) >= 2:
            # Handle optional trailing '100%' total column
            if len(pct_vals) >= 3 and pct_vals[-1] == 100 and sum(pct_vals[:-1]) == 100:
                probs = pct_vals[:-1]
            else:
                probs = pct_vals
            total = sum(probs)
            if total != 100:
                raise ValueError(f"{key} row sum != 100 ({probs}, sum={total}) on line: {s}")
            if any(p < 1 or p > 99 for p in probs):
                raise ValueError(f"{key} Cromwell violation (<1% or >99%) in {probs} on line: {s}")
            checked_rows += 1
    if checked_rows < 5:
        raise ValueError(f"{key} had unexpectedly few audited probability rows: {checked_rows}")
    print(f"Audited {key}: {len(txt)} chars | {checked_rows} probability rows valid (1%<=p<=99%, sum=100%, 0 em-dashes)")


def main():
    os.makedirs(SEALED_DIR, exist_ok=True)
    existing_gt = [
        os.path.basename(p)
        for p in glob.glob(os.path.join(SEALED_DIR, "case_[GHI]*"))
    ]
    if existing_gt:
        raise RuntimeError(f"PRE-UNSEALING VIOLATION: ground truth already exists: {existing_gt}")

    b1_ok = verify_prior_lock(os.path.join(ROOT, "blind_lock_manifest.json"), "Batch 1")
    b2_ok = verify_prior_lock(os.path.join(ROOT, "blind_lock_manifest_batch2.json"), "Batch 2")

    manifest = {
        "batch": "3_pilot_judge_profile",
        "locked_at_utc": datetime.now(timezone.utc).isoformat(),
        "sealed_ground_truth_batch3_existed_at_lock": False,
        "batch1_lock_verified": b1_ok,
        "batch2_lock_verified": b2_ok,
        "predictions": {},
        "blind_inputs_base": {},
        "blind_inputs_profile": {},
    }

    for key, p in PRED_FILES:
        audit_prediction_tables(key, p)
        manifest["predictions"][key] = {
            "path": p,
            "bytes": os.path.getsize(p),
            "sha256": sha256_file(p),
        }

    for cid in BATCH3_CASES:
        for branch_key, folder_name in [("blind_inputs_base", "blind_inputs_base"), ("blind_inputs_profile", "blind_inputs_profile")]:
            d = os.path.join(CASES_DIR, cid, folder_name)
            manifest[branch_key][cid] = {}
            for fn in sorted(os.listdir(d)):
                fp = os.path.join(d, fn)
                manifest[branch_key][cid][fn] = {
                    "bytes": os.path.getsize(fp),
                    "sha256": sha256_file(fp),
                }

    with open(OUT_MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"\nSEALED CRYPTOGRAPHIC LOCK SUCCESSFULLY: {OUT_MANIFEST}")


if __name__ == "__main__":
    main()
