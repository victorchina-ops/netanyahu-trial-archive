import json, os, sys

out_dir = r'C:\Users\User\.gemini\antigravity\brain\f3eda5c4-c02e-4225-9b5e-7deec830f8d5\browser_sandbox\outputs'
dl_dir = r'C:\Users\User\.gemini\antigravity\brain\e1382518-8e30-44fa-a5d7-17bba1e5c6c5\browser_sandbox\downloads'
steps = [int(x) for x in sys.argv[1:]]
for sn in steps:
    fp = os.path.join(out_dir, f'step_{sn}.json')
    if not os.path.exists(fp):
        continue
    with open(fp, encoding='utf-8') as f:
        d = json.load(f)
    res = (d.get('value') or {}).get('results') or []
    print(f'=== step_{sn}: count={len(res)} ===')
    for r in res:
        sp = r.get('savedPath') or ''
        ex = os.path.exists(sp) if sp else False
        mid = r.get('id')
        sugg = r.get('suggestedFilename')
        orig = r.get('originalName')
        base = os.path.basename(sp)
        print(f'  id={mid} | orig={orig} | sugg={sugg} | base={base} | exists={ex}')

print('\n=== Telegram-named files currently in downloads/ ===')
for fn in sorted(os.listdir(dl_dir)):
    if not fn.startswith('20-01-67104'):
        print(' ', fn, os.path.getsize(os.path.join(dl_dir, fn)))
