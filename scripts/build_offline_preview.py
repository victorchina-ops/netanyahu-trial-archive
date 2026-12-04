"""Build an extract-and-open edition with local catalog, analysis and document texts."""

import argparse
import base64
import json
import re
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]

READ_ME = """ארכיון משפט נתניהו — מהדורה מקומית

חלצו את כל הקבצים לאותה תיקייה ופתחו את index.html בדפדפן.
הקטלוג, טקסט המסמכים, הניתוחים, התמונות והגופנים כלולים במהדורה.
קישורים לקובצי ה־PDF המקוריים ולמקורות חיצוניים דורשים חיבור לאינטרנט.

Netanyahu Trial Archive — offline edition

Extract the entire ZIP into one folder and open index.html in your browser.
The catalog, document texts, analysis, images and fonts are included.
Original PDF downloads and external sources require internet access.

If your browser restricts local files, run this command from the extracted folder:
    python -m http.server 8765 --bind 127.0.0.1
Then open http://127.0.0.1:8765/ on the same computer.
"""


def data_script(key, value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    encoded = encoded.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return f"window.ARCHIVE_LOCAL_DATA.receive({json.dumps(key)}, {encoded});\n"


def embed_fonts(path):
    # File-origin web font requests can be refused even when the font is local.
    css = path.read_text(encoding="utf-8")

    def as_data_url(match):
        font = path.parent / match["font"]
        encoded = base64.b64encode(font.read_bytes()).decode("ascii")
        return f'url("data:font/woff2;base64,{encoded}")'

    return re.sub(r"""url\(\s*['"]?(?P<font>[./a-zA-Z0-9_-]+\.woff2)['"]?\s*\)""", as_data_url, css)


def build(site, output):
    data = site / "data"
    catalog = json.loads((data / "catalog_web.json").read_bytes())
    expected = {doc["doc_id"] for doc in catalog["documents"]}
    available = {path.stem for path in (data / "texts").glob("*.txt")}
    if expected != available or len(expected) != len(catalog["documents"]):
        raise ValueError("Catalog IDs and document text files disagree.")

    index = (site / "index.html").read_text(encoding="utf-8")
    app_script = '<script src="./js/app.js'
    if index.count(app_script) != 1:
        raise ValueError("Could not locate the archive application entry point.")
    index = index.replace(app_script, '<script src="./js/offline-data.js"></script>\n  ' + app_script)

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        archive = Path(tmp, "archive.zip")
        with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=6) as bundle:
            bundle.writestr("index.html", index)
            bundle.writestr("README.txt", READ_ME)
            bundle.write(Path(__file__).with_name("offline-data.js"), "js/offline-data.js")
            for path in sorted(site.rglob("*")):
                if not path.is_file() or path == site / "index.html":
                    continue
                relative = path.relative_to(site)
                if path.suffix == ".woff2":
                    # Local font data is included in the stylesheet itself.
                    continue
                if path.suffix == ".css":
                    bundle.writestr(relative.as_posix(), embed_fonts(path))
                    continue
                if relative.parts[0] != "data":
                    bundle.write(path, relative.as_posix())
                    continue

                if path.suffix == ".json":
                    value = json.loads(path.read_bytes())
                elif path.suffix == ".txt" and relative.parts[1] == "texts":
                    value = path.read_bytes().decode("utf-8")
                else:
                    bundle.write(path, relative.as_posix())
                    continue
                key = path.relative_to(data).with_suffix("").as_posix()
                bundle.writestr(relative.with_suffix(".js").as_posix(), data_script(key, value))

        archive.replace(output)

    print(f"{output} ({output.stat().st_size:,} bytes, {len(expected)} document texts)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Destination ZIP file, outside the site directory")
    parser.add_argument("--site", type=Path, default=ROOT / "site", help="Static site directory")
    args = parser.parse_args()
    site = args.site.resolve()
    output = args.output.resolve()
    if site in output.parents:
        parser.error("Choose an output location outside the site directory.")
    build(site, output)
