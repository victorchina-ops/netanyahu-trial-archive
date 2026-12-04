"""Local development server serving site/ at / and releases_staging/ at /local-releases/."""

import argparse
import functools
import http.server
import io
import os
import posixpath
import socketserver
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE_DIR = os.path.join(ROOT, "site")
RELEASES_DIR = os.path.join(ROOT, "releases_staging")


class ArchiveHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".txt": "text/plain; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
        ".pdf": "application/pdf",
        ".md": "text/markdown; charset=utf-8",
    }

    def send_head(self):
        # Only this server knows whether it is serving a PDF mirror.
        if urllib.parse.urlsplit(self.path).path == "/js/config.js" and os.path.isdir(RELEASES_DIR):
            with open(os.path.join(SITE_DIR, "js", "config.js"), "rb") as config:
                body = config.read() + b'\nwindow.ARCHIVE_CONFIG.config.localPdfBase = "/local-releases";\n'
            self.send_response(200)
            self.send_header("Content-Type", self.extensions_map[".js"])
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return io.BytesIO(body)
        return super().send_head()

    def translate_path(self, path: str) -> str:
        parsed = urllib.parse.urlsplit(path)
        clean_path = posixpath.normpath(urllib.parse.unquote(parsed.path))
        if clean_path.startswith("/local-releases/"):
            rel = clean_path[len("/local-releases/") :].lstrip("/")
            base = os.path.abspath(RELEASES_DIR)
            candidate = os.path.abspath(os.path.join(base, *rel.split("/")))
            if candidate == base or candidate.startswith(base + os.sep):
                return candidate
            return os.path.join(base, "__forbidden__")

        rel = clean_path.lstrip("/")
        base = os.path.abspath(SITE_DIR)
        candidate = os.path.abspath(os.path.join(base, *rel.split("/"))) if rel else base
        if candidate == base or candidate.startswith(base + os.sep):
            return candidate
        return os.path.join(base, "__forbidden__")

    def log_message(self, format, *args):
        # Suppress noisy broken-pipe spam on fast navigations
        sys.stderr.write(f"[local-archive] {self.address_string()} - {format % args}\n")


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser(description="Serve the local trial archive site + PDFs.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    handler = functools.partial(ArchiveHandler, directory=SITE_DIR)
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Serving {SITE_DIR} at http://{args.host}:{args.port}/")
    print(f"Serving {RELEASES_DIR} at http://{args.host}:{args.port}/local-releases/")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
