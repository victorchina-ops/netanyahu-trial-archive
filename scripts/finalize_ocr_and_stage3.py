"""Save the 6 directly-read OCR chunks, reassemble all 133 OCR docs cleanly, and build catalog + reading batches."""

import glob
import json
import os
import subprocess
import sys

ROOT = r"d:\netanyahu_trails"
CATALOG_DIR = os.path.join(ROOT, "catalog")
SCRATCH_RES = r"C:\Users\User\.gemini\antigravity\brain\e1382518-8e30-44fa-a5d7-17bba1e5c6c5\scratch\scanned_chunks\results"
MANIFEST_PATH = os.path.join(CATALOG_DIR, "scanned_chunks_manifest.json")
NEEDS_OCR_PATH = os.path.join(CATALOG_DIR, "needs_ocr.json")
CATALOG_RAW_PATH = os.path.join(CATALOG_DIR, "catalog_raw.json")

EXTRA_CHUNKS = [
    {
        "chunk_id": "2020-09-15__plead__sb_ugc_596__p0031_0035_s",
        "is_official_netanyahu_trial_or_related": True,
        "document_type_he": "נספחי האזנת סתר ונתוני תקשורת + אינדקס צווים (תיק 1000 / 276069/2016)",
        "detected_date": "2017-03-08",
        "pages": [
            {"pdf_page": 31, "proto_page": "?", "text": "סודי ביותר - צו לפי סעיף 6/7(א) לחוק האזנת סתר (17-03-11885), נתן אשל ת\"ז 007674997, קו 03-6917414. הערה בכתב יד מיום 3.3.17 וחתימת סגנית נשיאת ביהמ\"ש המחוזי מרכז לוד מיום 8.3.2017 המאשרת נתוני תקשורת להשלמת תשתית חקירתית."},
            {"pdf_page": 32, "proto_page": "?", "text": "תיק 21092-02-17 | בית משפט שלום ראשון לציון | תיק משטרה 825992/2016 | צו פנימי 167744 | 08/02/2017: בקשה לצו לקבלת נתוני תקשורת (מבקשת רס\"ב עילם מיכל ורפ\"ק ליאת שניידר, יאח\"ה) בעבירת שוחד לגבי קו 972506205390 בתקופה 01/01/2017–08/02/2017."},
            {"pdf_page": 33, "proto_page": "?", "text": "תיק 21092-02-17: החלטת השופטת עינת רון (שלום ראשל\"צ) מיום 9/2/2017 לאחר הופעת רפ\"ק דני יופה, להתיר קבלת נתוני שיחות יוצאות/נכנסות למספר 972506205390."},
            {"pdf_page": 34, "proto_page": "?", "text": "תיק 21092-02-17 עמ' 2 מתוך 2: נספח - נימוקי ביהמ\"ש לצו נתוני תקשורת (\"על בסיס חומר שסווג סודי, נשמר בכספת ביהמ\"ש\", חתימת השופטת עינת רון)."},
            {"pdf_page": 35, "proto_page": "?", "text": "נספח א' לתעודת חיסיון - חקירה 276069/2016 (תיק 1000): טבלת מספור צווי האזנת סתר ונתוני תקשורת שורות 1–8 (2015–02/2017, מס' 17-0053-003, 17-0086-645, 17-0079-155, 17-0079-189, 17-0079-217, 15-0539-537, 17-0043-564, 16-0563-351) בקשר לפניות בלשכת רוה\"מ, בירורים בנושא מילצ'ן ופאקר ונושאי פרשת 1000."},
        ],
    },
    {
        "chunk_id": "2020-10-25__plead__sb_ugc_637__p0001_0005_s",
        "is_official_netanyahu_trial_or_related": True,
        "document_type_he": "תשובת המאשימה לבקשות הנאשמים בהתאם לסעיף 74 לחסד\"פ",
        "detected_date": "2020-11-15",
        "pages": [
            {"pdf_page": 1, "proto_page": "1", "text": "ת\"פ 67104-01-20 (קבוע ליום 15.11.2020) בפני כב' השופטים פרידמן-פלדמן, בר-עם ושחם. תשובת המאשימה לבקשות הנאשמים בהתאם לסעיף 74 לחסד\"פ: פסקת פתיחה המפרטת את המאמץ להעביר למלוא עיון הנאשמים את חומר החקירה הרב שנסרק והונגש."},
            {"pdf_page": 2, "proto_page": "2", "text": "המאשימה טוענת כי חלק ניכר מהבקשות חורג מגדר 'חומר חקירה', מנסה להקדים 'טענות קדמוניות' (ענייני פגמים בחקירה שמקומן בהליך העיקרי או בטענות מקדמיות), ודוחה בתוקף טענות להסתרה."},
            {"pdf_page": 3, "proto_page": "3", "text": "תוכן עניינים (פרקים א'–יב', עמ' 5–44): זכות העיון בחומר חקירה והיקפה, האיזון בין הליך סעיף 74 לבין ההליך העיקרי והגנה מן הצדק, תרשומת פנימית, הנחיות חקירה, קלסרי השופטים, חומרים דיגיטליים, מו\"מ להסכם עד מדינה. פרשת 4000 (עמ' 45–72): מגעים עם עדים, תמליל מתוקן, עדי מדינה, אילן ישועה, תרגילי חקירה, ריכוז תלונות, קלסר השלמות חקירה. פרשת 2000 (עמ' 73–85)."},
            {"pdf_page": 4, "proto_page": "4", "text": "המשך תוכן עניינים: פרשת 2000 (ארי הרו — צווים מ-2015–2016, דוחות פעולה, קלסר תר-21, פרשת '3H גלובלי', טיוטות הסכם עד מדינה עם הרו, אישורי יועמ\"ש לפתיחת חקירה ב-1000 ו-2000, שלדון ומרים אדלסון). פרשת 1000 (עמ' 85–89: 'טובות הנאה' ממילצ'ן ופאקר, עוזי ארד, ניר חפץ, חוות דעת מלמ\"ב, 'גרסת היועמ\"ש' מ-19.1.2019). חומרים לכלל האישומים (עמ' 90–92: אישור לפתוח בחקירה/אישום נגד רוה\"מ, שיקולים זרים)."},
            {"pdf_page": 5, "proto_page": "5", "text": "פרק א': על זכות העיון בחומר חקירה — מבט כללי ומשווה. השוואה לדין האנגלי (Criminal Procedure and Investigations Act 1996, Archbold 2014 p. 1469) ומבחני הגילוי בשלבים."},
        ],
    },
    {
        "chunk_id": "2020-10-25__plead__sb_ugc_637__p0016_0020_s",
        "is_official_netanyahu_trial_or_related": True,
        "document_type_he": "תשובת המאשימה לפי סעיף 74 (עמ' 16–20: הגנה מן הצדק ותרשומת פנימית)",
        "detected_date": "2020-11-15",
        "pages": [
            {"pdf_page": 16, "proto_page": "16", "text": "סעיפים 31–35: המאשימה טוענת לפי הלכת וייס (פסקה 29) שאין להקדים את הדיון בטענת הגנה מן הצדק לשלב הגילוי לפי סעיף 74; אכיפה בררנית (וייס, נוה וקשקוש) והימנעות מ'מסע דיג' לגילוי חומר שלטענת ההגנה יסייע לביסוס מחדלי חקירה."},
            {"pdf_page": 17, "proto_page": "17", "text": "פרק ה' — על 'תרשומת פנימית' (סעיפים 36–39): ציטוט בש\"פ 6507/09 קצב (פסקה 14) על זהירות כפולה ומכופלת בסיווג מסמך כתרשומת פנימית; ההבחנה הדיכוטומית בין חומר גלם לעיבוד/ניתוח; בש\"פ 7008/97 הורוביץ (סיכום חקירה כתרשומת פנימית שאין בה תוספת ראייתית)."},
            {"pdf_page": 18, "proto_page": "18", "text": "סעיפים 40–41: בש\"פ 10787/06 אבו-שחאדה (יומן ראש צוות חקירה — פיצול בין תיעוד פעולות חקירה שלגביהן אין תיעוד אחר לבין עיבוד והערכה) ועניין אל-עילווי (הנחיות פרקליטות למשטרה והמלצות משטרה — פנימיות הן)."},
            {"pdf_page": 19, "proto_page": "19", "text": "סעיפים 42–44 וההערה: חומר גלם מול עיבודו/תכנונו. 'תרשומת פנימית' אינה מילה ריקה אלא חריג שנועד לאפשר לרשויות למלא תפקידן. ביקורת על קו טענות נאשמים 1 ו-2-3. הערה 1 משווה שימוש במונח רלוונטיות בפרשת הורוביץ מול אל-עילווי."},
            {"pdf_page": 20, "proto_page": "20", "text": "סעיפים 45–47: שמונה קטגוריות מובהקות של תרשומת פנימית (סיכום חקירה, תכנונים, בקשת השלמות, אישורי פעולות חקירה, המלצות, תכתובות משטרה, דו\"ח סודי לשופט מעצרים, בקשות עזרה משפטית) והמבחן המצטבר: (א) תרשומת בין רשויות/פנים-רשותית, (ב) ללא תוספת עובדתית לחומר הגלם."},
        ],
    },
    {
        "chunk_id": "2020-12-29__plead__sb_ugc_898__p0056_0060_s",
        "is_official_netanyahu_trial_or_related": True,
        "document_type_he": "אינדקס/רשימת חומרי חקירה תיק 4000 (עמ' 24–28)",
        "detected_date": "2017-11-05",
        "pages": [
            {"pdf_page": 56, "proto_page": "24", "text": "רשימת חומר חקירה עמ' 24 (שורות 82–91, תאריך 05/11/2017, תיק 20/06/2017): תיעוד חקירות והודעות של שאול אלוביץ', זאב רובינשטיין, אילן ישועה ואור אלוביץ' (הוצא זמני לייעול)."},
            {"pdf_page": 57, "proto_page": "25", "text": "עמ' 25 (שורות 92–414, 05/11/2017): המשך דוחות פעולה ותמלילי חקירות אור אלוביץ', אילן ישועה, שאול אלוביץ', עמיקם שורר ותעודות משלוח."},
            {"pdf_page": 58, "proto_page": "26", "text": "עמ' 26 (שורות 316–466, תאריכים 03–18/12/2017): תכתובות ווטסאפ והתכתבויות יס-בזק של ישועה, חפץ ופילבר מתקופת 2014–2015 ומזכרי בדיקה 23.03.2017."},
            {"pdf_page": 59, "proto_page": "27", "text": "עמ' 27 (שורות 464–334, 20–27/12/2017): דוחות פעולה, צילום מסמכי רון אילון, פירוט שיחות SMS ומעבר על תכתובות מיילים מימים 21–29.06.2015 עם ישועה ואلוביץ'."},
            {"pdf_page": 60, "proto_page": "28", "text": "עמ' 28 (שורות 382–452, 27–31/12/2017): תכתובות מיילים של ישועה, אילון ואלוביץ' מיולי–יוני 2015 ותכתובות מייל נוספות מ-2015."},
        ],
    },
    {
        "chunk_id": "2020-12-29__plead__sb_ugc_898__p0071_0075_s",
        "is_official_netanyahu_trial_or_related": True,
        "document_type_he": "אינדקס/רשימת חומרי חקירה תיק 4000 (עמ' 39–43)",
        "detected_date": "2018-01-22",
        "pages": [
            {"pdf_page": 71, "proto_page": "39", "text": "עמ' 39 (שורות 25–33, 22–23/01/2018): צווי נתוני תקשורת SMS, התכתבויות ווטסאפ (חפץ, ישועה, איריס אלוביץ', אלי כמירי), ודוחות ציר זמן מ-25.12.2014."},
            {"pdf_page": 72, "proto_page": "40", "text": "עמ' 40 (שורות 137–2, 23–25/01/2018): צילום מסמכים ממזכירות הממשלה/חברה, תכתובות יועץ משפטי במשרד התקשורת מיוני 2015, התכתבויות פילבר 2014–2015."},
            {"pdf_page": 73, "proto_page": "41", "text": "עמ' 41 (שורות 3–8, 25–28/01/2018): תכתובות מיילים בין ישועה, אלוביץ' ורובינשטיין (יולי 2014 – אפריל/מאי 2015) והודעות ווטסאפ אלי כמירי ואילן ישועה."},
            {"pdf_page": 74, "proto_page": "42", "text": "עמ' 42 (שורות 9–363, 28/01/2018): תכתובות ווטסאפ ישועה עם חפץ וסטלה הנדלר, רשימת הודעות SMS ותכתובות מייל מרץ 2015."},
            {"pdf_page": 75, "proto_page": "43", "text": "עמ' 43 (שורות 366–264, 28–29/01/2018): תכתובות מיילים 24–25.03.2015 וריכוז תכתובות SMS — אור ושאול אלוביץ' (29/06/2017)."},
        ],
    },
    {
        "chunk_id": "2020-12-29__plead__sb_ugc_898__p0076_0080_s",
        "is_official_netanyahu_trial_or_related": True,
        "document_type_he": "אינדקס/רשימת חומרי חקירה תיק 4000 (עמ' 44–48)",
        "detected_date": "2018-01-29",
        "pages": [
            {"pdf_page": 76, "proto_page": "44", "text": "עמ' 44 (שורות 265–274, 29/01/2018): התכתבויות SMS אור ושאול אלוביץ', חוזה 2014, והתכתבויות בנייד בקבוצת ישועה/פיליפס/אילן/אורנה/עמירם."},
            {"pdf_page": 77, "proto_page": "45", "text": "עמ' 45 (שורות 275–284, 29/01/2018): התכתבויות בקבוצות ישועה, אבירם אלעד, טלי בן עובדיה ודוחות מסכמים מנייד של ישועה ושאול אלוביץ'."},
            {"pdf_page": 78, "proto_page": "46", "text": "עמ' 46 (שורות 285–295, 29/01/2018): המשך תכתובות מייל ונייד בקבוצות עריכה בוואלה — שאול ואיריס אלוביץ' ואילן ישועה."},
            {"pdf_page": 79, "proto_page": "47", "text": "עמ' 47 (שורות 296–305, 29/01/2018): התכתבויות בנייד (ידיעות מ-19.03.2015, טלי בן עובדיה, אבי אלקלעי, וואלה ניוז — אור ושאול אלוביץ')."},
            {"pdf_page": 80, "proto_page": "48", "text": "עמ' 48 (שורות 456–421, 29–30/01/2018): דוחות פעולה ותמלולים: ספיר מזרחי-בזק, צילום מסך 17.09.12, 'walla group confidential information - 29.01.2018', צילום מסך אייפון ובדיקת דואר מתיק המזכיר."},
        ],
    },
]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    for obj in EXTRA_CHUNKS:
        cid = obj["chunk_id"]
        rp = os.path.join(SCRATCH_RES, f"{cid}.json")
        ep = rp + ".err"
        with open(rp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        if os.path.exists(ep):
            os.remove(ep)
    print(f"Saved {len(EXTRA_CHUNKS)} remaining chunks and removed .err markers.")

    # Assemble all 133 OCR docs
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        chunks = json.load(f)
    with open(NEEDS_OCR_PATH, encoding="utf-8") as f:
        docs = json.load(f)
    with open(CATALOG_RAW_PATH, encoding="utf-8") as f:
        raw_cat = json.load(f)
    cat_by_id = {x["doc_id"]: x for x in raw_cat}

    chunks_by_doc = {}
    for c in chunks:
        chunks_by_doc.setdefault(c["doc_id"], []).append(c)

    missing_pages_docs = []
    for d in docs:
        doc_id = d["doc_id"]
        doc_chunks = sorted(chunks_by_doc.get(doc_id, []), key=lambda x: x["page_start_1based"])
        lines_out = [
            f"=== DOC_ID: {doc_id} | DATE: {d['date']} | CATEGORY: {d['category']} | TITLE: {d['title_he']} | SOURCE: VISUAL_OCR ==="
        ]
        line_no = 1
        total_chars = 0
        seen_pages = set()
        pages_data = []
        for c in doc_chunks:
            rp = c["result_json_path"]
            if not os.path.exists(rp):
                continue
            with open(rp, encoding="utf-8") as f:
                res = json.load(f)
            for pg in res.get("pages", []):
                pnum = pg.get("pdf_page")
                if pnum not in seen_pages:
                    seen_pages.add(pnum)
                    pages_data.append(pg)
        if len(seen_pages) < d["pages"]:
            missing_pages_docs.append((doc_id, len(seen_pages), d["pages"]))
        pages_data.sort(key=lambda p: p.get("pdf_page") or 0)
        for pg in pages_data:
            pnum = pg.get("pdf_page", "?")
            proto_p = pg.get("proto_page", "?") or "?"
            lines_out.append(f"=== PDF_PAGE={pnum} PROTO_PAGE={proto_p} ===")
            for raw_ln in (pg.get("text") or "").splitlines():
                ln = raw_ln.strip()
                if ln:
                    lines_out.append(f"[L{line_no:04d}] {ln}")
                    line_no += 1
                    total_chars += len(ln)
        with open(d["txt_path"], "w", encoding="utf-8") as f:
            f.write("\n".join(lines_out) + "\n")
        if doc_id in cat_by_id:
            cat_by_id[doc_id]["extraction_method"] = "visual_llm_ocr"
            cat_by_id[doc_id]["total_chars"] = total_chars

    with open(CATALOG_RAW_PATH, "w", encoding="utf-8") as f:
        json.dump(raw_cat, f, ensure_ascii=False, indent=2)

    print(f"Reassembled 133 OCR documents. Docs with fewer pages than PDF total: {len(missing_pages_docs)} {missing_pages_docs[:5]}")

    # Run build_catalog_and_missing_report.py and prepare_reading_batches.py
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_catalog_and_missing_report.py")], check=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "prepare_reading_batches.py")], check=True)


if __name__ == "__main__":
    main()
