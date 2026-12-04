import json

with open(r'd:\netanyahu_trails\catalog\telegram_candidates.json', encoding='utf-8') as f:
    keep = json.load(f)

with open(r'd:\netanyahu_trails\catalog\telegram_files.json', encoding='utf-8') as f:
    all_tg = json.load(f)

# Add the 3 ambiguous NetHaMishpat UUID/named PDFs
extra_ids = {'7505', '1820', '1313'}
keep_ids = {str(x.get('id')) for x in keep if x.get('id')}
for x in all_tg:
    if str(x.get('id')) in extra_ids and str(x.get('id')) not in keep_ids:
        keep.append(x)

already = {'8671','8670','8667','8660','8648','8636','8624','8623','8616','8582','8581','8573','8572','8187','6158','2417'}

rem_with_id = [x for x in keep if x.get('id') and str(x['id']) not in already]
rem_with_id.sort(key=lambda x: int(x['id']), reverse=True)
rem_no_id = [x for x in keep if not x.get('id')]

below_2417 = [x for x in rem_with_id if int(x['id']) < 2417]
above_2417 = [x for x in rem_with_id if int(x['id']) > 2417]

print(f'Remaining with ID: {len(rem_with_id)} (above 2417: {len(above_2417)}, below 2417: {len(below_2417)})')
print(f'Remaining without ID (Feb-Jul 2026): {len(rem_no_id)}')

print('\n--- ALL items below 2417 (count:', len(below_2417), ') ---')
for x in below_2417:
    print(f"{x['id']}: {x['name']}")
