import datetime
import glob
import hashlib
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GROUND_TRUTH_DIR = os.path.join(BASE_DIR, "sealed_ground_truth")
SIM_DIR = os.path.join(BASE_DIR, "simulated_verdicts")
CASES_DIR = os.path.join(BASE_DIR, "cases")
LOCK1_PATH = os.path.join(BASE_DIR, "blind_lock_manifest.json")
LOCK2_PATH = os.path.join(BASE_DIR, "blind_lock_manifest_batch2.json")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def main():
    # 1. Assert Batch 1 manifest & SHA-256 hashes are completely untouched
    with open(LOCK1_PATH, "r", encoding="utf-8") as f:
        lock1 = json.load(f)
    for ck, info in lock1["predictions"].items():
        if sha256_file(info["path"]) != info["sha256"]:
            raise RuntimeError(f"BATCH 1 INTEGRITY VIOLATION on {ck} prediction!")

    # 2. Assert no Batch 2 ground-truth files exist prior to Batch 2 cryptographic seal
    gt_batch2 = glob.glob(os.path.join(GROUND_TRUTH_DIR, "case_[DEF]*"))
    if gt_batch2:
        raise RuntimeError(f"LOCK VIOLATION: Batch 2 ground truth already exists: {gt_batch2}")

    locked_at_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
    predictions = {}
    for ck in ("case_D", "case_E", "case_F"):
        p = os.path.join(SIM_DIR, f"{ck}_blind_prediction.md")
        if not os.path.exists(p):
            raise FileNotFoundError(f"Missing blind prediction: {p}")
        with open(p, "r", encoding="utf-8") as f:
            txt = f.read()
        if "\u2014" in txt:
            raise RuntimeError(f"Em-dash found in {p}")
        predictions[ck] = {
            "path": p,
            "bytes": os.path.getsize(p),
            "sha256": sha256_file(p),
        }

    blind_inputs = {}
    for ck in ("case_D", "case_E", "case_F"):
        bdir = os.path.join(CASES_DIR, ck, "blind_inputs")
        files_info = {}
        for fpath in sorted(glob.glob(os.path.join(bdir, "*"))):
            if os.path.isfile(fpath):
                with open(fpath, "r", encoding="utf-8") as f:
                    if "\u2014" in f.read():
                        raise RuntimeError(f"Em-dash found in {fpath}")
                files_info[os.path.basename(fpath)] = {
                    "bytes": os.path.getsize(fpath),
                    "sha256": sha256_file(fpath),
                }
        blind_inputs[ck] = files_info

    manifest = {
        "batch": 2,
        "locked_at_utc": locked_at_utc,
        "sealed_ground_truth_batch2_existed_at_lock": False,
        "batch1_lock_verified": True,
        "predictions": predictions,
        "blind_inputs": blind_inputs,
    }
    with open(LOCK2_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("CRYPTOGRAPHIC BATCH 2 LOCK SEALED AT:", locked_at_utc)
    for ck, info in predictions.items():
        print(f"  {ck}: {info['bytes']} bytes | sha256={info['sha256']}")
    print("Manifest written:", LOCK2_PATH)


if __name__ == "__main__":
    main()
