import json
import requests
from collections import Counter

url = 'https://xn----8hcdjg1aqa6a1cp.xn--9dbq2a/%D7%9E%D7%AA%D7%B4%D7%99/%D7%AA%D7%99%D7%A7/67104-01-20'
r = requests.get(url, timeout=30)
print('Status:', r.status_code, 'Bytes:', len(r.content))
if r.status_code != 200:
    raise SystemExit(1)

with open(r'd:\netanyahu_trails\catalog\site_b_docket.json', 'wb') as f:
    f.write(r.content)

data = r.json()
print('Top keys:', list(data.keys()))
print('Timestamps:', data.get('timestamps'))
docs = data.get('documents', {})
for k, v in docs.items():
    if isinstance(v, list):
        avail = sum(1 for x in v if x.get('available'))
        pages_sum = sum((x.get('pages') or 0) for x in v if x.get('available'))
        print(f'documents.{k}: total={len(v)}, available={avail}, avail_pages={pages_sum}')

ugc = data.get('ugc', [])
avail_ugc = [x for x in ugc if x.get('available')]
censored_ugc = [x for x in ugc if x.get('censored')]
print(f'ugc: total={len(ugc)}, available={len(avail_ugc)}, censored={len(censored_ugc)}, avail_pages={sum((x.get("pages") or 0) for x in avail_ugc)}')

dec_avail = [x for x in docs.get('decisions', []) if x.get('available')]
dec_pages = Counter()
for x in dec_avail:
    p = x.get('pages') or 0
    if p >= 10:
        dec_pages['>=10p'] += 1
    elif p >= 4:
        dec_pages['4-9p'] += 1
    else:
        dec_pages['1-3p'] += 1
print('Decisions page distribution:', dict(dec_pages))

ugc_pages = Counter()
for x in avail_ugc:
    p = x.get('pages') or 0
    if p >= 30:
        ugc_pages['>=30p'] += 1
    elif p >= 10:
        ugc_pages['10-29p'] += 1
    elif p >= 4:
        ugc_pages['4-9p'] += 1
    else:
        ugc_pages['1-3p'] += 1
print('UGC page distribution:', dict(ugc_pages))

ugc_by_year = Counter((x.get('uploaded') or '')[:4] for x in avail_ugc)
print('Available UGC by year:', sorted(ugc_by_year.items()))
ugc_ge10_by_year = Counter((x.get('uploaded') or '')[:4] for x in avail_ugc if (x.get('pages') or 0) >= 10)
print('Available UGC >=10p by year:', sorted(ugc_ge10_by_year.items()))
