"""Build site/data JSON bundles and copy full extracted texts for the static GitHub Pages archive."""

import html
import json
import os
import re
import shutil
import sys
import markdown

ROOT = r"d:\netanyahu_trails"
CATALOG_PATH = os.path.join(ROOT, "catalog", "catalog.json")
SITE_DIR = os.path.join(ROOT, "site")
SITE_DATA_DIR = os.path.join(SITE_DIR, "data")
SITE_TEXTS_DIR = os.path.join(SITE_DATA_DIR, "texts")

RELEASE_TAGS = {
    "01_pleadings": "pdfs-01-pleadings",
    "02_district_decisions": "pdfs-02-district-decisions",
    "03_supreme_decisions": "pdfs-03-supreme-decisions",
    "04_protocols_summary": "pdfs-04-protocols-summary",
    "05_protocols_verbatim": "pdfs-05-protocols-verbatim",
    "06_official_exhibits": "pdfs-06-official-exhibits",
}

CATEGORY_LABELS = {
    "01_pleadings": "כתבי טענות ובקשות",
    "02_district_decisions": "החלטות מחוזי",
    "03_supreme_decisions": "החלטות עליון",
    "04_protocols_summary": "פרוטוקולים מסכמים",
    "05_protocols_verbatim": "תמליל פרוטוקול מוקלט",
    "06_official_exhibits": "מוצג / נספח רשמי",
}

GENERIC_TITLES = {
    "",
    "בקשה בתיק",
    "בקשה",
    "תגובה/תשובה",
    "תגובה לבקשה",
    "תשובה לבקשה",
    "החלטה",
    "פרוטוקול",
    "מוצג",
    "מסמך",
    "מסמכים",
    "אחר",
    "הודעה",
    "הודעה בתיק",
    "כתב טענות",
}

HEX_TITLE_RX = re.compile(r"^[0-9a-f_\-]{16,}$", re.I)
LINE_PREFIX_RX = re.compile(r"^\[L\d+\]\s*")
HEADER_LINE_RX = re.compile(r"^===\s*(?:DOC_ID:|PDF_PAGE=)")

BOILERPLATE_LINE_RX = re.compile(
    r"^(?:"
    r"בבית המשפט|בית המשפט|"
    r"לפני כב|בפני כב|כבוד השופט|"
    r"ת\.?פ\.?\s*67104|67104-01-20|8489-05-26|"
    r"מדינת ישראל|באמצעות פרקליטות|"
    r"המאשימה|הנאשם|הנאשמים|המבקש|המבקשת|המשיב|המשיבה|העותר|"
    r"[-–—\s]*נ\s*ג\s*ד[-–—\s]*|"
    r"טל'?[:\s]|פקס[:\s]|רחוב |מרח'? |שד'? |תל[- ]אביב|ירושלים \d|"
    r"\d+\.\s*(?:בנימין נתניהו|שאול אלוביץ|איריס אלוביץ|ארנון מוזס)|"
    r"באמצעות עוה\"?ד|באמצעות ב\"?כ|וכן באמצעות|ב\"?כ|"
    r"עמוד \d+ מתוך|\d{1,3}$|"
    r".*Powered by www\.myfax|.*myfax\.co\.il|"
    r"[^א-ת]*עו\"?ד\b|צור;\s*עו\"?ד|דקלה סירקיס|כרמל בן|נועה מילשטיין|אביחי יהוסף|"
    r"המשפט$|בירושלים$|בפני:$"
    r")",
    re.I,
)

PLEADING_HEADING_RX = re.compile(
    r"^(?:בקשה|בקשת|תגובה|תגובת|תשובה|תשובת|הודעה|הודעת|החלטה|פסק\s*דין|"
    r"הכרעת\s*דין|גזר\s*דין|כתב\s*אישום|רשימת|טיעון|סיכום|נימוקי|צו|"
    r"בעניין:|הנדון:)"
)

HEBREW_CHARS_RX = re.compile(r"[\u0590-\u05FF]")


def repair_brackets(s: str) -> str:
    if not s or not any(c in s for c in "()[]{}"):
        return s
    chars = list(s)
    for open_ch, close_ch, allow_list_marker in [("(", ")", True), ("[", "]", False), ("{", "}", False)]:
        norm = []
        inv = []
        for i, ch in enumerate(chars):
            if ch == open_ch:
                if inv:
                    j = inv.pop()
                    chars[j] = open_ch
                    chars[i] = close_ch
                else:
                    norm.append(i)
            elif ch == close_ch:
                if norm:
                    norm.pop()
                else:
                    if allow_list_marker:
                        prev_ch = chars[i - 1] if i > 0 else " "
                        prev2_ch = chars[i - 2] if i > 1 else " "
                        next_ch = chars[i + 1] if i + 1 < len(chars) else " "
                        if prev_ch.isalnum() and (i == 1 or not prev2_ch.isalnum()) and next_ch.isspace():
                            continue
                    inv.append(i)
    return "".join(chars)


def clean_text_unit(raw: str) -> str:
    if not raw:
        return ""
    s = str(raw)
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u00ad\u200b\u200e\u200f\u202a-\u202e\ufeff]", "", s)
    s = re.sub(r"[\uf0b7\uf0a7]", "• ", s)
    s = re.sub(r"[\ue000-\uf8ff]", "", s)
    s = re.sub(r"<\s*#\d+#\s*>", " ", s)
    s = s.replace("\u2014", "-")

    s = repair_brackets(s)
    s = re.sub(r"(^|[^\u05D0-\u05EA])תייפ(?=\s*\d)", r'\1ת"פ', s)
    s = re.sub(r"(^|[^\u05D0-\u05EA])עוהייד(?=[^\u05D0-\u05EA]|$)", r'\1עוה"ד', s)
    s = re.sub(r"(^|[^\u05D0-\u05EA])עוייד(?=[^\u05D0-\u05EA]|$)", r'\1עו"ד', s)
    s = re.sub(r"(^|[^\u05D0-\u05EA])בייכ(?=[^\u05D0-\u05EA]|$)", r'\1ב"כ', s)
    s = re.sub(r"(^|[^\u05D0-\u05EA])טלי(?=\s*0(?:[23489]|5\d|7\d)-)", r"\1טל'", s)
    s = re.sub(
        r'(^|[^\u05D0-\u05EA])(כב|מרח|רח|טל|פקס|עמ|סע|ח"כ|ד"ר|פרופ|רפ"ק|סנ"צ|תנ"צ|נצ"מ|רנ"צ)\s+\'(?=[\u05D0-\u05EA0-9:])',
        r"\1\2' ",
        s,
    )
    s = re.sub(r"([\(\[\{])\s+", r"\1", s)
    s = re.sub(r"\s+\.\s*([\)\]\}])", r"\1.", s)
    s = re.sub(r"\s+([\)\]\}])", r"\1", s)
    s = re.sub(r"([\)\]\}])(?=[\u05D0-\u05EAA-Za-z0-9])", r"\1 ", s)
    s = re.sub(r"([\u05D0-\u05EA])([\(\[])(?=[\u05D0-\u05EA]{2,})", r"\1 \2", s)
    s = re.sub(r'([\u05D0-\u05EA"״׳\'])-,\s*(\d{4})', r"\1-\2", s)
    s = re.sub(r"\s+([,.;:?!])", r"\1", s)
    s = re.sub(r"([,;])(?=[\u05D0-\u05EAA-Za-z0-9])", r"\1 ", s)
    s = re.sub(r"([^0-9]):(?=[\u05D0-\u05EAA-Za-z])", r"\1: ", s)
    s = re.sub(r"([\u05D0-\u05EA]{2,})\.(?=[\u05D0-\u05EA]{2,})", r"\1. ", s)
    s = re.sub(r"([\u05D0-\u05EA])(\d)", r"\1 \2", s)
    s = re.sub(r"([\u05D0-\u05EA])-\s+([\u05D0-\u05EA])", r"\1-\2", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def format_he_date(date_str: str) -> str:
    if not date_str or date_str == "0000-00-00" or len(date_str) < 10:
        return ""
    y, m, d = date_str[:4], date_str[5:7], date_str[8:10]
    return f"{d}.{m}.{y}"


def clean_text_lines(txt_path: str, max_lines: int = 260) -> list[str]:
    lines = []
    with open(txt_path, encoding="utf-8", errors="replace") as f:
        for i, raw in enumerate(f):
            if i >= max_lines:
                break
            s = raw.strip()
            if not s or HEADER_LINE_RX.match(s):
                continue
            s = LINE_PREFIX_RX.sub("", s).strip()
            if s:
                lines.append(s)
    # Reflow word-per-line PDF extraction if majority of lines are single short tokens
    if len(lines) >= 20:
        short_cnt = sum(1 for ln in lines[:40] if len(ln) <= 14 and " " not in ln)
        if short_cnt >= len(lines[:40]) * 0.55:
            joined = " ".join(lines)
            lines = [p.strip() for p in re.split(r"(?<=[.!?])\s+(?!\d)", joined) if p.strip()]
    return lines


def derive_title_and_snippet(doc: dict) -> tuple[str, str]:
    raw_title_orig = (doc.get("title_he") or "").strip()
    is_hex = bool(HEX_TITLE_RX.match(raw_title_orig))
    is_generic = is_hex or (raw_title_orig in GENERIC_TITLES)
    cat_key = doc["category"]
    date_he = format_he_date(doc.get("date", ""))
    witness = re.sub(r"\s+", " ", (doc.get("witness_hint") or "")).strip(" -–—:;,\t\r\n")

    lines = clean_text_lines(doc["txt_path"], max_lines=260)
    meaningful = []
    heading_candidate = ""

    for ln in lines:
        if len(ln) < 5:
            continue
        if BOILERPLATE_LINE_RX.match(ln) or re.match(r"^[;:\-\s]*פקס", ln):
            continue
        if re.search(r"מנחם בגין|וייצמן\s*2|הארבעה\s*28|באמצעות פרקליטות|טלפון|פקס|תל[- ]אביב\s*64|\bהמאשימה\b|\bהנאשמים\b|ז'ק חן|נוית נגב|עמית חדד|סירקיס|מיכל רוזן|שאול אלוביץ|איריס אלוביץ|ארנון מוזס|בפני:\s*כב|0\d-\d{6,}", ln):
            continue
        if re.match(r"^(?:מרחוב|ת\"ד|מיקוד|\d{2,3}-\d{6,})", ln):
            continue
        if not HEBREW_CHARS_RX.search(ln):
            continue
        # Skip broken attorney-list continuations
        if ";" in ln and "עו\"ד" in ln:
            continue

        if not heading_candidate and 10 <= len(ln) <= 130 and PLEADING_HEADING_RX.match(ln):
            if "ת\"פ" not in ln and "מנחם בגין" not in ln:
                heading_candidate = ln

        meaningful.append(ln)
        if len(" ".join(meaningful)) >= 320 and heading_candidate:
            break

    if not meaningful:
        meaningful = [ln for ln in lines if len(ln) >= 8 and HEBREW_CHARS_RX.search(ln) and not BOILERPLATE_LINE_RX.match(ln)][:5]

    if cat_key == "05_protocols_verbatim" and (is_generic or raw_title_orig in ("פרוטוקול", "פרוטוקול הדיון הוקלט")):
        if date_he:
            display_title = f"תמליל דיון מיום {date_he}"
        else:
            src = (doc.get("sources") or [doc["doc_id"]])[0]
            display_title = f"תמליל דיון ({src})"
        if witness and len(witness) > 3 and "העדרו" not in witness:
            display_title += f" - {witness[:45]}"
    elif is_hex:
        if heading_candidate:
            display_title = heading_candidate
        elif meaningful and len(meaningful[0]) >= 12:
            first_he = meaningful[0]
            display_title = first_he[:95] + ("…" if len(first_he) > 95 else "")
        else:
            cat_lbl = CATEGORY_LABELS.get(cat_key, "מסמך רשמי")
            src = (doc.get("sources") or [doc["doc_id"]])[0]
            display_title = f"{cat_lbl} ({src})"
    elif is_generic:
        if heading_candidate and heading_candidate != raw_title_orig:
            display_title = heading_candidate[:110] + ("…" if len(heading_candidate) > 110 else "")
        elif meaningful and len(meaningful[0]) >= 14:
            first_he = meaningful[0]
            display_title = first_he[:95] + ("…" if len(first_he) > 95 else "")
        elif raw_title_orig and date_he:
            display_title = f"{raw_title_orig} ({date_he})"
        else:
            display_title = raw_title_orig or CATEGORY_LABELS.get(cat_key, doc["doc_id"])
    elif raw_title_orig:
        display_title = raw_title_orig
    else:
        display_title = CATEGORY_LABELS.get(cat_key, doc["doc_id"])

    display_title = clean_text_unit(re.sub(r"\s+", " ", display_title).strip(" -–—:"))
    snippet_text = clean_text_unit(" ".join(meaningful))
    if len(snippet_text) > 220:
        snippet_text = snippet_text[:217].rsplit(" ", 1)[0] + "…"

    return display_title, snippet_text


def build_source_lookup(docs: list[dict]) -> tuple[set[str], dict[str, str], dict[str, str]]:
    valid_ids = set()
    src_to_id = {}
    id_to_title = {}
    for d in docs:
        did = d["doc_id"]
        valid_ids.add(did)
        id_to_title[did] = d.get("display_title") or d.get("title_he") or did
        for src in d.get("sources") or []:
            if src not in src_to_id:
                src_to_id[src] = did
    return valid_ids, src_to_id, id_to_title


def render_markdown_with_citations(
    md_path: str,
    valid_ids: set[str],
    src_to_id: dict[str, str],
    id_to_title: dict[str, str],
) -> dict:
    with open(md_path, encoding="utf-8") as f:
        raw_md = f.read()

    html_out = markdown.markdown(
        raw_md,
        extensions=["tables", "fenced_code", "sane_lists"],
        output_format="html5",
    )

    # 1. Rewrite local file:///.../extracted_text/<doc_id>.txt links into interactive doc chips
    ext_link_rx = re.compile(
        r'<a\s+href="file:///d:/netanyahu_trails/extracted_text/([A-Za-z0-9_\-]+)\.txt"([^>]*)>(.*?)</a>',
        re.I | re.S,
    )

    def repl_ext_link(m):
        doc_id = m.group(1)
        label = m.group(3)
        title = html.escape(id_to_title.get(doc_id, doc_id))
        return (
            f'<a href="#doc/{doc_id}" class="cite-chip" data-doc-id="{doc_id}" '
            f'title="פתיחת המסמך המקורי: {title}">{label}</a>'
        )

    html_out = ext_link_rx.sub(repl_ext_link, html_out)

    # 2. Rewrite cross-document markdown links (HAKRAAT_DIN.md, GEZER_DIN.md, etc.)
    internal_routes = {
        "HAKRAAT_DIN.md": "#verdict/hakraa",
        "GEZER_DIN.md": "#verdict/gezer",
        "PSAK_DIN_COMPLETE.md": "#verdict/complete",
        "MISSING_REPORT.md": "#transparency",
        "CATALOG.md": "#archive",
        "analysis/preliminary/synthesis.md": "#syntheses/preliminary",
        "analysis/case_4000/synthesis.md": "#syntheses/case_4000",
        "analysis/case_2000/synthesis.md": "#syntheses/case_2000",
        "analysis/case_1000/synthesis.md": "#syntheses/case_1000",
    }
    file_other_rx = re.compile(
        r'<a\s+href="file:///d:/netanyahu_trails/([^"]+)"([^>]*)>(.*?)</a>',
        re.I | re.S,
    )

    def repl_other_file(m):
        rel = m.group(1).replace("\\", "/")
        label = m.group(3)
        for key, target in internal_routes.items():
            if rel.endswith(key):
                return f'<a href="{target}" class="internal-route-link">{label}</a>'
        return f'<span class="doc-ref-label" title="{html.escape(rel)}">{label}</span>'

    html_out = file_other_rx.sub(repl_other_file, html_out)

    # 3. Linkify bare doc_ids & short source codes (tg_XXXX, sb_dec_XXX, sb_ugc_XXXX) OUTSIDE existing tags
    doc_id_or_src_rx = re.compile(
        r"(<code>)?\b("
        r"(?:\d{4}-\d{2}-\d{2}__(?:plead|dist_dec|sup_dec|proto_sum|proto_verb|exhibit)__[A-Za-z0-9_]+)"
        r"|(?:(?:tg|sb_dec|sb_ugc)_\d+)"
        r")\b(</code>)?"
    )

    parts = re.split(r"(<a\b[^>]*>.*?</a>|<[^>]+>)", html_out, flags=re.S | re.I)
    out_parts = []
    inside_a = False
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            out_parts.append(part)
            continue

        def repl_token(tm):
            code_open = tm.group(1) or ""
            tok = tm.group(2)
            code_close = tm.group(3) or ""
            if tok in valid_ids:
                doc_id = tok
            elif tok in src_to_id:
                doc_id = src_to_id[tok]
            else:
                return tm.group(0)
            title = html.escape(id_to_title.get(doc_id, doc_id))
            return (
                f'<a href="#doc/{doc_id}" class="cite-chip cite-chip--inline" '
                f'data-doc-id="{doc_id}" title="פתיחת המסמך המקורי: {title}">'
                f"{code_open}{tok}{code_close}</a>"
            )

        # Wait: code_open/code_close wouldn't be in non-tag part because tags were split above!
        # So also handle <code>doc_id</code> patterns cleanly after reassembly if needed.
        out_parts.append(doc_id_or_src_rx.sub(repl_token, part))

    html_out = "".join(out_parts)

    # Handle <code>tg_XXXX</code> or <code>2026-...</code> NOT already inside <a ...>...</a>
    code_wrapped_rx = re.compile(
        r"(<a\b[^>]*>.*?</a>)|<code>\s*("
        r"(?:\d{4}-\d{2}-\d{2}__(?:plead|dist_dec|sup_dec|proto_sum|proto_verb|exhibit)__[A-Za-z0-9_]+)"
        r"|(?:(?:tg|sb_dec|sb_ugc)_\d+)"
        r")\s*</code>",
        re.S | re.I,
    )

    def repl_code_wrapped(m):
        if m.group(1):
            return m.group(1)
        tok = m.group(2)
        doc_id = tok if tok in valid_ids else src_to_id.get(tok)
        if not doc_id:
            return m.group(0)
        title = html.escape(id_to_title.get(doc_id, doc_id))
        return (
            f'<a href="#doc/{doc_id}" class="cite-chip cite-chip--inline" '
            f'data-doc-id="{doc_id}" title="פתיחת המסמך המקורי: {title}"><code>{tok}</code></a>'
        )

    html_out = code_wrapped_rx.sub(repl_code_wrapped, html_out)

    # 4. Inject deterministic section IDs on h2/h3 and extract TOC
    toc = []
    sec_counter = [0]

    def repl_heading(hm):
        tag = hm.group(1).lower()
        attrs = hm.group(2) or ""
        inner = hm.group(3)
        sec_counter[0] += 1
        sid = f"sec-{sec_counter[0]}"
        plain = re.sub(r"<[^>]+>", "", inner).strip().replace("\u2014", "-")
        toc.append({"id": sid, "level": int(tag[1]), "text": plain})
        return f'<{tag} id="{sid}"{attrs}>{inner}</{tag}>'

    html_out = re.sub(r"<(h[23])([^>]*)>(.*?)</\1>", repl_heading, html_out, flags=re.S | re.I)
    html_out = html_out.replace("\u2014", "-")

    return {"html": html_out, "toc": toc}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    os.makedirs(SITE_DATA_DIR, exist_ok=True)
    os.makedirs(SITE_TEXTS_DIR, exist_ok=True)

    with open(CATALOG_PATH, encoding="utf-8") as f:
        catalog = json.load(f)

    docs = catalog["documents"]
    web_docs = []
    copied = 0

    for doc in docs:
        doc_id = doc["doc_id"]
        src_txt = doc["txt_path"]
        dst_txt = os.path.join(SITE_TEXTS_DIR, f"{doc_id}.txt")
        if not os.path.exists(dst_txt) or os.path.getsize(dst_txt) != os.path.getsize(src_txt):
            shutil.copy2(src_txt, dst_txt)
            copied += 1

        display_title, snippet = derive_title_and_snippet(doc)
        doc["display_title"] = display_title
        cat_key = doc["category"]
        date_val = doc.get("date", "0000-00-00")
        year_val = date_val[:4] if date_val and date_val != "0000-00-00" else "0000"

        web_docs.append(
            {
                "doc_id": doc_id,
                "date": date_val,
                "year": year_val,
                "category": cat_key,
                "category_label": CATEGORY_LABELS.get(cat_key, cat_key),
                "display_title": display_title.replace("\u2014", "-"),
                "raw_title": doc.get("title_he", "").replace("\u2014", "-"),
                "snippet": snippet.replace("\u2014", "-"),
                "witness_hint": (doc.get("witness_hint") or "").strip().replace("\u2014", "-"),
                "pages": doc.get("pages", 0),
                "proto_page_start": doc.get("proto_page_start"),
                "proto_page_end": doc.get("proto_page_end"),
                "closed_doors_notice": bool(doc.get("closed_doors_notice", False)),
                "size_bytes": doc.get("size_bytes", 0),
                "size_mb": round(doc.get("size_bytes", 0) / (1024 * 1024), 2),
                "total_chars": doc.get("total_chars", 0),
                "sources": doc.get("sources") or [],
                "sha256": doc.get("sha256", ""),
                "release_tag": RELEASE_TAGS[doc.get("release_category", cat_key)],
                "asset_name": f"{doc_id}.pdf",
            }
        )

    def sanitize_web(obj):
        if isinstance(obj, str):
            return obj.replace("\u2014", "-")
        if isinstance(obj, list):
            return [sanitize_web(x) for x in obj]
        if isinstance(obj, dict):
            return {k: sanitize_web(v) for k, v in obj.items()}
        return obj

    catalog_web = {
        "summary": sanitize_web(catalog["summary"]),
        "documents": web_docs,
    }
    with open(os.path.join(SITE_DATA_DIR, "catalog_web.json"), "w", encoding="utf-8") as f:
        json.dump(catalog_web, f, ensure_ascii=False, separators=(",", ":"))

    valid_ids, src_to_id, id_to_title = build_source_lookup(docs)

    md_sources = {
        "verdict_hakraa": os.path.join(ROOT, "verdict", "HAKRAAT_DIN.md"),
        "verdict_gezer": os.path.join(ROOT, "verdict", "GEZER_DIN.md"),
        "verdict_complete": os.path.join(ROOT, "verdict", "PSAK_DIN_COMPLETE.md"),
        "axis_preliminary": os.path.join(ROOT, "analysis", "preliminary", "synthesis.md"),
        "axis_4000": os.path.join(ROOT, "analysis", "case_4000", "synthesis.md"),
        "axis_2000": os.path.join(ROOT, "analysis", "case_2000", "synthesis.md"),
        "axis_1000": os.path.join(ROOT, "analysis", "case_1000", "synthesis.md"),
        "missing_report": os.path.join(ROOT, "catalog", "MISSING_REPORT.md"),
    }

    legal_content = {}
    for key, mp in md_sources.items():
        legal_content[key] = render_markdown_with_citations(mp, valid_ids, src_to_id, id_to_title)

    with open(os.path.join(SITE_DATA_DIR, "legal_content.json"), "w", encoding="utf-8") as f:
        json.dump(legal_content, f, ensure_ascii=False)

    # Create .nojekyll so GitHub Pages serves everything cleanly without Jekyll processing
    with open(os.path.join(SITE_DIR, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")

    print(f"Copied/updated {copied} extracted text files into {SITE_TEXTS_DIR} (total {len(web_docs)}).")
    print(f"Wrote catalog_web.json and legal_content.json ({len(legal_content)} sections).")
    # Print a quick sample of derived titles for UUID docs
    for d in web_docs:
        if HEX_TITLE_RX.match(d["raw_title"]):
            print(f"  UUID title fixed: {d['doc_id']} -> {d['display_title'][:70]}")


if __name__ == "__main__":
    main()
