#!/usr/bin/env python3
"""Local preview server so reports open in the browser from a clickable link.

    python3 serve.py <account_dir> [--open]   # ensure the server is running, print browser links
    python3 serve.py --stop                    # stop it
    python3 serve.py --status

Serves ~/dev/customers (the parent of the account folder) on http://127.0.0.1:8765.
Only the built outputs are reachable (<slug>/public/, <slug>/private/, <slug>/slides/).
account.json, aliases.json, sources/ and everything else return 404. It binds to
127.0.0.1, so nothing is exposed to the network. The server runs detached and keeps
running across sessions until stopped or the Mac restarts. `ensure()` restarts it when
needed.
"""
import http.server
import json
import os
import re
import signal
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

HOST, PORT = "127.0.0.1", int(os.environ.get("SFS_PORT", "8765"))
STATE = Path.home() / ".cache" / "se-current-future-state"
PIDFILE, LOGFILE = STATE / "serve.pid", STATE / "serve.log"
HEALTH = "/__sfs_health"
ALLOWED = re.compile(r"^/[A-Za-z0-9._-]+/(public|private|slides)/[^/]*$|^/[A-Za-z0-9._-]+/(public|private)/$")


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == HEALTH:
            body = json.dumps({"ok": True, "root": self.directory}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return
        if ".." in path or not ALLOWED.match(path):
            self.send_error(404, "Not available")
            return
        super().do_GET()

    def do_HEAD(self):
        self.do_GET()

    def list_directory(self, path):   # never list folders
        self.send_error(404, "Not available")
        return None

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")   # always show the latest build
        super().end_headers()

    def log_message(self, *a):
        pass


def running(root):
    try:
        with urllib.request.urlopen(f"http://{HOST}:{PORT}{HEALTH}", timeout=1) as r:
            return json.load(r).get("root") == str(root)
    except Exception:
        return False


def port_busy():
    with socket.socket() as s:
        return s.connect_ex((HOST, PORT)) == 0


def stop():
    if PIDFILE.exists():
        try:
            os.kill(int(PIDFILE.read_text()), signal.SIGTERM)
        except Exception:
            pass
        PIDFILE.unlink(missing_ok=True)


def ensure(root: Path) -> bool:
    """Start the server for `root` if it isn't already running. Returns True if it's up."""
    root = root.resolve()
    if running(root):
        return True
    if port_busy():          # our server for a different root, or something else on the port
        stop()
    STATE.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--run", str(root)],
                            stdout=open(LOGFILE, "a"), stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, start_new_session=True)
    PIDFILE.write_text(str(proc.pid))
    for _ in range(50):
        if running(root):
            return True
        import time; time.sleep(0.1)
    return False


def links(account_dir: Path):
    d = account_dir.resolve()
    out = {}
    for label, rel in [("Private (account team only)", "private/index.html"), ("Public (anonymized)", "public/index.html")]:
        if (d / rel).exists():
            out[label] = f"http://{HOST}:{PORT}/{d.name}/{rel}"
    try:   # only the current version's decks
        m = json.loads((d / "account.json").read_text())["meta"]
        pattern = f"{m.get('slug', d.name)}-v{m.get('version', '')}-*.pptx"
    except Exception:
        pattern = "*.pptx"
    for f in sorted((d / "slides").glob(pattern)) if (d / "slides").exists() else []:
        out[f"Deck ({f.stem.rsplit('-', 1)[-1]}): {f.name}"] = f"http://{HOST}:{PORT}/{d.name}/slides/{f.name}"
    return out


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    if a[0] == "--run":
        root = Path(a[1])
        srv = http.server.ThreadingHTTPServer((HOST, PORT), lambda *x, **k: Handler(*x, directory=str(root), **k))
        srv.serve_forever()
        return 0
    if a[0] == "--stop":
        stop()
        print("stopped")
        return 0
    if a[0] == "--status":
        print("running" if port_busy() else "not running", f"on http://{HOST}:{PORT}")
        return 0
    d = Path(a[0]).expanduser().resolve()
    if not ensure(d.parent):
        print(f"Could not start the preview server (see {LOGFILE}).")
        return 1
    for label, url in links(d).items():
        print(f"{label}: {url}")
    if "--open" in a:
        url = links(d).get("Public (anonymized)") or next(iter(links(d).values()), None)
        if url:
            subprocess.run(["open", url])
    return 0


if __name__ == "__main__":
    sys.exit(main())
