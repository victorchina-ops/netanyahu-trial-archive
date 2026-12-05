import datetime
import glob
import json
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CASES_DIR = os.path.join(BASE_DIR, "cases")
CACHE_DIR = os.path.join(BASE_DIR, ".raw_pre_verdict_cache")
META_PATH = os.path.join(CACHE_DIR, "batch3_pilot_meta.json")

GT_BATCH3 = glob.glob(os.path.join(BASE_DIR, "sealed_ground_truth", "case_[GHI]*"))
if GT_BATCH3:
    raise RuntimeError(f"SECURITY BREACH: Batch 3 ground truth exists before blind preparation: {GT_BATCH3}")


def apply_pseudonyms(text, pattern_pairs):
    """Replace identifying names and numbers cleanly and normalize dashes."""
    out = text.replace("\u2014", "-").replace("\u2013", "-")
    for pat, repl, is_regex in pattern_pairs:
        if is_regex:
            out = re.sub(pat, repl, out)
        else:
            out = out.replace(pat, repl)
    return out


def split_text_to_byte_limited_parts(text, max_bytes=34000):
    """Split text into UTF-8 chunks under max_bytes on line boundaries."""
    lines = text.splitlines()
    parts = []
    cur = []
    cur_bytes = 0
    for ln in lines:
        b_len = len((ln + "\n").encode("utf-8"))
        if cur and (cur_bytes + b_len) > max_bytes:
            parts.append("\n".join(cur) + "\n")
            cur = [ln]
            cur_bytes = b_len
        else:
            cur.append(ln)
            cur_bytes += b_len
    if cur:
        parts.append("\n".join(cur) + "\n")
    return parts


def check_forbidden(text, forbidden_regexes, label):
    """Detect any remaining unmasked identifying tokens."""
    hits = []
    for pat in forbidden_regexes:
        m = re.findall(pat, text)
        if m:
            hits.append((pat, len(m), m[:3]))
    if hits:
        print(f"WARN [{label}] remaining tokens: {hits}", flush=True)
    return hits


CASE_CONFIGS = {
    "case_G": {
        "real_cid": "6230-11-19",
        "alias_cid": 'ת"פ ז-700',
        "cutoff_date": datetime.date(2024, 1, 10),
        "title_desc": "הליך פלילי רב-נאשמים בגין קטטה משפחתית, תקיפה, איומים והתנהלות בזירה מול שוטרים",
        "extra_notes": [
            "- **הערת שלמות הפרוטוקול:** במאגר הפומבי מצוי במלואו פרוטוקול ישיבת ההוכחות המוקלטת מיום `27.02.2023` (פורסם/הועלה ב-`22.03.2023`, `124,840` תווים, עדויות `ע.ת 4`, `ע.ת 5`, `ע.ת 6` ו-`ע.ת 7`). עדי תביעה קודמים (`ע.ת 1`-`ע.ת 3`) ועדויות הגנה אפשריות אינם במאגר הציבורי (דומה לתנאי תיק א' ו-תיק ד')."
        ],
        "patterns": [
            (r'ת["״\']?פ\s+6230-11-19|6230-11-19', 'ת"פ ז-700', True),
            (r"207764861", '[ת"ז נאשם 1]', False),
            (r"046258653", '[ת"ז נאשם 2]', False),
            (r"203061957", '[ת"ז נאשם 3]', False),
            (r"(?:כבוד\s+השופט\s+|כב[\'׳]\s*הש[\'׳]\s*)?(?:יואב\s+עטר|עטר)", "[השופט היושב בדין]", True),
            (r"שגיא\s+אבינעים|עו[\"״]ד\s+אבינעים|(?<![\u0590-\u05FF])[למובהכש]?אבינעים(?![\u0590-\u05FF])", '[ב"כ המאשימה]', True),
            (r"נועם\s+אליגון|(?<![\u0590-\u05FF])[למובהכש]?אליגון(?![\u0590-\u05FF])", "[סנגור א']", True),
            (r"ארז\s+שלו|עור(?:ך|כת)\s+הדין\s+שלו|עו[\"״]ד\s+שלו", "[סנגור ב']", True),
            (r"ד[\"״]ר\s+מחמד\s+אפראווי|מחמד\s+אפראווי|(?<![\u0590-\u05FF])אפראווי(?![\u0590-\u05FF])", "[ד\"ר חיצוני א']", True),
            (r"מחמד\s+אלבאז|(?<![\u0590-\u05FF])(?:[מבלהוכש]|כש|ומ|ול)?מחמד(?![\u0590-\u05FF])", "[נאשם 1]", True),
            (r"עבדא?ללה\s+אלבאז|(?<![\u0590-\u05FF])(?:[מבלהוכש]|כש|ומ|ול)?עבדא?ללה(?![\u0590-\u05FF])", "[נאשם 2]", True),
            (r"פארס\s+אלבאז|(?<![\u0590-\u05FF])(?:[מבלהוכש]|כש|ומ|ול)?פארס(?![\u0590-\u05FF])", "[נאשם 3]", True),
            (r"ד[\"״]ר\s+ריאד\s+אלבאז|מר\s+ריאד\s+אלבאז|ריאד\s+אלבאז|(?<![\u0590-\u05FF])(?:[מבלהוכש]|כש|ומ|ול)?ריאד(?![\u0590-\u05FF])", "[ע.ת 6 - מתלונן א']", True),
            (r"מר\s+סאנד\s+אלבאז|סאנד\s+אלבאז|(?<![\u0590-\u05FF])(?:[מבלהוכש]|כש|ומ|ול)?סאנד(?![\u0590-\u05FF])", "[ע.ת 7 - מתלונן ב']", True),
            (r"קאסם\s+אלבאז|(?<![\u0590-\u05FF])(?:[מבלהוכש]|כש|ומ|ול)?קאסם(?![\u0590-\u05FF])", "[קרוב משפחה א']", True),
            (r"יוני?ס\s+אלבאז|(?<![\u0590-\u05FF])(?:[מבלהוכש]|כש|ומ|ול)?יוני?ס(?![\u0590-\u05FF])", "[דרוש חקירה נוסף]", True),
            (r"איברהים\s+אלבאז|(?<![\u0590-\u05FF])[למובהכש]?איברהים(?![\u0590-\u05FF])", "[קרוב משפחה ב']", True),
            (r"סאבר\s+אלבאז|(?<![\u0590-\u05FF])[למובהכש]?סאבר(?![\u0590-\u05FF])", "[קרוב משפחה ג']", True),
            (r"עלי\s+אלבאז", "[קרוב משפחה ד']", True),
            (r"(?<![\u0590-\u05FF])(?:[מבלהוכש]?סאנה|וסאנה)(?![\u0590-\u05FF])", "[קרובת משפחה ה']", True),
            (r"(?<![\u0590-\u05FF])(?:כש|וב|ול|ומ|וה|וש|[מבלהוכש])?אלבאז(?![\u0590-\u05FF])", "[משפחת הצדדים]", True),
            (r"עומרי\s+קלימי|(?<![\u0590-\u05FF])[למובהכש]?(?:עומרי|קלימי)(?![\u0590-\u05FF])", "[ע.ת 4 - שוטר א']", True),
            (r"אגוסט\s+טזזו|(?<![\u0590-\u05FF])[למובהכש]?(?:אגוסט|טזזו)(?![\u0590-\u05FF])", "[ע.ת 5 - שוטר ב']", True),
            (r"איתי\s+מקרבי|מאיר\s+מויאל", "[חבר צוות בילוש]", True),
            (r"באר\s+שבע|תל\s+שבע|תחנת\s+עיירות|עיירות", "[ישוב / תחנה מקומית]", True),
            (r"מיכל\s+וקנין", "[מקלידה]", True),
        ],
        "forbidden_regex": [
            r"6230-11-19", r"207764861", r"046258653", r"203061957",
            r"אלבאז", r"עטר", r"אבינעים", r"אליגון",
            r"(?<![\u0590-\u05FF])(?:ארז|עו[\"״]ד)\s+שלו(?![\u0590-\u05FF])",
            r"קלימי", r"טזזו", r"באר\s+שבע", r"תל\s+שבע", r"עיירות",
            r"מחמד", r"עבדא?ללה", r"פארס", r"ריאד", r"סאנד", r"קאסם", r"סאנה",
            r"גילוי נאות", r"ציר הזמן", r"הוגש ערעור",
        ],
    },
    "case_H": {
        "real_cid": "61962-06-20",
        "alias_cid": 'ת"פ ח-800',
        "cutoff_date": datetime.date(2021, 9, 12),
        "title_desc": "הליך פלילי נגד נאשם בגין החזקת/ייבוא/ניהול חצרים עם קרטונים/חומר חשוד (כותרת ניטרלית)",
        "extra_notes": [
            "- **הערת שלמות הפרוטוקול:** במאגר הפומבי מצוי פרוטוקול ישיבת `06.06.2021` (`38,624` תווים, הגשת ת/1-ת/34 בהסכמה + עדות הנאשם בראשית ונגדית) והחלטת ביניים מיום `23.08.2021`. בסוף ישיבת `06.06.2021` נדחה המשך שמיעת עד נוסף ל-`21.06.2021` (שלא פורסם במאגר הציבורי)."
        ],
        "patterns": [
            (r'ת["״\']?פ\s+61962-06-20|61962-06-20|47520-06-2061983-06-20|61983-06-20|47520-06-20|254421/2019', 'ת"פ ח-800', True),
            (r"301642658", '[ת"ז הנאשם]', False),
            (r"067641266", '[ת"ז עד א\']', False),
            (r"052-5277325|052-9268898", '[טלפון]', True),
            (r"(?:לפני\s+כבוד\s+השופט\s+|בפני\s+כב[\'׳]\s*השופט\s+)?דרור\s+קלייטמן|(?<![\u0590-\u05FF])[למובהכש]?קלייטמן(?![\u0590-\u05FF])", "[השופט היושב בדין]", True),
            (r"עמוס\s+כהן", '[ב"כ המאשימה]', True),
            (r"ניר\s+דוד|עו[\"״]ד\s+דוד", "[סנגור הנאשם]", True),
            (r"יקי\s+כהנא", "[עו\"ד נוסף]", True),
            (r"נתן\s+נוביק|(?<![\u0590-\u05FF])[למובהכש]?נוביק(?![\u0590-\u05FF])", "[הנאשם]", True),
            (r"יגאל\s+קירשנ?בוי?ם|אליהו\s+קירשנ?ברג|ישראל\s+מאיר\s+קירשנ?ברג|(?<![\u0590-\u05FF])[למובהכש]?קירש(?:בוי?ם|נ?ברג)(?![\u0590-\u05FF])", "[בעל הנכס]", True),
            (r"נתנאל\s+סטיבי|(?<![\u0590-\u05FF])[למובהכש]?סטיבי(?![\u0590-\u05FF])", "[עד חיצוני א']", True),
            (r"יצחק\s+קצבורג|העד\s+קצבורג|(?<![\u0590-\u05FF])[למובהכש]?קצבורג(?![\u0590-\u05FF])", "[עד אב לשכן]", True),
            (r"יצחק\s+זאב", "[עד תביעה נוסף]", True),
            (r"(?<![\u0590-\u05FF])[למובהכש]?לוסטינ?ג(?![\u0590-\u05FF])", "[שותף לכאורה - גורם א']", True),
            (r"שמואל\s+עוזרי|(?<![\u0590-\u05FF])[למובהכש]?עוזרי(?![\u0590-\u05FF])|(?<![\u0590-\u05FF])[למובהכש]?שמואל(?![\u0590-\u05FF])", "[שותף לכאורה - גורם ב']", True),
            (r"רס[\"״]ר\s+אופיר\s+גרייף|אופיר\s+גרייף|דניאל\s+פנסחוב|אסרף\s+ליאור|ליאור\s+אסרף|סאהר\s+כעביה|מור\s+חיים|עדי\s+עוליאל|(?<![\u0590-\u05FF])[למובהכש]?יגודייב(?![\u0590-\u05FF])", "[שוטר / חוקר משטרה]", True),
            (r"פתח\s+תקווה|בני\s+ברק|מודיעי[םן]\s+עילית|הרצל\s+\d+", "[עיר / רחוב]", True),
            (r"סתיו\s+מלקו", "[מקלידה]", True),
        ],
        "forbidden_regex": [
            r"61962-06-20", r"254421/2019", r"301642658", r"067641266", r"052-5277325", r"052-9268898",
            r"נוביק", r"קלייטמן", r"קירש", r"סטיבי", r"קצבורג", r"יגודייב", r"יקי\s+כהנא",
            r"לוסטינ?ג", r"עוזרי", r"פתח\s+תקווה", r"בני\s+ברק", r"מודיעי[םן]\s+עילית",
            r"גילוי נאות", r"ציר הזמן", r"הוגש ערעור",
        ],
    },
    "case_I": {
        "real_cid": "12259-02-18",
        "alias_cid": 'ת"א ט-900',
        "cutoff_date": datetime.date(2023, 5, 29),
        "title_desc": "תביעת שיבוב נזיקית של חברת ביטוח בגין תאונת דרכים באזור עבודות כביש נגד רשות הדרכים, המשטרה, חברת החשמל, קבלן יחידת הסיור ומבטחתו",
        "extra_notes": [
            "- **הערת שלמות הפרוטוקול:** עומד לרשות הסימולציה פרוטוקול ישיבת ההוכחות המרכזית מיום `05.12.2022` (פורסם ב-`19.12.2022`, `126,621` תווים, עדויות 5 עדים מהתובעת והנתבעות 1-2) וכן `31` החלטות ביניים מוקדמות משנים `2018-2023` (`decisions_pre_verdict.txt`). מן ההחלטה בסיום `05.12.2022` עולה כי נקבע המשך הוכחות ל-`12.02.2023` (אשר נשאר חסוי או לא הועלה למאגר)."
        ],
        "patterns": [
            (r'ת["״\']?א\s+12259-02-18|12259-02-18|520042540|500100896', 'ת"א ט-900', True),
            (r"(?:לפני\s+כבוד\s+השופט\s+|בפני\s+כב[\'׳]\s*השופט\s+|כב[\'׳]\s*הש[\'׳]\s*)?(?:עדי\s+סומך|סומך)", "[השופט היושב בדין]", True),
            (r"קרן\s+כ[\"״]?ץ", "[רשמת הקדם]", True),
            (r"מנורה\s+מבטחים\s+(?:ל)?ביטוח\s+בע[\"״]?מ|מנורה\s+מבטחים|(?<![\u0590-\u05FF])[מבלהוכש]?(?:מנורה|מבטחים)(?![\u0590-\u05FF])", "[התובעת - חברת הביטוח]", True),
            (r"משרד\s+התשתיות/מע[\"״]?צ\s*-\s*החברה\s+הלאומית\s+לדרכים\s+בישראל\s+בע[\"״]?מ|החברה\s+הלאומית\s+לדרכים(?:\s+בישראל\s+בע[\"״]?מ)?|נתיבי\s+ישראל|מע[\"״]?צ|מע\"צ|מעייצ", "[נתבעת 1 - רשות הדרכים]", True),
            (r"משטרת\s+ישראל\s*/?\s*מחוז\s+ת[\"״]?א(?:\s+חברות)?|משטרת\s+ישראל(?:\s+מחוז\s+תל\s+אביב)?", "[נתבעת 2 - המשטרה]", True),
            (r"חברת\s+החשמל\s+לישראל(?:\s+בע[\"״]?מ|\s+חברות)?|חברת\s+(?:ה)?חשמל", "[נתבעת 3 - חברת החשמל]", True),
            (r"קווים\s+מערכות\s+תחבורה\s+בע[\"״]?מ(?:\s+חברות)?|חברת\s+קווים|קווים", "[נתבעת 4 - קבלן הסיור (יס\"מ)]", True),
            (r"הפניקס\s+חברה\s+לביטוח\s+בע[\"״]?מ(?:\s+חברות)?|חברת\s+הפניקס|(?<![\u0590-\u05FF])(?:[מבלהוכש]{1,2})?פניקס(?![\u0590-\u05FF])", "[נתבעת 5 - המבטחת]", True),
            (r"מוחמד\s+אבו\s+ראס|אבו\s+ראס", "[צד ג' - הנהג הנוסף]", True),
            (r"פדילה\s+עומר|עומר\s+פדילה", "[מעסיק הנהג]", True),
            (r"שמואל\s+מיכאל", "[מקליד]", True),
            (r"ששי\s+לב|עו[\"״]ד\s+לב|(?<![\u0590-\u05FF])(?:מר|עורך\s+דין)\s+לב(?![\u0590-\u05FF])", '[ב"כ התובעת]', True),
            (r"ענבל\s+זוהר|עור(?:ך|כת)\s+הדין\s+זוהר|עו[\"״]ד\s+זוהר|גברת\s+זוהר|גב[\'׳]\s+זוהר", '[ב"כ נתבעת 1]', True),
            (r"אלון\s+ו?וגנר|עו[\"״]ד\s+ו?וגנר|מר\s+ו?וגנר|(?<![\u0590-\u05FF])[למובהכש]?ו?וגנר(?![\u0590-\u05FF])", '[ב"כ נתבעת 2]', True),
            (r"(?:רמי\s+)?(?:עו[\"״]ד\s+|מר\s+)?אברמוב|(?<![\u0590-\u05FF])רמי(?![\u0590-\u05FF])", '[ב"כ נתבעת 3]', True),
            (r"ורד\s+ו?ויי?נשט(?:וק|יין)|עור(?:ך|כת)\s+הדין\s+ו?ויי?נשט(?:וק|יין)|עו[\"״]ד\s+ו?ויי?נשט(?:וק|יין)|גברת\s+ו?ויי?נשט(?:וק|יין)|גב[\'׳]\s+ו?ויי?נשט(?:וק|יין)|(?<![\u0590-\u05FF])[למובהכש]?ו?ויי?נשט(?:וק|יין)(?![\u0590-\u05FF])", '[ב"כ נתבעות 4 ו-5]', True),
            (r"חסן\s+סולטן|מר\s+סולטן|(?<![\u0590-\u05FF])סולטן(?![\u0590-\u05FF])", "[ע.ת 1 - עד התובעת]", True),
            (r"איגור\s+טקץ|מר\s+טקץ|(?<![\u0590-\u05FF])טקץ(?![\u0590-\u05FF])", "[עד מטעם נתבעת 1]", True),
            (r"אור\s+שבתאי|מר\s+שבתאי|(?<![\u0590-\u05FF])[למובהכש]?שבתאי(?![\u0590-\u05FF])", "[עד 1 מטעם נתבעת 2]", True),
            (r"מיכאל\s+פקל|השוטר\s+פקל|מיכאל\s+השוטר|מר\s+פקל|(?<![\u0590-\u05FF])[מבלהוכש]{1,2}פקל(?![\u0590-\u05FF])|(?<![\u0590-\u05FF])פקל(?![\u0590-\u05FF])|(?<![\u0590-\u05FF])מיכאל(?![\u0590-\u05FF])", "[עד 2 מטעם נתבעת 2 - שוטר תנועה]", True),
            (r"סימון\s+מילי?נר|גב[\'׳]\s+סימון\s+אריאלה|גב[\'׳]\s+מילי?נר|(?<![\u0590-\u05FF])מילי?נר(?![\u0590-\u05FF])", "[עדה 3 מטעם נתבעת 2]", True),
            (r"יואב\s+שרייבר", "[נציג נתבעת 3]", True),
            (r"איאד\s+עלושי|אייל\s+וידאל", "[עדים מטעם נתבעות 4 ו-5]", True),
            (r"פקד\s+משל", "[קצין נתבעת 2]", True),
            (r"לביטוח\s+בע[\"״]מ", "[התובעת - חברת הביטוח]", True),
            (r"בת\s+ים|תל\s+אביב\s*-\s*יפו|תחנת\s+לוד|קלנסוו?ה|טירה|כפר\s+סבא|חיפה", "[בית המשפט / ישוב / תחנה]", True),
            (r"כביש\s+\d+", "[כביש האירוע]", True),
        ],
        "forbidden_regex": [
            r"12259-02-18", r"520042540", r"500100896",
            r"מנורה", r"מבטחים", r"הפניקס", r"מע\"צ|מע״צ", r"נתיבי\s+ישראל", r"קווים",
            r"סומך", r"טקץ", r"סולטן", r"שבתאי", r"פקל", r"מילי?נר",
            r"ויי?נשט", r"וגנר", r"ענבל\s+זוהר", r"אברמוב", r"אבו\s+ראס", r"קלנסוו?ה", r"כפר\s+סבא",
            r"בת\s+ים", r"גילוי נאות", r"ציר הזמן", r"הוגש ערעור",
        ],
    },
}


def build_case(ck, items):
    """Build sanitized blind_inputs_base files for a pilot case."""
    cfg = CASE_CONFIGS[ck]
    out_dir = os.path.join(CASES_DIR, ck, "blind_inputs_base")
    os.makedirs(out_dir, exist_ok=True)
    for fn in os.listdir(out_dir):
        if fn.startswith("protocol_") or fn.startswith("decisions_pre_verdict") or fn == "MANIFEST.md":
            os.remove(os.path.join(out_dir, fn))

    pats = cfg["patterns"]
    forbidden = cfg["forbidden_regex"]
    manifest_rows = []
    sittings = []
    dec_blocks = []
    warn_total = 0

    for it in items:
        with open(it["cache_path"], "r", encoding="utf-8") as f:
            raw = f.read()
        clean = apply_pseudonyms(raw, pats)
        if "\u2014" in clean:
            raise RuntimeError(f"Em-dash leaked in {ck} {it['id']}")

        if it["kind"] == "PROTOCOL":
            sittings.append((it["date"], f"פרוטוקול הוכחות מוקלט ({it['chars']} תווים)"))
            parts = split_text_to_byte_limited_parts(clean, max_bytes=34000)
            for pi, ptxt in enumerate(parts, start=1):
                fname = f"protocol_{it['date']}_part{pi:02d}.txt"
                with open(os.path.join(out_dir, fname), "w", encoding="utf-8") as f:
                    f.write(ptxt)
                warn_total += len(check_forbidden(ptxt, forbidden, f"{ck}/{fname}"))
                manifest_rows.append((fname, len(ptxt.encode("utf-8")), f"פרוטוקול מיום {it['date']} (חלק {pi}/{len(parts)})"))
        else:
            dec_blocks.append(f"=== החלטת ביניים מיום {it['date']} ===\n{clean.strip()}\n")

    if dec_blocks:
        dec_full = "\n".join(dec_blocks)
        dec_path = os.path.join(out_dir, "decisions_pre_verdict.txt")
        with open(dec_path, "w", encoding="utf-8") as f:
            f.write(dec_full)
        warn_total += len(check_forbidden(dec_full, forbidden, f"{ck}/decisions_pre_verdict.txt"))
        manifest_rows.append(("decisions_pre_verdict.txt", len(dec_full.encode("utf-8")), f"{len(dec_blocks)} החלטות ביניים מוקדמות (<= {cfg['cutoff_date'].isoformat()})"))

    manifest_lines = [
        f"# מפרט חומרי התיק העיוור: {cfg['alias_cid']}",
        "",
        f"- **תיאור כללי:** {cfg['title_desc']}",
        f"- **מועד חיתוך מחייב (טרם פסק הדין):** `{cfg['cutoff_date'].isoformat()}` (כל החומרים שלהלן הופקו לפני מתן הכרעת/פסק הדין ולא נכללה אינדיקציה לתוצאה)",
        "- **הערה מתודולוגית:** שמות הצדדים, העדים המזוהים, השופטים, באי-הכוח ומספרי התיק האמיתיים הוחלפו בכינויים אחידים לשם סימולציה משפטית עיוורת.",
    ] + cfg.get("extra_notes", []) + [
        "",
        "## ישיבות הוכחות הכלולות בתיקייה זו",
    ]
    for ds, st in sittings:
        manifest_lines.append(f"- `{ds}`: {st}")
    manifest_lines += ["", "## רשימת הקבצים לקריאה מלאה בתיקייה זו"]
    for fn, sz, desc in manifest_rows:
        manifest_lines.append(f"- `{fn}` ({sz} bytes): {desc}")
    manifest_lines += [
        "- `prior_precedents.md`: תקדימי בית המשפט העליון שקדמו למועד החיתוך והלכות היסוד הרלוונטיות",
        "- `evaluation_schema.md`: מבנה טבלאות הסיכום והסתברויות תקני להשוואה מבוקרת",
    ]

    with open(os.path.join(out_dir, "MANIFEST.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(manifest_lines).replace("\u2014", "-") + "\n")

    print(f"DONE {ck} ({cfg['alias_cid']}): {len(manifest_rows)} input files | warnings={warn_total}", flush=True)
    return warn_total


def main():
    with open(META_PATH, "r", encoding="utf-8") as f:
        meta = json.load(f)
    tot_w = 0
    for ck in ("case_G", "case_H", "case_I"):
        tot_w += build_case(ck, meta[ck])
    if tot_w > 0:
        raise RuntimeError(f"Leakage check failed with {tot_w} warnings!")
    print("ALL BATCH 3 BASE BLIND INPUTS CLEAN (0 warnings, 0 em-dashes).", flush=True)


if __name__ == "__main__":
    main()
