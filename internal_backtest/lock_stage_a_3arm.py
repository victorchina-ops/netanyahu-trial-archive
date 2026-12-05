import datetime
import hashlib
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CASES_DIR = ROOT / "cases"
SIM_DIR = ROOT / "simulated_verdicts"
LOCK_OUT = ROOT / "blind_lock_manifest_stage_a_3arm.json"

STAGE_A_INPUT_DIRS = [
    ("case_G", "doctrinal", CASES_DIR / "case_G" / "blind_inputs_doctrinal"),
    ("case_H", "doctrinal", CASES_DIR / "case_H" / "blind_inputs_doctrinal"),
    ("case_I", "doctrinal", CASES_DIR / "case_I" / "blind_inputs_doctrinal"),
    ("case_A", "doctrinal", CASES_DIR / "case_A" / "blind_inputs_doctrinal"),
    ("case_A", "stat", CASES_DIR / "case_A" / "blind_inputs_stat"),
    ("case_F", "doctrinal", CASES_DIR / "case_F" / "blind_inputs_doctrinal"),
    ("case_F", "stat", CASES_DIR / "case_F" / "blind_inputs_stat"),
    ("case_J", "base", CASES_DIR / "case_J" / "blind_inputs_base"),
    ("case_J", "doctrinal", CASES_DIR / "case_J" / "blind_inputs_doctrinal"),
    ("case_J", "stat", CASES_DIR / "case_J" / "blind_inputs_stat"),
]

STAGE_A_PRED_FILES = [
    ("case_G", "A2_doctrinal", SIM_DIR / "case_G_doctrinal_blind_prediction.md"),
    ("case_H", "A2_doctrinal", SIM_DIR / "case_H_doctrinal_blind_prediction.md"),
    ("case_I", "A2_doctrinal", SIM_DIR / "case_I_doctrinal_blind_prediction.md"),
    ("case_A", "A2_doctrinal", SIM_DIR / "case_A_doctrinal_blind_prediction.md"),
    ("case_A", "A2_stat", SIM_DIR / "case_A_stat_blind_prediction.md"),
    ("case_F", "A2_doctrinal", SIM_DIR / "case_F_doctrinal_blind_prediction.md"),
    ("case_F", "A2_stat", SIM_DIR / "case_F_stat_blind_prediction.md"),
    ("case_J", "A1_and_B", SIM_DIR / "case_J_base_blind_prediction.md"),
    ("case_J", "A2_doctrinal", SIM_DIR / "case_J_doctrinal_blind_prediction.md"),
    ("case_J", "A2_stat", SIM_DIR / "case_J_stat_blind_prediction.md"),
]

REQUIRED_MARKERS = {
    "case_G": ["G_Defendant1", "G_Defendant2", "G_Defendant3", "Case_G_Overall", "Case_G_Binary", "Case_G_ketev"],
    "case_H": ["H_Drugs_Core", "H_Sublease_Control_And_Circumstantial", "Case_H_Overall", "Case_H_Binary", "Case_H_ketev"],
    "case_I": ["I_Def1_RoadAuthority", "I_Def2_Police", "I_Def3_ElectricCorp", "I_Def4_5_PatrolContractor", "I_ContributoryNegligence", "Case_I_Overall", "Case_I_Binary"],
    "case_A": ["A_Count1_Green", "A_Count2_Gurevich", "Case_A_Overall", "Case_A_Binary", "Case_A_ketev"],
    "case_F": ["F_AggravatedInjury_380_382c", "F_SimpleSpousalAssault_379_382b", "F_BreachOrder_287b", "F_Obstruction_244", "Case_F_Overall", "Case_F_Binary", "Case_F_ketev"],
    "case_J": ["J_Threats_Attorney", "J_Threats_Brother", "J_BreachOrder_287", "Case_J_Overall", "Case_J_Binary", "Case_J_ketev"],
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_prior_manifests() -> dict:
    summary = {}
    for mf_name in [
        "blind_lock_manifest.json",
        "blind_lock_manifest_batch2.json",
        "blind_lock_manifest_batch3_pilot.json",
    ]:
        data = json.loads((ROOT / mf_name).read_text(encoding="utf-8"))
        verified = 0

        def walk(obj):
            nonlocal verified
            if isinstance(obj, dict):
                if "sha256" in obj:
                    rel = obj.get("path") or obj.get("rel_path") or obj.get("file")
                    if rel:
                        p = ROOT / rel if not os.path.isabs(rel) else Path(rel)
                        if not p.exists():
                            raise FileNotFoundError(f"Locked file missing ({mf_name}): {p}")
                        if sha256_file(p) != obj["sha256"]:
                            raise ValueError(f"Hash mismatch ({mf_name}): {rel}")
                        verified += 1
                for k, v in obj.items():
                    if isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v.lower()):
                        cand = ROOT / k
                        if cand.exists() and cand.is_file():
                            if sha256_file(cand) != v:
                                raise ValueError(f"Hash mismatch ({mf_name}): {k}")
                            verified += 1
                    walk(v)
            elif isinstance(obj, list):
                for item in obj:
                    walk(item)

        walk(data)
        summary[mf_name] = verified
    return summary


def audit_markdown_prediction(case_id: str, arm: str, path: Path) -> dict:
    txt = path.read_text(encoding="utf-8")
    if "\u2014" in txt:
        raise ValueError(f"Em-dash found in {path}")
    for marker in REQUIRED_MARKERS[case_id]:
        if marker not in txt:
            raise ValueError(f"Missing required schema marker '{marker}' in {path}")

    # Find Section 5
    sec5_idx = txt.find("## 5.")
    if sec5_idx < 0:
        sec5_idx = txt.find("## סעיף 5")
    if sec5_idx < 0:
        raise ValueError(f"Missing Section 5 in {path}")
    sec5 = txt[sec5_idx:]

    # Audit every markdown table row in Section 5 that ends with 100%
    audited_rows = 0
    for ln in sec5.splitlines():
        s = ln.strip()
        if not s.startswith("|") or s.startswith("| :") or s.startswith("|---"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not cells:
            continue
        # Only audit probability rows (rows ending in 100% or **100%** or `100%`)
        last_clean = re.sub(r"[*`]", "", cells[-1]).strip()
        if last_clean == "100%":
            probs = []
            start_idx = 0 if re.fullmatch(r"\d{1,3}%", re.sub(r"[*`\s]", "", cells[0])) else 1
            for c in cells[start_idx:-1]:
                clean_c = re.sub(r"[*`]", "", c).strip()
                m_list = re.findall(r"(?<![\d<>=/-])(\d{1,3})\s*%", clean_c)
                if len(m_list) == 1:
                    probs.append(int(m_list[0]))
            if len(probs) < 2:
                raise ValueError(f"Could not extract clean prob cells on 100% row in {path}: {s} -> {probs}")
            for p in probs:
                if not (1 <= p <= 99):
                    raise ValueError(f"Cromwell violation (p={p}) in {path}: {s}")
            if sum(probs) != 100:
                raise ValueError(f"Row sum {sum(probs)} != 100 in {path}: {s} -> {probs}")
            audited_rows += 1

    if audited_rows < 5:
        raise ValueError(f"Too few audited probability rows ({audited_rows}) in {path}")
    return {
        "path": str(path.relative_to(ROOT)).replace("\\", "/"),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "audited_prob_rows": audited_rows,
        "cromwell_1_to_99": True,
        "emdash_count": 0,
    }


def main() -> None:
    sealed_j = list((ROOT / "sealed_ground_truth").glob("case_J*"))
    if sealed_j:
        raise RuntimeError(f"CONTAMINATION STOP: sealed_ground_truth case_J already exists: {sealed_j}")

    prior_check = verify_prior_manifests()
    print("Verified prior lock manifests:", prior_check)

    locked_inputs = {}
    for case_id, arm, fld in STAGE_A_INPUT_DIRS:
        key = f"{case_id}_{arm}"
        files_meta = []
        for f in sorted(p for p in fld.iterdir() if p.is_file()):
            txt = f.read_text(encoding="utf-8")
            if "\u2014" in txt:
                raise ValueError(f"Em-dash found in input {f}")
            files_meta.append(
                {
                    "path": str(f.relative_to(ROOT)).replace("\\", "/"),
                    "sha256": sha256_file(f),
                    "bytes": f.stat().st_size,
                }
            )
        locked_inputs[key] = {"case": case_id, "arm": arm, "file_count": len(files_meta), "files": files_meta}

    locked_preds = {}
    for case_id, arm, pred_path in STAGE_A_PRED_FILES:
        key = f"{case_id}_{arm}"
        meta = audit_markdown_prediction(case_id, arm, pred_path)
        locked_preds[key] = {"case": case_id, "arm": arm, **meta}
        print(f"Audited OK: {meta['path']} | rows={meta['audited_prob_rows']} | sha256={meta['sha256'][:12]}...")

    manifest = {
        "schema_version": "stage_a_3arm_lock_v1",
        "locked_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sealed_ground_truth_case_J_existed_at_lock": False,
        "prior_manifests_verified": prior_check,
        "stage_a_inputs": locked_inputs,
        "stage_a_predictions": locked_preds,
    }
    raw_json = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    if "\u2014" in raw_json:
        raise ValueError("Em-dash in manifest JSON")
    LOCK_OUT.write_text(raw_json, encoding="utf-8")
    print(f"Wrote lock manifest: {LOCK_OUT} ({len(locked_inputs)} input dirs, {len(locked_preds)} predictions)")


if __name__ == "__main__":
    main()
