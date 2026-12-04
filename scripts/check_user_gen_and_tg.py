import glob
import json
import os
import re

with open(r'd:\netanyahu_trails\catalog\site_b_docket.json', encoding='utf-8') as f:
    sb = json.load(f)

ugc = sb['ugc']
print('Total ugc:', len(ugc))
print('is_user_generated=True count:', sum(1 for x in ugc if x.get('is_user_generated')))
for x in ugc:
    if x.get('is_user_generated'):
        print('  USER_GEN:', x['ugcdocid'], x['uploaded'], x['pages'], x['title'])

print('\n--- UGC items around Jan-Feb 2021 (for תשובה/מענה לכתב האישום) ---')
for x in ugc:
    up = x.get('uploaded') or ''
    if up.endswith('/01/2021') or up.endswith('/02/2021'):
        if (x.get('pages') or 0) >= 5:
            print(f"id={x['ugcdocid']} | avail={x['available']} | p={x['pages']} | up={up} | title={x['title']}")

print('\n--- Inspecting f3eda5c4 all step_*.json files ---')
tg_out_dir = r'C:\Users\User\.gemini\antigravity\brain\f3eda5c4-c02e-4225-9b5e-7deec830f8d5\browser_sandbox\outputs'
for fp in sorted(glob.glob(os.path.join(tg_out_dir, 'step_*.json')), key=lambda p: int(re.search(r'step_(\d+)', p).group(1))):
    with open(fp, encoding='utf-8') as f:
        d = json.load(f)
    val = d.get('value')
    if isinstance(val, dict):
        keys = list(val.keys())
        cnt = len(val.get('items', val.get('z_items', [])))
        first = val.get('first')
        last = val.get('lastReturned') or val.get('last')
        print(f"{os.path.basename(fp)}: keys={keys} count={cnt} first={first} last={last}")
