"""Idempotent uploader for all 6 GitHub Releases (784 official PDFs) using UTF-8 JSON and paginated asset checks."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"d:\netanyahu_trails")
MANIFEST_PATH = ROOT / "releases_staging" / "releases_manifest.json"
DEFAULT_REPO = "victorchina-ops/netanyahu-trial-archive"


def run_gh(args: list[str], input_bytes: bytes | None = None, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    proc = subprocess.run(
        ["gh", *args],
        input=input_bytes,
        capture_output=True,
        check=False,
    )
    if check and proc.returncode != 0:
        stdout = proc.stdout.decode("utf-8", errors="replace").strip()
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"gh {' '.join(args)} failed (exit {proc.returncode}): {stderr or stdout}")
    return proc


def ensure_release(repo: str, rel: dict, cutoff_date: str) -> int:
    tag = rel["tag"]
    probe = run_gh(["api", f"repos/{repo}/releases/tags/{tag}"], check=False)
    if probe.returncode == 0:
        data = json.loads(probe.stdout.decode("utf-8"))
        print(f"  Release exists: {tag} (id={data['id']})")
        return int(data["id"])

    payload = {
        "tag_name": tag,
        "name": rel["title_he"],
        "body": (
            f"קבצי PDF רשמיים בקטגוריית {rel['label_he']} מתוך תיק ת\"פ 67104-01-20 "
            f"(נכון ליום {cutoff_date}). סה\"כ {rel['file_count']} קבצים ({rel['total_mb']} MB). "
            f"הערה: ההליך המשפטי טרם הסתיים והמאגר מתבסס על החומרים הפומביים הזמינים עד למועד החתך."
        ),
        "draft": False,
        "prerelease": False,
    }
    created = run_gh(
        ["api", f"repos/{repo}/releases", "--method", "POST", "--input", "-"],
        input_bytes=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        check=True,
    )
    data = json.loads(created.stdout.decode("utf-8"))
    print(f"  Created release: {tag} (id={data['id']})")
    return int(data["id"])


def get_existing_assets(repo: str, release_id: int) -> dict[str, int]:
    proc = run_gh(
        [
            "api",
            "--paginate",
            "--jq",
            '.[] | "\\(.name)\\t\\(.size)"',
            f"repos/{repo}/releases/{release_id}/assets?per_page=100",
        ],
        check=True,
    )
    existing: dict[str, int] = {}
    for line in proc.stdout.decode("utf-8", errors="replace").splitlines():
        if "\t" not in line:
            continue
        name, size_str = line.split("\t", 1)
        try:
            existing[name.strip()] = int(size_str.strip())
        except ValueError:
            continue
    return existing


def upload_batch(repo: str, tag: str, batch: list[Path], max_retries: int) -> None:
    for attempt in range(1, max_retries + 1):
        proc = run_gh(
            ["release", "upload", tag, *[str(p) for p in batch], "--clobber", "--repo", repo],
            check=False,
        )
        if proc.returncode == 0:
            return
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        print(f"    Batch failed (attempt {attempt}/{max_retries}): {stderr}", file=sys.stderr)
        if attempt < max_retries:
            time.sleep(5)
    raise RuntimeError(f"Persistent upload failure for release {tag} (first file: {batch[0].name})")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Upload 784 official PDFs into 6 GitHub Releases.")
    parser.add_argument("--repo", default=DEFAULT_REPO, help="Target owner/repo")
    parser.add_argument("--batch-size", type=int, default=25, help="Files per gh release upload call")
    parser.add_argument("--retries", type=int, default=3, help="Max retries per batch")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    cutoff_date = manifest.get("cutoff_date", "2026-12-03")
    releases = manifest.get("releases", [])
    print(f"Uploading to {args.repo}: {len(releases)} releases, {manifest.get('total_files')} PDFs staged.")

    verified_counts: dict[str, int] = {}
    for rel in releases:
        tag = rel["tag"]
        tag_dir = ROOT / "releases_staging" / tag
        staged_pdfs = sorted(tag_dir.glob("*.pdf"))
        expected_count = int(rel["file_count"])
        if len(staged_pdfs) != expected_count:
            raise RuntimeError(f"{tag}: expected {expected_count} local PDFs, found {len(staged_pdfs)}")

        print(f"\n=== Release {tag} ({expected_count} files, {rel['total_mb']} MB) ===")
        rel_id = ensure_release(args.repo, rel, cutoff_date)
        existing = get_existing_assets(args.repo, rel_id)
        to_upload = [p for p in staged_pdfs if existing.get(p.name) != p.stat().st_size]
        print(f"  Already uploaded matching size: {len(staged_pdfs) - len(to_upload)}/{expected_count}; queued: {len(to_upload)}")

        for idx in range(0, len(to_upload), args.batch_size):
            batch = to_upload[idx : idx + args.batch_size]
            end_idx = min(idx + args.batch_size, len(to_upload))
            print(f"  Uploading batch {idx + 1}-{end_idx} of {len(to_upload)}...")
            upload_batch(args.repo, tag, batch, args.retries)

        final_assets = get_existing_assets(args.repo, rel_id)
        verified_counts[tag] = sum(1 for p in staged_pdfs if final_assets.get(p.name) == p.stat().st_size)
        print(f"  Verified on GitHub: {verified_counts[tag]}/{expected_count}")
        if verified_counts[tag] != expected_count:
            raise RuntimeError(f"Asset verification mismatch for {tag}: {verified_counts[tag]} != {expected_count}")

    total_uploaded = sum(verified_counts.values())
    print("\n=== ALL 6 RELEASES VERIFIED ===")
    for tag, count in verified_counts.items():
        print(f"  {tag}: {count}")
    print(f"TOTAL_RELEASE_ASSETS_VERIFIED={total_uploaded}")
    if total_uploaded != 784:
        raise SystemExit(f"Expected 784 total release assets, got {total_uploaded}")


if __name__ == "__main__":
    main()
