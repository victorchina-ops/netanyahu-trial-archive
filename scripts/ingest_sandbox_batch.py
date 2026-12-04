import json
import os
import re
import shutil
import sys

def sanitize(name):
    return re.sub(r'[<>:"/\\|?*]', '_', name)

def ingest_tg(step_numbers):
    out_dir = r'C:\Users\User\.gemini\antigravity\brain\f3eda5c4-c02e-4225-9b5e-7deec830f8d5\browser_sandbox\outputs'
    dst_dir = r'd:\netanyahu_trails\staging_telegram'
    manifest_path = r'd:\netanyahu_trails\catalog\staging_tg_manifest.json'
    manifest = {}
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding='utf-8') as f:
            manifest = json.load(f)

    moved = 0
    missing = 0
    for sn in step_numbers:
        fp = os.path.join(out_dir, f'step_{sn}.json')
        if not os.path.exists(fp):
            print(f'WARN: {fp} not found')
            continue
        with open(fp, encoding='utf-8') as f:
            d = json.load(f)
        val = d.get('value') or {}
        results = val.get('results') or []
        for r in results:
            mid = str(r.get('id') or 'noid')
            sp = r.get('savedPath')
            sugg = r.get('suggestedFilename') or r.get('originalName') or os.path.basename(sp or '')
            if sp and os.path.exists(sp):
                base = os.path.basename(sp)
                if not base.lower().endswith('.pdf'):
                    base += '.pdf'
                dst_name = f'tg_{mid}_{base}'
                dst = os.path.join(dst_dir, dst_name)
                shutil.move(sp, dst)
                manifest[mid] = {
                    'id': mid,
                    'originalName': r.get('originalName') or sugg,
                    'suggestedFilename': sugg,
                    'stagedPath': dst,
                    'size': os.path.getsize(dst),
                    'step': sn
                }
                moved += 1
            else:
                print(f'MISSING savedPath for id={mid}: {sp}')
                missing += 1

    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f'TG ingested: moved={moved}, missing={missing}, total_in_manifest={len(manifest)}')

def ingest_sb(step_numbers):
    out_dir = r'C:\Users\User\.gemini\antigravity\brain\ea29ac5e-233b-45ec-a114-0b96367a8400\browser_sandbox\outputs'
    dst_dir = r'd:\netanyahu_trails\staging_site_b'
    manifest_path = r'd:\netanyahu_trails\catalog\staging_sb_manifest.json'
    manifest = {}
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding='utf-8') as f:
            manifest = json.load(f)

    moved = 0
    missing = 0
    for sn in step_numbers:
        fp = os.path.join(out_dir, f'step_{sn}.json')
        if not os.path.exists(fp):
            print(f'WARN: {fp} not found')
            continue
        with open(fp, encoding='utf-8') as f:
            d = json.load(f)
        val = d.get('value') or {}
        results = val.get('results') or []
        for r in results:
            doc_id = str(r.get('id') or r.get('id_or_num'))
            dtype = r.get('type') or ('decision' if 'החלטה' in (r.get('suggestedFilename') or '') else 'ugc')
            prefix = 'dec' if dtype.startswith('dec') else ('verdict' if dtype.startswith('ver') else 'ugc')
            key = f'{prefix}_{doc_id}'
            sp = r.get('savedPath')
            if sp and os.path.exists(sp):
                dst = os.path.join(dst_dir, f'{key}.pdf')
                shutil.move(sp, dst)
                manifest[key] = {
                    'key': key,
                    'id': doc_id,
                    'type': dtype,
                    'suggestedFilename': r.get('suggestedFilename'),
                    'stagedPath': dst,
                    'size': os.path.getsize(dst),
                    'step': sn
                }
                moved += 1
            else:
                print(f'MISSING savedPath for {key}: {sp}')
                missing += 1

    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f'SB ingested: moved={moved}, missing={missing}, total_in_manifest={len(manifest)}')

if __name__ == '__main__':
    mode = sys.argv[1]
    steps = [int(x) for x in sys.argv[2:]]
    if mode == 'tg':
        ingest_tg(steps)
    elif mode == 'sb':
        ingest_sb(steps)
