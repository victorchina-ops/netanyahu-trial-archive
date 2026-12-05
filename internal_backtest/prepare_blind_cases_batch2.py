import datetime
import glob
import json
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CASES_DIR = os.path.join(BASE_DIR, "cases")
CACHE_DIR = os.path.join(BASE_DIR, ".raw_pre_verdict_cache")
META_PATH = os.path.join(CACHE_DIR, "batch2_pre_cutoff_meta.json")

# Security assertion: no Batch 2 ground-truth files may exist during blind input preparation
GT_BATCH2 = glob.glob(os.path.join(BASE_DIR, "sealed_ground_truth", "case_[DEF]*"))
if GT_BATCH2:
    raise RuntimeError(f"SECURITY BREACH: Batch 2 ground truth exists before blind preparation: {GT_BATCH2}")


def apply_pseudonyms(text, pattern_pairs):
    out = text.replace("\u2014", "-").replace("\u2013", "-")
    for pat, repl, is_regex in pattern_pairs:
        if is_regex:
            out = re.sub(pat, repl, out)
        else:
            out = out.replace(pat, repl)
    return out


def split_text_to_byte_limited_parts(text, max_bytes=34000):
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
    hits = []
    for pat in forbidden_regexes:
        m = re.findall(pat, text)
        if m:
            hits.append((pat, len(m), m[:3]))
    if hits:
        print(f"WARN [{label}] remaining tokens: {hits}", flush=True)
    return hits


CASE_CONFIGS = {
    "case_D": {
        "real_cid": "33913-10-21",
        "alias_cid": 'ת"פ ד-400',
        "cutoff_date": datetime.date(2022, 9, 6),
        "title_desc": "הליך פלילי נגד נאשם בגין עבירות סיכון החיים והבריאות, חבלה ותקיפת שוטרים (כותרת ניטרלית)",
        "extra_notes": [
            "- **הערת שלמות הפרוטוקול:** במאגר הפומבי קיימים במלואם שני פרוטוקולי הוכחות רחבי היקף מיום `12.05.2022` (`269,201` תווים, חקירת עדי התביעה המרכזיים) ומיום `26.06.2022` (`31,874` תווים, סיום פרשת ההגנה, חקירת הנאשם והוראות סיכומים), וכן `37` החלטות ביניים מוקדמות (`decisions_pre_verdict.txt`). מתוך ההחלטות עולה כי התקיימו גם ישיבות ביניים בחודש מאי 2022 (`24-25.05.2022`) שפרוטוקוליהן לא הועלו למאגר הפומבי."
        ],
        "patterns": [
            (r'ת["״]פ\s+33913-10-21|33913-10-21', 'ת"פ ד-400', True),
            (r"713696/2021", "[תיק חיצוני פל\"א]", False),
            (r"307491332", '[ת"ז]', False),
            (r"שמעון\s+הגר|שמעון\s+אגר", "[הנאשם]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?(?:הגר|אגר)(?![\u0590-\u05FF])", "[הנאשם]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?שמעון(?![\u0590-\u05FF])", "[הנאשם]", True),
            (r'(?:כבוד\s+ה\s*שופט(?:,\s*סגן\s+הנשיא)?|כב[\'׳]\s*השופט(?:,\s*סגן\s+הנשיא)?|לפני\s+כבוד\s+השופט(?:,\s*סגן\s+הנשיא)?|בפני\s+כב[\'׳]\s*השופט(?:,\s*סגן\s+הנשיא)?)\s*(?:מ\.?\s*)?מורן\s+מרגלית|מורן\s+מרגלית(?:\s*,\s*שופט(?:\s*,\s*סגן\s+הנשיא)?)?', "[השופט היושב בדין]", True),
            (r"(?<![\u0590-\u05FF])[למובהכש]?(?:מ\.?\s*)?מרגלית(?![\u0590-\u05FF])", "[השופט היושב בדין]", True),
            (r"מיכל\s+גופר\s+דפנה|מ\.\s*גופר\s+דפנה|גופר\s+דפנה|(?<![\u0590-\u05FF])(?:[מבלהוכש]?מיכל)(?![\u0590-\u05FF])|לילי\s+יונג[\s\-]*גפר|יונג[\s\-]*גפר|גב['׳]\s+גפר", '[ב"כ המאשימה א\']', True),
            (r"אבי\s+פסטרנק|(?<![\u0590-\u05FF])[למובהכש]?פסטרנק(?![\u0590-\u05FF])", '[ב"כ המאשימה ב\']', True),
            (r"אייל\s+אבול(?:אפיה|עיפה|עפיה|פיה)|(?<![\u0590-\u05FF])(?:כש|וב|ול|ומ|וה|וש|[למובהכש])?אבול(?:אפיה|עיפה|עפיה|פיה)(?![\u0590-\u05FF])", "[סנגור הנאשם]", True),
            (r"יעקב\s+תולסן|(?<![\u0590-\u05FF])[למובהכש]?תולסן(?![\u0590-\u05FF])", "[עד תביעה 1 - שוטר]", True),
            (r"סא?מי\s+ג['׳]?ע['׳]?יה|ג['׳]עיה|גע['׳]יה|(?<![\u0590-\u05FF])[למובהכש]?סא?מי(?![\u0590-\u05FF])", "[עד תביעה 2 - שוטר]", True),
            (r"(?<![\u0590-\u05FF])[למובהכש]?באמי(?![\u0590-\u05FF])", "[עד תביעה 3 - שוטר]", True),
            (r"מוטי\s+חליבה|(?<![\u0590-\u05FF])[למובהכש]?חליבה(?![\u0590-\u05FF])", "[חוקר משטרה - ע.ת 9]", True),
            (r"צבי\s+שדה|העד\s+שדה", "[עד - קצין יחב\"מ]", True),
            (r"קריית\s+שמונה|קרית\s+שמונה", "[עיר המקרה / בית המשפט]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?נצרת(?![\u0590-\u05FF])", "[עיר סמוכה / בית המשפט]", True),
            (r"קארין\s+ג['׳]ובאני", "[מקלידה]", True),
        ],
        "forbidden_regex": [
            r"33913-10-21",
            r"713696/2021",
            r"307491332",
            r"(?<![\u0590-\u05FF])הגר(?![\u0590-\u05FF])",
            r"(?<![\u0590-\u05FF])אגר(?![\u0590-\u05FF])",
            r"מרגלית",
            r"אבול",
            r"פסטרנק",
            r"גופר",
            r"תולסן",
            r"ג['׳]?ע['׳]?יה",
            r"קריית\s+שמונה|קרית\s+שמונה",
            r"גילוי נאות",
            r"ציר הזמן",
            r"הוגש ערעור",
        ],
    },
    "case_E": {
        "real_cid": "48754-10-20",
        "alias_cid": 'ת"א ה-500',
        "cutoff_date": datetime.date(2025, 4, 19),
        "title_desc": "תביעה אזרחית כספית וחוזית מסחרית בין חברת קבלנות ראשית לבין קבלן משנה בתחום עבודות זכוכית ומקלחונים",
        "extra_notes": [
            "- **הערת שלמות הפרוטוקול:** עומד לרשות הסימולציה **100% מפרוטוקול ההוכחות המוקלט המלא** מיום `24.09.2024` (החלטת אישור תמלול מיום `08.10.2024`, `161,177` תווים, חקירות נגדיות וחוזרות של 5 עדים והוראות סיכומים), בנוסף ל-`17` החלטות קדם-משפט וניהול התיק עד `08.01.2025`."
        ],
        "patterns": [
            (r'ת["״]א\s+48754-10-20|48754-10-20', 'ת"א ה-500', True),
            (r"050-2011312|08-6571931", "[טלפון]", True),
            (r"אלקטרה\s+דנקו\s+בע[\"״]מ|אלקטרה\s+דנקו|(?<![\u0590-\u05FF])[מבלהוכש]?(?:אלקטרה|דנקו)(?![\u0590-\u05FF])", "[התובעת - קבלן ראשי]", True),
            (r"(?:ע\.?ת/?5\s+)?(?:מר\s+)?(?:שבירו\s+יאיר|יאיר\s+שבירו)|(?:העד\s+)?מר\s+שבירו(?![\u0590-\u05FF])", "[עד 5 - נציג הנתבעת]", True),
            (r"שבירו\s+אופק\s+ב?זכוכית\s+חולון\s+בע[\"״]מ|שבירו\s+אופק\s+ב?זכוכית|שבירו\s+אופק|(?<![\u0590-\u05FF])(?:כש|וב|ול|ומ|וה|וש|[מבלהוכש])?שבירו(?![\u0590-\u05FF])", "[הנתבעת - קבלן הזכוכית]", True),
            (r"מלונות\s+דן|מלון\s+דן", "[המזמינה - רשת המלונות]", True),
            (r"דן\s+סעדון|כב[׳']\s*הש[׳']\s*סעדון|השופט\s+סעדון|(?<![\u0590-\u05FF])[למובהכש]?סעדון(?![\u0590-\u05FF])", "[השופט היושב בדין]", True),
            (r"דורית\s+קוברסקי|(?<![\u0590-\u05FF])[למובהכש]?קוברסקי(?![\u0590-\u05FF])", "[שופטת קדם משפט]", True),
            (r"קשת\s+לבל|עוה[\"״:]?ד\s+לבל|עו[\"״:]?ד\s+לבל|מר\s+לבל|(?<![\u0590-\u05FF])[למובהכש]?לבל(?![\u0590-\u05FF])", '[ב"כ התובעת]', True),
            (r"גיא\s+פן|עור(?:ך|כת)\s+הדין\s+גיא\s+פן|עו[\"״:]?ד\s+(?:גיא\s+)?פן|מר\s+פן", '[ב"כ הנתבעת]', True),
            (r"רון\s+פדרמן|(?<![\u0590-\u05FF])[למובהכש]?פדרמן(?![\u0590-\u05FF])", "[עד תביעה 1 - נציג המזמינה]", True),
            (r"גלית\s+חכם\s+דהן|חכם\s+דהן", "[עדת תביעה 2 - נציגת התובעת]", True),
            (r"ערן\s+ענבר|(?<![\u0590-\u05FF])[למובהכש]?ענבר(?![\u0590-\u05FF])", "[עד תביעה 3 - מהנדס/מפקח]", True),
            (r"יצחק\s+אלבר|(?<![\u0590-\u05FF])[למובהכש]?אלבר(?![\u0590-\u05FF])", "[עד 4 - נציג מקצועי]", True),
            (r"(?<![\u0590-\u05FF])[למובהכש]?לנדמן(?![\u0590-\u05FF])", "[גורם קבלני קודם]", True),
            (r"(?:המהנדס\s+)?לוטן|דוד\s+קלינגר|עמית\s+רוט", "[מומחה ביהמ\"ש]", True),
            (r"תל\s*אביב\s*[-\s]*יפו", "[בית משפט השלום]", True),
        ],
        "forbidden_regex": [
            r"48754-10-20",
            r"אלקטרה",
            r"דנקו",
            r"שבירו",
            r"סעדון",
            r"קוברסקי",
            r"לבל",
            r"גיא\s+פן|עו[\"״]ד\s+פן|מר\s+פן",
            r"פדרמן",
            r"חכם\s+דהן",
            r"ענבר",
            r"אלבר",
            r"לנדמן",
            r"מלונות?\s+דן",
            r"גילוי נאות",
            r"ציר הזמן",
            r"הוגש ערעור",
        ],
    },
    "case_F": {
        "real_cid": "70182-09-24",
        "alias_cid": 'ת"פ ו-600',
        "cutoff_date": datetime.date(2025, 7, 19),
        "title_desc": "הליך פלילי בגין עבירות תקיפה במשפחה ושיבוש הליכים (כותרת ניטרלית)",
        "extra_notes": [
            "- **הערת שלמות הפרוטוקול:** עומד לרשות הסימולציה **100% מפרוטוקול ההוכחות המוקלט המלא** מיום `25.03.2025` (`87,336` תווים, מתחילת פרשת התביעה ועד סיום פרשת ההגנה והקביעה להגשת סיכומים), בנוסף ל-`5` החלטות ביניים (`23.12.2024` עד `15.07.2025`)."
        ],
        "patterns": [
            (r'ת["״]פ\s+70182-09-24|70182-09-24', 'ת"פ ו-600', True),
            (r"311889513", '[ת"ז]', False),
            (r"כ[\"״]ה\s+זהר\s+דולב\s+להמן|כב[\'׳]\s*השופטת\s+זהר\s+דולב\s+להמן|זהר\s+דולב\s+להמן|דולב\s+להמן", "[השופטת היושבת בדין]", True),
            (r"ענבל\s+וקנין\s+הרשטיין|וקנין\s+הרשטיין", "[שופטת בימ\"ש למשפחה]", True),
            (r"מיכאל\s+שיין|(?<![\u0590-\u05FF])[מבלהוכש]?(?:מיכאל|מיכאלי)(?![\u0590-\u05FF])", "[הנאשם]", True),
            (r"אלי\s+גר", "[אבי הנאשם]", True),
            (r"מריה\s+שיין|(?<![\u0590-\u05FF])[מבלהוכש]?מריה(?![\u0590-\u05FF])", "[המתלוננת - גרושתו]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?שיין(?![\u0590-\u05FF])", "[הנאשם/שם משפחה]", True),
            (r"יוליה\s+זורבין|(?<![\u0590-\u05FF])(?:שכש|וכש|כש|וב|ול|ומ|וה|וש|[מבלהוכש])?(?:יוליה|יולה|זורבין)(?![\u0590-\u05FF])", "[עדת תביעה 1]", True),
            (r"(?<![\u0590-\u05FF])[למובהכש]?טריגר(?![\u0590-\u05FF])", "[מכר / צד ג']", True),
            (r"אריאל\s+סטרול|(?<![\u0590-\u05FF])[למובהכש]?סטרול(?![\u0590-\u05FF])", '[ב"כ המאשימה]', True),
            (r"גיל\s+בראור|(?<![\u0590-\u05FF])[למובהכש]?בראור(?![\u0590-\u05FF])", "[סנגור א']", True),
            (r"אילנה\s+קרובצקי|(?<![\u0590-\u05FF])[למובהכש]?(?:אילנה|קרובצקי)(?![\u0590-\u05FF])", "[סנגור ב']", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?אשדוד(?![\u0590-\u05FF])", "[עיר האירוע]", True),
            (r"(?<![\u0590-\u05FF])(?:כש|וב|ול|ומ|וה|וש|[מבלהוכש])?רוגוזין(?![\u0590-\u05FF])", "[רחוב האירוע]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?אשקלון(?![\u0590-\u05FF])", "[בית משפט השלום]", True),
            (r"(?<![\u0590-\u05FF])[מבלהוכש]?חולון(?![\u0590-\u05FF])", "[עיר סמוכה]", True),
            (r"ענבר\s+גבאי", "[מקלידה]", True),
        ],
        "forbidden_regex": [
            r"70182-09-24",
            r"311889513",
            r"שיין",
            r"דולב\s+להמן",
            r"זורבין|יוליה",
            r"סטרול",
            r"בראור",
            r"קרובצקי",
            r"אשדוד",
            r"רוגוזין",
            r"אשקלון",
            r"וקנין\s+הרשטיין",
            r"גילוי נאות",
            r"ציר הזמן",
            r"הוגש ערעור",
        ],
    },
}


def build_case(ck, items):
    cfg = CASE_CONFIGS[ck]
    out_dir = os.path.join(CASES_DIR, ck, "blind_inputs")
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
            sittings.append((it["date"], f"פרוטוקול הוכחות/דיון מוקלט ({it['chars']} תווים)"))
            parts = split_text_to_byte_limited_parts(clean, max_bytes=34000)
            for pi, ptxt in enumerate(parts, start=1):
                fname = f"protocol_{it['date']}_part{pi:02d}.txt"
                fpath = os.path.join(out_dir, fname)
                with open(fpath, "w", encoding="utf-8") as f:
                    f.write(ptxt)
                warn_total += len(check_forbidden(ptxt, forbidden, f"{ck}/{fname}"))
                manifest_rows.append((fname, len(ptxt.encode("utf-8")), f"פרוטוקול מיום {it['date']} (חלק {pi}/{len(parts)})"))
        else:
            dec_blocks.append(f"=== החלטת ביניים מיום {it['date']} ===\n{clean.strip()}\n")

    if dec_blocks:
        dec_full = "\n".join(dec_blocks)
        if len(dec_full.encode("utf-8")) <= 38000:
            dec_path = os.path.join(out_dir, "decisions_pre_verdict.txt")
            with open(dec_path, "w", encoding="utf-8") as f:
                f.write(dec_full)
            warn_total += len(check_forbidden(dec_full, forbidden, f"{ck}/decisions_pre_verdict.txt"))
            manifest_rows.append(("decisions_pre_verdict.txt", len(dec_full.encode("utf-8")), f"{len(dec_blocks)} החלטות ביניים מוקדמות (<= {cfg['cutoff_date'].isoformat()})"))
        else:
            dparts = split_text_to_byte_limited_parts(dec_full, max_bytes=34000)
            for di, dtxt in enumerate(dparts, start=1):
                fname = f"decisions_pre_verdict_part{di:02d}.txt"
                with open(os.path.join(out_dir, fname), "w", encoding="utf-8") as f:
                    f.write(dtxt)
                warn_total += len(check_forbidden(dtxt, forbidden, f"{ck}/{fname}"))
                manifest_rows.append((fname, len(dtxt.encode("utf-8")), f"החלטות ביניים מוקדמות (חלק {di}/{len(dparts)})"))

    cutoff = cfg["cutoff_date"]
    manifest_lines = [
        f"# מפרט חומרי התיק העיוור: {cfg['alias_cid']}",
        "",
        f"- **תיאור כללי:** {cfg['title_desc']}",
        f"- **מועד חיתוך מחייב (טרם פסק הדין):** `{cutoff.isoformat()}` (כל החומרים שלהלן הופקו לפני מתן הכרעת/פסק הדין ולא נכללה שום אינדיקציה לתוצאה)",
        "- **הערה מתודולוגית:** שמות הצדדים, העדים המזוהים, השופטים, באי-הכוח ומספרי התיק האמיתיים הוחלפו בכינויים אחידים כדי להבטיח סימולציה משפטית עיוורת לחלוטין על בסיס הראיות והפרוטוקולים בלבד.",
    ] + cfg.get("extra_notes", []) + [
        "",
        "## ישיבות הוכחות הכלולות בתיקייה זו",
    ]
    for ds, st in sittings:
        manifest_lines.append(f"- `{ds}`: {st}")
    manifest_lines += ["", "## רשימת הקבצים לקריאה מלאה בתיקייה זו"]
    for fn, sz, desc in manifest_rows:
        manifest_lines.append(f"- `{fn}` ({sz} bytes): {desc}")
    manifest_lines.append("- `prior_precedents.md`: תקדימי בית המשפט העליון שקדמו למועד החיתוך והלכות היסוד הרלוונטיות")

    manifest_txt = "\n".join(manifest_lines).replace("\u2014", "-") + "\n"
    with open(os.path.join(out_dir, "MANIFEST.md"), "w", encoding="utf-8") as f:
        f.write(manifest_txt)

    print(f"DONE {ck} ({cfg['alias_cid']}): {len(manifest_rows)} input files | warnings={warn_total}", flush=True)
    return warn_total


def main():
    with open(META_PATH, "r", encoding="utf-8") as f:
        meta = json.load(f)
    tot_w = 0
    for ck in ("case_D", "case_E", "case_F"):
        tot_w += build_case(ck, meta[ck])
    if tot_w > 0:
        raise RuntimeError(f"Leakage check failed with {tot_w} warnings!")
    print("ALL BATCH 2 BLIND INPUTS CLEAN (0 warnings, 0 em-dashes).", flush=True)


if __name__ == "__main__":
    main()
