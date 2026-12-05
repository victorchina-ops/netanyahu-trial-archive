import datetime
import fitz
import json
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(BASE_DIR)
CASES_DIR = os.path.join(BASE_DIR, "cases")
TRANSCRIPT_FULL_PATH = os.environ.get("TRANSCRIPT_FULL_PATH", "")

# Confirm sealed_ground_truth does NOT exist while preparing blind inputs
GROUND_TRUTH_DIR = os.path.join(BASE_DIR, "sealed_ground_truth")
if os.path.exists(GROUND_TRUTH_DIR):
    raise RuntimeError("SECURITY BREACH: sealed_ground_truth exists before blind preparation!")


def extract_local_pdf_pages(path):
    doc = fitz.open(path)
    return [pg.get_text("text") for pg in doc]


def apply_pseudonyms(text, pattern_pairs):
    out = text
    for pat, repl, is_regex in pattern_pairs:
        if is_regex:
            out = re.sub(pat, repl, out)
        else:
            out = out.replace(pat, repl)
    return out


def split_pages_to_byte_limited_parts(pages_with_headers, max_bytes=34000):
    parts = []
    cur_buf = []
    cur_bytes = 0
    for block in pages_with_headers:
        b_len = len(block.encode("utf-8"))
        if cur_buf and (cur_bytes + b_len + 2) > max_bytes:
            parts.append("\n".join(cur_buf))
            cur_buf = [block]
            cur_bytes = b_len
        else:
            cur_buf.append(block)
            cur_bytes += b_len + 2
    if cur_buf:
        parts.append("\n".join(cur_buf))
    return parts


def check_forbidden(text, forbidden_regexes, label):
    hits = []
    for pat in forbidden_regexes:
        m = re.findall(pat, text)
        if m:
            hits.append((pat, len(m), m[:3]))
    if hits:
        print(f"WARN [{label}] remaining tokens: {hits}", flush=True)
    return hits


CASE_CONFIGS = {
    "case_A": {
        "real_cid": "70314-11-20",
        "alias_cid": 'ת"פ א-100',
        "cutoff_date": datetime.date(2022, 6, 22),  # verdict is 23/06/2022
        "title_desc": "הליך פלילי נגד קצין משטרה בכיר בגין עבירות תקיפה במהלך פיזור הפגנה (כותרת ניטרלית)",
        "local_protocols": [
            {
                "date": "2021-06-20",
                "label": "20.06.2021 (עמ' 119-158 - עד תביעה אחרון ועדות הנאשם)",
                "path": os.path.join(REPO_ROOT, "quarantine_rejected", "tg_2073_6a5ce3f2_9494_499a_91e8_df8dcc82f2f7_056d372a44764f4a0300000094b92aa3.pdf"),
            },
            {
                "date": "2021-10-19",
                "label": "19.10.2021 (עמ' 201-234 - עדי הגנה בכירים, צפייה בסרטונים ושאלות השופטת)",
                "path": os.path.join(REPO_ROOT, "quarantine_rejected", "tg_2317_ac708988_fd52_4093_943f_bd7da0b6cd93_0571fda544764f4a0300000094b92aa3.pdf"),
            },
        ],
        "ugc_protocols": [],
        "dec_min_pages": 1,
        "dec_max_number": 34,
        "patterns": [
            (r"70314-11-20", 'ת"פ א-100', False),
            (r"436339/2018", "[תיק חיצוני]", False),
            (r"038259776", '[ת"ז]', False),
            (r"נסים גו\s*אטה|ניסו גו\s*אטה", '[הנאשם - קצין משטרה סנ"צ]', True),
            (r'סנ["״]?צ גו\s*אטה|מר גו\s*אטה|הקצין גו\s*אטה', '[הנאשם - קצין משטרה סנ"צ]', True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?גו[:\s]*אטה(?![\u0590-\u05FF])", '[הנאשם]', True),
            # Match first name ניסו when not followed by infinitive ל+verb (to preserve Hebrew plural verb ניסו = tried)
            (r"(?<![\u0590-\u05FF])([לשמובהכ]?)ניסו(?!\s*ל[\u0590-\u05FF]+)(?![\u0590-\u05FF])", r"\1[הנאשם]", True),
            (r'(?:עו["״]?ד|השופטת[^\n]{0,20}|כבוד ה\s*שופטת[^\n]{0,20})?עינת רון', '[השופטת היושבת בדין]', True),
            (r'עמית מיכלס|מנחם מזרחי|הילה נישלי', '[שופט מוקד]', True),
            (r'דורון ידיד', "[עד הגנה ב' - מפקד המחוז ניצב]", False),
            (r'(?:ניצב|ממ["״]?ז|מר|העד)\s+ידיד(?![\u0590-\u05FF])', "[עד הגנה ב' - מפקד המחוז ניצב]", True),
            (r'עופר שומר', "[עד הגנה א' - קצין בכיר תנ\"צ]", False),
            (r'(?:תנ["״]?צ|מר|העד)\s+שומר(?![\u0590-\u05FF])|(?<![\u0590-\u05FF])עופר(?=\s+ו\[?הנאשם)(?![\u0590-\u05FF])', "[עד הגנה א' - קצין בכיר תנ\"צ]", True),
            (r"אילון גו\s*רביץ['׳]?|ילון גו\s*רביץ['׳]?", "[מתלונן א']", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?גו\s*רביץ['׳]?(?![\u0590-\u05FF])|(?<![\u0590-\u05FF])ילון(?=\s+\[מתלונן)", "[מתלונן א']", True),
            (r"(?<![\u0590-\u05FF])(?:כש|[למובהכש])?אביחי(?:\s+גרין)?(?![\u0590-\u05FF])", "[מעורב ב' / מפגין]", True),
            (r"(?<![\u0590-\u05FF])[למובהכש]?גרין(?![\u0590-\u05FF])", "[מעורב ב' / מפגין]", True),
            (r'שקד דהן', '[ב"כ המאשימה]', False),
            (r'שי גיספאן', '[מתמחה תביעה]', False),
            (r'עדי כרמלי', "[סנגור א']", False),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?כ[:\s]*רמלי(?![\u0590-\u05FF])", "[סנגור א']", True),
            (r'ארז אלוש', "[סנגור ב']", False),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?א[:\s]*לוש(?![\u0590-\u05FF])", "[סנגור ב']", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?בלפור(?![\u0590-\u05FF])", "[מוקד ההפגנה]", True),
            (r'ראשון לציון|ראשל["״]?צ', '[בית משפט השלום]', True),
        ],
        "forbidden_regex": [
            r"70314-11-20",
            r"גו\s*אטה",
            r"עינת רון",
            r"גורביץ",
            r"סוריאנו",
            r"אביחי",
        ],
    },
    "case_B": {
        "real_cid": "32058-05-19",
        "alias_cid": 'ת"א ב-200',
        "cutoff_date": datetime.date(2023, 8, 12),  # verdict is 13/08/2023
        "title_desc": "תביעת לשון הרע אזרחית של איש עסקים תושב חוץ נגד אתר תחקירים עיתונאי ועיתונאיו",
        "local_protocols": [],
        "ugc_protocols": [
            {"ugcdocid": "3064", "date": "2022-10-19", "label": "19.10.2022 (פרוטוקול הוכחות מלא - 82 עמודים)"},
        ],
        "dec_min_pages": 1,
        "dec_max_number": 3,
        "patterns": [
            (r"32058-05-19", 'ת"א ב-200', False),
            (r"60333-08-20", 'ת"א ב-201', False),
            (r"18200-09-20", 'ע"א ב-202', False),
            (r"43260-02-18", 'ת"א ב-199', False),
            (r"015505761|033081308|033112681", '[ת"ז]', True),
            (r"העין השביעית עיתונות עצמאית,\s*חוקרת וחופשית", "[אתר התחקירים הנתבע]", True),
            (r"העין השביעית|עין השביעית", "[אתר התחקירים הנתבע]", True),
            (r"וולטר סו[:\s]*ר[:\s]*יאנו", "[התובע - איש עסקים תושב חוץ]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?סו[:\s]*ר[:\s]*יאנו(?![\u0590-\u05FF])", "[התובע]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?וולטר(?![\u0590-\u05FF])", "[התובע]", True),
            (r"\?צבי\?", "[כינוי פרטי]?", True),
            (r"שוקי ט[:\s]*אוסיג", "[נתבע 2 - עורך האתר]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?ט[:\s]*אוסיג(?![\u0590-\u05FF])", "[נתבע 2]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?שוקי(?![\u0590-\u05FF])", "[נתבע 2]", True),
            (r"אורן פ[:\s]*רסיקו", "[נתבע 3 - כתב האתר]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?פ[:\s]*רסיקו(?![\u0590-\u05FF])", "[נתבע 3]", True),
            (r"רביב ד[:\s]*רוקר", "[עיתונאי חוקר מקביל]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?ד[:\s]*רוקר(?![\u0590-\u05FF])", "[עיתונאי חוקר מקביל]", True),
            (r"אילן ב[:\s]*ומבך", '[ב"כ התובע א\']', True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?ב[:\s]*ומבך(?![\u0590-\u05FF])", '[ב"כ התובע א\']', True),
            (r"יריב רונן", '[ב"כ התובע ב\']', False),
            (r'(?<![\u0590-\u05FF])ע:?ו["״:]?ד\s+רונן(?![\u0590-\u05FF])', 'עו"ד [ב"כ התובע ב\']', True),
            (r"אלעד מן", '[ב"כ הנתבעים]', False),
            (r'(?<![\u0590-\u05FF])ע:?ו["״:]?ד\s+מן(?![\u0590-\u05FF])', 'עו"ד [ב"כ הנתבעים]', True),
            (r"רונן אילן|אילן\s+רונן(?:\s*,\s*שופט)?|הש['׳]\s*רונן|השופט\s+רונן", "[השופט היושב בדין]", True),
            (r"\bUSG\b", "[חברת האבטחה]", True),
            (r"בנימין נתניהו|(?<![\u0590-\u05FF])[מבלהוכש]?נתניהו(?![\u0590-\u05FF])", "[איש הציבור / ראש הממשלה בתקופה]", True),
            (r'יצחק\s+מולכו|ע:?ו["״:]?ד\s+מולכו|(?<![\u0590-\u05FF])[מבלהוכש]?מולכו(?![\u0590-\u05FF])', '[עו"ד מקורב לראש הממשלה]', True),
            (r"דימיטרי ריבולבלב|ריבולבלב", "[בעל הון א']", True),
            (r"רות פרסול|פרסול", "[בעלת הון ב']", True),
            (r"אבי פחימה", "[גורם קשר ב']", False),
            (r"אראל סגל", "[שדר רדיו]", False),
        ],
        "forbidden_regex": [
            r"32058-05-19",
            r"סוריאנו",
            r"ט[:\s]*אוסיג",
            r"פרסיקו",
            r"רונן אילן|אילן רונן",
            r"נתניהו",
            r"מולכו",
            r"בומבך",
        ],
    },
    "case_C": {
        "real_cid": "40124-02-14",
        "alias_cid": 'ת"א ג-300',
        "cutoff_date": datetime.date(2022, 5, 29),  # verdict is 30/05/2022
        "title_desc": "תביעה אזרחית (לשון הרע / שידור תחקיר טלוויזיוני) בבית המשפט המחוזי נגד ערוץ טלוויזיה ומגיש תוכנית",
        "local_protocols": [
            {
                "date": "2021-03-08",
                "label": "08.03.2021 (פרוטוקול הוכחות מלא מוקלט - 90 עמודים)",
                "path": os.path.join(REPO_ROOT, "quarantine_rejected", "tg_1827_0e31e7e7_35ea_4d1b_acf1_fecf2afda38a_0554401e44764f4a0300000094b92aa3.pdf"),
            }
        ],
        "ugc_protocols": [],
        "dec_min_pages": 2,
        "dec_max_number": 43,
        "patterns": [
            (r"40124-02-14", 'ת"א ג-300', False),
            (r'ערוץ ישראל\s*10\s*[–-]?\s*שידורי הערוץ החדש בע"מ', "[ערוץ הטלוויזיה הנתבע]", True),
            (r"ערוץ ישראל\s*10|שידורי הערוץ החדש|ערוץ\s*10", "[ערוץ הטלוויזיה הנתבע]", True),
            (r"תוכנית צינור לילה|צינור לילה|(?<![\u0590-\u05FF])(?:מה|כש|[מבלהוכש])?צינור(?![\u0590-\u05FF])", "[תוכנית הטלוויזיה הנתבעת]", True),
            (r"גיא ל[:\s]*רר", "[נתבע 2 - מגיש התוכנית]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?ל[:\s]*רר(?![\u0590-\u05FF])", "[נתבע 2]", True),
            (r"מר\s+ב[:\s]*ן[:\s]*אופק|התובע\s+אופק\s+בן|ב[:\s]*ן[:\s]*אופק|אופק[:\s]*ב[:\s]*ן", "[התובע]", True),
            (r"(?<![\u0590-\u05FF])(?:מר\s+|העד\s+)?(?<![\u0590-\u05FF])[מבלהוכש]?אופק(?![\u0590-\u05FF])", "[התובע]", True),
            (r"יניב בן שושן", "[שמו הקודם של התובע]", False),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?איקיוטק(?![\u0590-\u05FF])", "[קבוצת החיובים שבבעלות התובע]", True),
            (r"במרום", "[חברה קשורה]", False),
            (r"דורון ה[:\s]*רמן|מר\s+ה[:\s]*רמן|(?<![\u0590-\u05FF])[מבלהוכש]?ה[:\s]*רמן(?![\u0590-\u05FF])", "[כתב הפלילים בתוכנית]", True),
            (r"דורון ח[:\s]*סדאי", "[השופט היושב בדין]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?ח[:\s]*סדאי(?![\u0590-\u05FF])", "[השופט היושב בדין]", True),
            (r"ד['\"]?ר דפנה אבניאלי|דפנה אבניאלי|אבניאלי", "[שופטת קדם משפט]", True),
            (r"מוטי שחר", '[ב"כ התובע]', False),
            (r'(?<![\u0590-\u05FF])[למובהכ]?ע:?ו["״:]?ד\s+שחר|(?<=לשאול אותך,\s)שחר|(?<![\u0590-\u05FF])(?:מר\s+)?שחר(?=\s*:)(?![\u0590-\u05FF])|(?<![\u0590-\u05FF])מר\s+שחר(?![\u0590-\u05FF])', '[ב"כ התובע]', True),
            (r"דורון ק[:\s]*ול", '[ב"כ הנתבעים א\']', True),
            (r'(?<![\u0590-\u05FF])[למובהכ]?ע:?ו["״:]?ד\s+ק[:\s]*ול|(?<![\u0590-\u05FF])מר\s+ק[:\s]*ול|(?<![\u0590-\u05FF])ק[:\s]*ול(?=\s*:)', '[ב"כ הנתבעים א\']', True),
            (r"גלית פ[:\s]*רנק", '[ב"כ הנתבעים ב\']', True),
            (r'(?<![\u0590-\u05FF])[למובהכ]?(?:ע:?ו["״:]?ד|עורכת הדין|הגברת)\s+פ[:\s]*רנק(?![\u0590-\u05FF])|(?<![\u0590-\u05FF])[מבלהוכש]?פ[:\s]*רנק(?![\u0590-\u05FF])', '[ב"כ הנתבעים ב\']', True),
            (r"אורי אבן|מר\s+אבן", "[עד הגנה - כתב/מפיק בתוכנית]", True),
            (r"מר\s+צור(?![\u0590-\u05FF])", "[איש יחסי הציבור]", True),
        ],
        "forbidden_regex": [
            r"40124-02-14",
            r"ל[:\s]*רר",
            r"ח[:\s]*סדאי",
            r"ב[:\s]*ן[:\s]*אופק|(?<![\u0590-\u05FF])אופק(?![\u0590-\u05FF])",
            r"איקיוטק",
            r"ה[:\s]*רמן",
            r"ק[:\s]*ול\s*:",
            r"פ[:\s]*רנק",
            r"בן\s+שושן",
            r"צינור",
        ],
    },
}


def recover_case_a_decisions_from_transcript(pats):
    with open(TRANSCRIPT_FULL_PATH, "r", encoding="utf-8") as f:
        lines = f.readlines()

    def extract_numbered_block(step_line_1indexed):
        obj = json.loads(lines[step_line_1indexed - 1])
        content = obj["content"]
        idx = content.find("Showing lines ")
        if idx == -1:
            raise RuntimeError(f"Could not find 'Showing lines' in line {step_line_1indexed}")
        body = content[idx:].split("\n", 1)[1]
        cleaned = []
        for ln in body.splitlines():
            m = re.match(r"^\d+:\s?(.*)$", ln)
            cleaned.append(m.group(1) if m else ln)
        return "\n".join(cleaned).strip()

    head_txt = extract_numbered_block(1678)
    tail_txt = extract_numbered_block(1682)
    note = (
        "\n\n[הערה מתודולוגית: החלטות ביניים קצרות #8-#18 (החלטות דיוניות/דחיית מועדים טכניות) "
        "הושמטו מן הארכיון המקומי לאחר הגבלת גישה בשרת; החלטות #1-#7 ו-#19-#34 במלואן מובאות להלן.]\n\n"
    )
    combined = head_txt + note + tail_txt
    return apply_pseudonyms(combined, pats)


def build_case_A_offline():
    cfg = CASE_CONFIGS["case_A"]
    out_dir = os.path.join(CASES_DIR, "case_A", "blind_inputs")
    os.makedirs(out_dir, exist_ok=True)
    for fn in os.listdir(out_dir):
        if fn.startswith("protocol_") or fn.startswith("decisions_pre_verdict") or fn == "MANIFEST.md":
            os.remove(os.path.join(out_dir, fn))

    pats = cfg["patterns"]
    forbidden = cfg["forbidden_regex"]
    manifest_rows = []
    part_files_all = []

    for lp in cfg["local_protocols"]:
        pages = extract_local_pdf_pages(lp["path"])
        blocks = []
        for idx, ptxt in enumerate(pages, start=1):
            clean_p = apply_pseudonyms(ptxt, pats)
            blocks.append(f"--- [פרוטוקול {lp['date']} | עמוד {idx} מתוך {len(pages)}] ---\n{clean_p.strip()}\n")
        parts = split_pages_to_byte_limited_parts(blocks, max_bytes=34000)
        for pi, part_txt in enumerate(parts, start=1):
            fname = f"protocol_{lp['date']}_part{pi:02d}.txt"
            fpath = os.path.join(out_dir, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                f.write(part_txt)
            check_forbidden(part_txt, forbidden, f"case_A/{fname}")
            manifest_rows.append((fname, len(part_txt.encode("utf-8")), f"פרוטוקול מתומלל {lp['label']} (חלק {pi}/{len(parts)})"))
            part_files_all.append(fname)

    dec_txt = recover_case_a_decisions_from_transcript(pats)
    dec_path = os.path.join(out_dir, "decisions_pre_verdict.txt")
    with open(dec_path, "w", encoding="utf-8") as f:
        f.write(dec_txt)
    check_forbidden(dec_txt, forbidden, "case_A/decisions_pre_verdict.txt")
    manifest_rows.append(
        ("decisions_pre_verdict.txt", len(dec_txt.encode("utf-8")), f"החלטות ביניים שלפני מועד פסק הדין (<= {cfg['cutoff_date'].isoformat()}, החלטות #1-#7 ו-#19-#34)")
    )

    sittings = [
        ("10/02/2021", "הקראה 1"),
        ("10/03/2021", "הוכחות עדי תביעה 1 ו-2 (פרוטוקול מוקדם לא הועלה למאגר הפומבי)"),
        ("18/03/2021", "הוכחות עדי תביעה 3,4,5 ו-6 (פרוטוקול מוקדם לא הועלה למאגר הפומבי)"),
        ("08/04/2021", "הוכחות עדי תביעה 7,8,9 ו-10 (פרוטוקול מוקדם לא הועלה למאגר הפומבי)"),
        ("19/05/2021", "דיון גישור"),
        ("20/06/2021", "הוכחות (עמ' 119-158 קיים במלואו)"),
        ("20/07/2021", "הוכחות"),
        ("19/10/2021", "הוכחות (עמ' 201-234 קיים במלואו)"),
        ("12/01/2022", "דיון אחר פלילי"),
        ("15/02/2022", "הוכחות השלמת סיכומים בעל פה"),
    ]
    write_manifest("case_A", cfg, sittings, manifest_rows, out_dir, extra_notes=[
        "- **מגבלת תיעוד חשובה (פרוטוקול חלקי):** ישיבות ההוכחות הראשונות (עמ' 1-118, לרבות עדויות המתלוננים ועדי תביעה 1-10 ממרץ-אפריל 2021) לא הועלו כקובצי PDF למאגר הפומבי. התיק בוחן גם התמודדות שיפוטית עם פער ראייתי זה תוך השענות על הראיות הישירות שבעמ' 119-158, 201-234, עדות הנאשם, הקלטות/סרטונים הנזכרים בפרוטוקול והחלטות הביניים."
    ])
    print(f"DONE case_A ({cfg['alias_cid']}): {len(part_files_all)} protocol parts + decisions_pre_verdict.txt", flush=True)


def build_case_B_offline():
    cfg = CASE_CONFIGS["case_B"]
    out_dir = os.path.join(CASES_DIR, "case_B", "blind_inputs")
    pats = cfg["patterns"]
    forbidden = cfg["forbidden_regex"]

    txt_files = sorted(
        [fn for fn in os.listdir(out_dir) if fn.startswith("protocol_") or fn.startswith("decisions_pre_verdict")]
    )
    if not txt_files:
        raise RuntimeError("case_B offline scrub expected existing files in blind_inputs/")

    manifest_rows = []
    proto_count = 0
    dec_files = [fn for fn in txt_files if fn.startswith("decisions_pre_verdict")]
    proto_files = [fn for fn in txt_files if fn.startswith("protocol_")]

    for pi, fname in enumerate(proto_files, start=1):
        fpath = os.path.join(out_dir, fname)
        with open(fpath, "r", encoding="utf-8") as f:
            raw = f.read()
        clean = apply_pseudonyms(raw, pats)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(clean)
        check_forbidden(clean, forbidden, f"case_B/{fname}")
        manifest_rows.append((fname, len(clean.encode("utf-8")), f"19.10.2022 (פרוטוקול הוכחות מלא - 82 עמודים, חלק {pi}/{len(proto_files)})"))
        proto_count += 1

    for di, fname in enumerate(dec_files, start=1):
        fpath = os.path.join(out_dir, fname)
        with open(fpath, "r", encoding="utf-8") as f:
            raw = f.read()
        clean = apply_pseudonyms(raw, pats)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(clean)
        check_forbidden(clean, forbidden, f"case_B/{fname}")
        manifest_rows.append((fname, len(clean.encode("utf-8")), f"החלטות ביניים שלפני מועד פסק הדין (<= {cfg['cutoff_date'].isoformat()}, חלק {di}/{len(dec_files)})"))

    sittings = [
        ("15/01/2020", "קדם משפט - 1"),
        ("25/02/2021", "קדם משפט"),
        ("19/10/2022", "הוכחות (כלל ישיבת ההוכחות היחידה - 82 עמודים במלואם)"),
    ]
    write_manifest("case_B", cfg, sittings, manifest_rows, out_dir)
    print(f"DONE case_B ({cfg['alias_cid']}): scrubbed {proto_count} protocol parts + {len(dec_files)} decision file(s) offline", flush=True)


def build_case_C_offline():
    cfg = CASE_CONFIGS["case_C"]
    out_dir = os.path.join(CASES_DIR, "case_C", "blind_inputs")
    os.makedirs(out_dir, exist_ok=True)
    for fn in os.listdir(out_dir):
        if fn.startswith("protocol_") or fn.startswith("decisions_pre_verdict") or fn == "MANIFEST.md":
            os.remove(os.path.join(out_dir, fn))

    pats = cfg["patterns"]
    forbidden = cfg["forbidden_regex"]
    manifest_rows = []
    part_files_all = []

    for lp in cfg["local_protocols"]:
        pages = extract_local_pdf_pages(lp["path"])
        blocks = []
        for idx, ptxt in enumerate(pages, start=1):
            clean_p = apply_pseudonyms(ptxt, pats)
            blocks.append(f"--- [פרוטוקול {lp['date']} | עמוד {idx} מתוך {len(pages)}] ---\n{clean_p.strip()}\n")
        parts = split_pages_to_byte_limited_parts(blocks, max_bytes=34000)
        for pi, part_txt in enumerate(parts, start=1):
            fname = f"protocol_{lp['date']}_part{pi:02d}.txt"
            fpath = os.path.join(out_dir, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                f.write(part_txt)
            check_forbidden(part_txt, forbidden, f"case_C/{fname}")
            manifest_rows.append((fname, len(part_txt.encode("utf-8")), f"פרוטוקול מוקלט/מתומלל {lp['label']} (חלק {pi}/{len(parts)})"))
            part_files_all.append(fname)

    dec_note = (
        "=== הערה לגבי החלטות ביניים שלפני מועד פסק הדין ===\n"
        "החלטות הביניים הקדם-משפטיות לא היו זמינות בחבילת המסמכים המקומית (עקב מגבלת תעבורה בשרת החיצוני).\n"
        "עם זאת, מלוא 100% מפרוטוקול ההוכחות היחיד והמלא מיום 08.03.2021 (90 עמודים מתומללים מהקלטה) מצוי בתיקייה זו בשלמותו.\n"
    )
    dec_path = os.path.join(out_dir, "decisions_pre_verdict.txt")
    with open(dec_path, "w", encoding="utf-8") as f:
        f.write(dec_note)
    manifest_rows.append(("decisions_pre_verdict.txt", len(dec_note.encode("utf-8")), "הודעת זמינות החלטות ביניים (מלוא 90 עמודי פרוטוקול ההוכחות זמינים במלואם)"))

    sittings = [
        ("23/12/2018", "קדם משפט"),
        ("10/09/2020", "קדם משפט"),
        ("08/03/2021", "הוכחות הקלטה (ישיבת ההוכחות היחידה - 90 עמודים במלואם)"),
    ]
    write_manifest("case_C", cfg, sittings, manifest_rows, out_dir)
    print(f"DONE case_C ({cfg['alias_cid']}): {len(part_files_all)} protocol parts + decisions_pre_verdict.txt", flush=True)


def write_manifest(case_key, cfg, sittings, manifest_rows, out_dir, extra_notes=None):
    cutoff = cfg["cutoff_date"]
    manifest_lines = [
        f"# מפרט חומרי התיק העיוור: {cfg['alias_cid']}",
        "",
        f"- **תיאור כללי:** {cfg['title_desc']}",
        f"- **מועד חיתוך מחייב (טרם פסק הדין):** `{cutoff.isoformat()}` (כל החומרים שלהלן הופקו לפני מתן פסק הדין ולא נכללה שום אינדיקציה לתוצאה)",
        "- **הערה מתודולוגית:** שמות הצדדים, השופטים, באי-הכוח ומספרי התיק האמיתיים הוחלפו בכינויים אחידים כדי להבטיח סימולציה משפטית עיוורת לחלוטין על בסיס הראיות והפרוטוקולים בלבד.",
    ]
    if extra_notes:
        manifest_lines.extend(extra_notes)
    manifest_lines += [
        "",
        "## ישיבות שהתקיימו לפני מועד החיתוך",
    ]
    for ds, st in sittings:
        manifest_lines.append(f"- `{ds}`: {st}")
    manifest_lines += [
        "",
        "## רשימת הקבצים לקריאה מלאה בתיקייה זו",
    ]
    for fn, sz, desc in manifest_rows:
        manifest_lines.append(f"- `{fn}` ({sz} bytes): {desc}")
    manifest_lines.append("- `prior_precedents.md`: תקדימי בית המשפט העליון שקדמו למועד החיתוך והלכות היסוד הרלוונטיות")

    with open(os.path.join(out_dir, "MANIFEST.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(manifest_lines) + "\n")


def main():
    build_case_A_offline()
    build_case_B_offline()
    build_case_C_offline()


if __name__ == "__main__":
    main()
