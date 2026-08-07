"""No-cache + auto-reload static server for live web-dev of the JS port (web/).

Two problems this solves:
  1. Plain http.server lets the browser cache ES modules, so edits to
     web/js/*.js don't show up on refresh -> everything is sent no-store.
  2. You still had to refresh manually -> this injects a tiny live-reload
     client into index.html that watches the server for file changes and
     reloads the page automatically when you save.

Nothing under web/ is modified on disk; the live-reload snippet is injected
on the fly only when serving index.html.

Usage: python3 .claude/devserver.py [port]   (default 8000)
"""
import http.server
import os
import sys
import time
from functools import partial

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web"))
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000

# Directories/files to watch for changes (skip the big assets tree — code only).
WATCH_DIRS = [os.path.join(ROOT, "js")]
WATCH_FILES = [os.path.join(ROOT, "index.html")]

LIVERELOAD_SNIPPET = b"""
<script>
(function () {
  function connect() {
    try {
      var es = new EventSource('/__livereload');
      es.onmessage = function (e) { if (e.data === 'reload') location.reload(); };
      es.onerror = function () { es.close(); setTimeout(connect, 800); };
    } catch (e) { setTimeout(connect, 800); }
  }
  connect();
})();
</script>
"""


def _max_mtime():
    latest = 0.0
    for f in WATCH_FILES:
        try:
            latest = max(latest, os.path.getmtime(f))
        except OSError:
            pass
    for d in WATCH_DIRS:
        for root, _dirs, files in os.walk(d):
            for name in files:
                try:
                    latest = max(latest, os.path.getmtime(os.path.join(root, name)))
                except OSError:
                    pass
    return latest


class DevHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Applied to normal file responses (the SSE path writes its own headers).
        if not getattr(self, "_sse", False):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        super().end_headers()

    def do_GET(self):
        if self.path.split("?")[0] == "/__livereload":
            return self._serve_livereload()
        if self.path in ("/", "/index.html"):
            return self._serve_index()
        return super().do_GET()

    def _serve_index(self):
        path = os.path.join(ROOT, "index.html")
        try:
            with open(path, "rb") as fh:
                body = fh.read()
        except OSError:
            self.send_error(404)
            return
        if b"</body>" in body:
            body = body.replace(b"</body>", LIVERELOAD_SNIPPET + b"</body>", 1)
        else:
            body += LIVERELOAD_SNIPPET
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_livereload(self):
        self._sse = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        baseline = _max_mtime()
        try:
            while True:
                time.sleep(0.4)
                if _max_mtime() > baseline:
                    self.wfile.write(b"data: reload\n\n")
                    self.wfile.flush()
                    return
                self.wfile.write(b": keepalive\n\n")  # comment line, keeps conn open
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return

    def log_message(self, *args):
        pass  # quiet


if __name__ == "__main__":
    handler = partial(DevHandler, directory=ROOT)
    httpd = http.server.ThreadingHTTPServer(("", PORT), handler)
    print(f"Dev server (no-cache + auto-reload) on http://localhost:{PORT}  serving {ROOT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
