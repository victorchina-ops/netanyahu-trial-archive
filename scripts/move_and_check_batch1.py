import os
import shutil
import fitz
import requests

dl_dir = r'C:\Users\User\.gemini\antigravity\brain\e1382518-8e30-44fa-a5d7-17bba1e5c6c5\browser_sandbox\downloads'
sb_dir = r'd:\netanyahu_trails\staging_site_b'

# Mapping of exact downloaded filenames -> canonical filenames
rename_map = {
    '20-01-67104-_-_-951_1.pdf': 'ugc_951.pdf',
    '960_1.pdf': 'ugc_960.pdf',
    '20-01-67104-_-_-927_1.pdf': 'ugc_927.pdf',
    '885_1.pdf': 'ugc_885.pdf',
    '20-01-67104-_-_-1028-_.pdf': 'ugc_1028.pdf',
    '1030.pdf': 'ugc_1030.pdf',
    '20-01-67104-_-_-1036-_____-_-_.pdf': 'ugc_1036.pdf',
    '1103.pdf': 'ugc_1103.pdf',
    '1120.pdf': 'ugc_1120.pdf',
    '20-01-67104-_-_-1147-_.pdf': 'ugc_1147.pdf',
    '20-01-67104-_-_-5419-_.pdf': 'ugc_5419.pdf',
    '20-01-67104-_-_-5407-_.pdf': 'ugc_5407.pdf',
    '20-01-67104-_-_-5403-_.pdf': 'ugc_5403.pdf',
    '20-01-67104-_-_-5402-_.pdf': 'ugc_5402.pdf',
    '20-01-67104-_-527.pdf': 'dec_527.pdf',
    '20-01-67104-_-708.pdf': 'dec_708.pdf',
    '20-01-67104-_-1.pdf': 'dec_1.pdf',
    '20-01-67104-_-465.pdf': 'dec_465.pdf',
    '20-01-67104-_-664.pdf': 'dec_664.pdf',
}

# Also rename previous 6 samples in staging_site_b if present
prev_map = {
    '20-01-67104-_-998.pdf': 'dec_998.pdf',
    '20-01-67104-_-_-1.pdf': 'verdict_1.pdf',
    '20-01-67104-_-_-5410-_.pdf': 'ugc_5410.pdf',
    '20-01-67104-_-_-5418-_.pdf': 'ugc_5418.pdf',
    '20-01-67104-_-_-5421-_.pdf': 'ugc_5421.pdf',
}
for old, new in prev_map.items():
    p_old = os.path.join(sb_dir, old)
    p_new = os.path.join(sb_dir, new)
    if os.path.exists(p_old) and not os.path.exists(p_new):
        shutil.move(p_old, p_new)
# Remove duplicate 5418_1 if 5418 exists
dup = os.path.join(sb_dir, '20-01-67104-_-_-5418_1.pdf')
if os.path.exists(dup) and os.path.exists(os.path.join(sb_dir, 'ugc_5418.pdf')):
    os.remove(dup)

for src_name, dst_name in rename_map.items():
    src = os.path.join(dl_dir, src_name)
    dst = os.path.join(sb_dir, dst_name)
    if os.path.exists(src):
        shutil.move(src, dst)

leftovers = os.listdir(dl_dir)
print('Remaining in sandbox downloads:', leftovers)

print('\n=== Inspecting staging_site_b PDFs ===')
for fn in sorted(os.listdir(sb_dir)):
    if not fn.endswith('.pdf'):
        continue
    p = os.path.join(sb_dir, fn)
    doc = fitz.open(p)
    chars = sum(len(pg.get_text().strip()) for pg in doc)
    p0 = doc[0].get_text().replace('\n', ' ').strip()[:180]
    print(f'{fn:15s} | pages={len(doc):3d} | size={os.path.getsize(p):9d} | chars={chars:7d} | p0={p0}')

print('\n=== Single S3 bucket check ===')
for test_id in ['5419', '1029', '960']:
    url = f'https://tolaatmish.s3.eu-central-1.amazonaws.com/ugc/67104-01-20/{test_id}.pdf'
    r = requests.head(url, timeout=10)
    print(f'HEAD {test_id}.pdf -> status={r.status_code}, type={r.headers.get("Content-Type")}, len={r.headers.get("Content-Length")}')
