import json
import re

with open(r'd:\netanyahu_trails\catalog\telegram_candidates.json', encoding='utf-8') as f:
    tg = json.load(f)
with open(r'd:\netanyahu_trails\catalog\telegram_files.json', encoding='utf-8') as f:
    all_tg = json.load(f)
with open(r'd:\netanyahu_trails\catalog\site_b_docket.json', encoding='utf-8') as f:
    sb = json.load(f)

# Add 3 ambiguous NetHaMishpat UUIDs
extra_ids = {'7505', '1820', '1313'}
tg_ids = {str(x.get('id')) for x in tg if x.get('id')}
for x in all_tg:
    if str(x.get('id')) in extra_ids and str(x.get('id')) not in tg_ids:
        tg.append(x)

# Parse size in MB from meta
def parse_mb(meta):
    m = re.search(r'([\d.]+)\s*(KB|MB|GB)', meta or '', re.I)
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = m.group(2).upper()
    if unit == 'KB':
        return val / 1024.0
    if unit == 'GB':
        return val * 1024.0
    return val

# Extract hearing dates from Telegram filenames
tg_dates = set()
tg_large = []
for x in tg:
    mb = parse_mb(x.get('meta'))
    x['size_mb'] = round(mb, 2)
    if mb >= 15.0:
        tg_large.append((x.get('id'), x.get('name'), mb))
    m = re.search(r'(\d{1,2})[._-](\d{1,2})[._-](\d{2,4})', x.get('name', ''))
    if m and ('מולים' in x.get('name','') or 'מו"לים' in x.get('name','') or re.match(r'^\d', x.get('name',''))):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        tg_dates.add(f'{d:02d}/{mo:02d}/{y:04d}')

print('Telegram unique parsed hearing dates:', len(tg_dates))
print('Telegram large files (>=15 MB):', tg_large)

# Exclude giant FOIA diaries (2736=386MB, 1794=יומן נתניהו) from fast batch unless needed
already_tg = {'8671','8670','8667','8660','8648','8636','8624','8623','8616','8582','8581','8573','8572','8187','6158','2417','2736'}
tg_todo = [x for x in tg if str(x.get('id')) not in already_tg]
tg_below = sorted([x for x in tg_todo if x.get('id') and int(x['id']) < 2417], key=lambda z: int(z['id']), reverse=True)
tg_above = sorted([x for x in tg_todo if x.get('id') and int(x['id']) > 2417], key=lambda z: int(z['id']), reverse=True)
tg_noid = [x for x in tg_todo if not x.get('id')]

print(f'TG todo: total={len(tg_todo)} | below_2417={len(tg_below)} | above_2417={len(tg_above)} | no_id={len(tg_noid)}')

# Site B queue analysis
already_sb_ugc = {'951','960','927','885','1028','1030','1036','1103','1120','1147','5402','5403','5407','5410','5418','5419','5421'}
already_sb_dec = {'1','465','527','664','708','998'}

decs = [d for d in sb['documents']['decisions'] if d.get('available') and str(d['number']) not in already_sb_dec]
decs_ge2 = [d for d in decs if (d.get('pages') or 0) >= 2]
decs_1p = [d for d in decs if (d.get('pages') or 0) == 1]
# Filter 1p decisions with substantive titles (beyond generic scheduling)
decs_1p_named = [d for d in decs_1p if d.get('title', '').strip() != 'החלטה  שניתנה ע"י  רבקה פרידמן-פלדמן' and 'הוצאות לעדים' not in d.get('title', '') and 'ביטול ישיבה' not in d.get('title', '') and 'קביעת מועד' not in d.get('title', '')]

ugc_avail = [u for u in sb['ugc'] if u.get('available') and str(u['ugcdocid']) not in already_sb_ugc]
# Categorize ugc_avail
ugc_pleadings_sc = []
ugc_small_orders = []
ugc_2022_2026_non_transcript = [] # < 25 pages (motions, responses, SC decisions, short protocols)
ugc_2022_2026_large = []          # >= 25 pages (mostly transcripts already in TG, or major briefs)
ugc_2019_2021_other = []

for u in ugc_avail:
    up = u.get('uploaded') or ''
    yr = int(up.split('/')[-1]) if '/' in up else 0
    p = u.get('pages') or 0
    t = u.get('title', '')
    if t in ('אישור פקס', 'ייפוי כוח'):
        continue
    if t in ('כתב אישום', 'כתב אישום מתוקן', 'כתב חשדות', 'בקשה לביטול כתב אישום', 'החלטה/פס"ד של העליון', 'תגובה/תשובה', 'תשובה לבקשה', 'בקשת הבהרה', 'בקשה בתיק', 'בקשה', 'בקשת', 'מוצג', 'אחר (מהאתר)'):
        if yr <= 2021 or p < 25:
            ugc_pleadings_sc.append(u)
            continue
    if yr <= 2021:
        ugc_2019_2021_other.append(u)
    else:
        if p >= 25:
            ugc_2022_2026_large.append(u)
        elif p >= 2:
            ugc_2022_2026_non_transcript.append(u)
        else:
            ugc_small_orders.append(u)

print(f'\nSite B remaining:')
print(f'  Decisions >= 2p: {len(decs_ge2)}')
print(f'  Decisions 1p named/substantive: {len(decs_1p_named)} (generic 1p: {len(decs_1p) - len(decs_1p_named)})')
print(f'  UGC 2019-2021 pleadings/SC/motions: {len(ugc_pleadings_sc)}')
print(f'  UGC 2019-2021 other (protocols/docs): {len(ugc_2019_2021_other)} (>=25p: {sum(1 for x in ugc_2019_2021_other if (x.get("pages") or 0)>=25)})')
print(f'  UGC 2022-2026 non-transcripts (2-24p filings/motions/decisions): {len(ugc_2022_2026_non_transcript)}')
print(f'  UGC 2022-2026 large (>=25p, likely transcripts): {len(ugc_2022_2026_large)}')
print(f'  UGC 2022-2026 1p items: {len(ugc_small_orders)}')

queues = {
    'tg_below_2417': tg_below,
    'tg_above_2417': tg_above,
    'tg_noid': tg_noid,
    'sb_decs_ge2': [d['number'] for d in decs_ge2],
    'sb_decs_1p_named': [d['number'] for d in decs_1p_named],
    'sb_ugc_pleadings_sc': [u['ugcdocid'] for u in ugc_pleadings_sc],
    'sb_ugc_2019_2021_other': [u['ugcdocid'] for u in ugc_2019_2021_other],
    'sb_ugc_2022_2026_2_24p': [u['ugcdocid'] for u in ugc_2022_2026_non_transcript],
    'sb_ugc_2022_2026_ge25p': [u['ugcdocid'] for u in ugc_2022_2026_large],
}
with open(r'd:\netanyahu_trails\catalog\download_queues.json', 'w', encoding='utf-8') as f:
    json.dump(queues, f, ensure_ascii=False, indent=2)
