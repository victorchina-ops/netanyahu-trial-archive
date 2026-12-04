import json, os, re, shutil, fitz
from PIL import Image, ImageDraw

cat = json.load(open(r'd:\netanyahu_trails\catalog\catalog_raw.json', encoding='utf-8'))

# 1. Check >2417 TG text docs for strict case markers
late_tg_non = []
for d in cat:
    if '__tg_' in d['doc_id']:
        oid = d['doc_id'].split('__tg_')[-1]
        if oid.isdigit() and int(oid) > 2417 and d['extraction_method'] == 'pymupdf_text':
            doc = fitz.open(d['pdf_path'])
            txt = '\n'.join(doc[i].get_text('text') for i in range(min(3, len(doc))))
            doc.close()
            if not re.search(r'67104-01-20|8489-05-26|68293-06-21|פרידמן.{0,5}פלדמן|נתניהו', txt):
                late_tg_non.append((d['doc_id'], d['pages'], d['title_he']))
print('Late TG text docs (>2417) WITHOUT strict markers:', len(late_tg_non), late_tg_non)

# 2. Quarantine tg_1794 (FOIA diary יומן-נתניהו)
needs = json.load(open(r'd:\netanyahu_trails\catalog\needs_ocr.json', encoding='utf-8'))
rej = json.load(open(r'd:\netanyahu_trails\catalog\rejected_files.json', encoding='utf-8'))
triage_dir = r'C:\Users\User\.gemini\antigravity\brain\e1382518-8e30-44fa-a5d7-17bba1e5c6c5\scratch\tg_ocr_triage'
os.makedirs(triage_dir, exist_ok=True)

tg_ocr = [x for x in needs if '__tg_' in x['doc_id'] and x['doc_id'] != '0000-00-00__proto_verb__tg_1794']
print('Remaining TG OCR docs to triage visually (page 1):', len(tg_ocr))

# Build 3x3 contact sheets (800x1100 per tile -> 2400x3300 readable sheets)
sheets = []
for i in range(0, len(tg_ocr), 9):
    group = tg_ocr[i:i+9]
    canvas = Image.new('RGB', (2400, 3300), 'white')
    draw = ImageDraw.Draw(canvas)
    for idx, item in enumerate(group):
        col, row = idx % 3, idx // 3
        x0, y0 = col * 800, row * 1100
        doc = fitz.open(item['pdf_path'])
        pix = doc[0].get_pixmap(dpi=100)
        img = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
        img.thumbnail((780, 1020))
        canvas.paste(img, (x0 + 10, y0 + 50))
        doc.close()
        label = f"{item['doc_id'].split('__tg_')[-1]} ({item['pages']}p)"
        draw.rectangle([x0+10, y0+5, x0+380, y0+42], fill='black')
        draw.text((x0+18, y0+15), label, fill='yellow')
    sp = os.path.join(triage_dir, f'sheet_{i//9 + 1}.png')
    canvas.save(sp, optimize=True)
    sheets.append(sp)
print('Saved triage sheets:', sheets)
