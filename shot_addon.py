"""Shot feature for an http.server-based relay. Usage: shot_addon.install(YourHandlerClass)"""
import json, secrets, threading, time
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

HERE = Path(__file__).resolve().parent
KEY_FILE = HERE / "shot_key.txt"
if not KEY_FILE.exists():
    KEY_FILE.touch(mode=0o600)
    KEY_FILE.write_text(secrets.token_hex(4))
KEY = KEY_FILE.read_text().strip()

_lock = threading.Lock()
_pending = None  # (id, time requested)
_latest = {"nonce": "", "images": [], "error": ""}


def _send(h, code, body, ctype="application/json"):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    h.send_response(code)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(data)))
    h.send_header("Cache-Control", "no-store")
    h.end_headers()
    h.wfile.write(data)


def _handle(h, method):
    global _pending
    url = urlsplit(h.path)
    if not url.path.startswith("/shot/"):
        return False
    if method == "GET" and url.path == "/shot/ui.js":
        _send(h, 200, (HERE / "shot_ui.js").read_bytes(), "text/javascript; charset=utf-8")
        return True
    if not secrets.compare_digest(h.headers.get("X-Shot-Key", "").encode(), KEY.encode()):
        _send(h, 403, {"error": "bad key"})
        return True
    if method == "POST" and url.path == "/shot/request":
        print(f"[shot] POST /shot/request from {h.client_address[0]}", flush=True)
        with _lock:
            _pending = (str(time.time_ns()), time.time())
        _send(h, 200, {"id": _pending[0]})
    elif method == "GET" and url.path == "/shot/pending":
        with _lock:
            job, _pending = _pending, None
        fresh = job and time.time() - job[1] < 30
        _send(h, 200, {"id": job[0] if fresh else None})
    elif method == "POST" and url.path == "/shot/upload":
        size = int(h.headers.get("Content-Length", 0))
        if size > 60_000_000:
            _send(h, 413, {"error": "too large"})
            return True
        msg = json.loads(h.rfile.read(size))
        with _lock:
            _latest.clear()
            _latest.update(nonce=msg["id"], images=msg.get("images", []), error=msg.get("error", ""))
        _send(h, 200, {"ok": True})
    elif method == "GET" and url.path == "/shot/latest":
        since = parse_qs(url.query).get("since", [""])[0]
        with _lock:
            out = dict(_latest)
        if out["nonce"] == since:
            out = {"nonce": since}
        _send(h, 200, out)
    else:
        _send(h, 404, {"error": "not found"})
    return True


def install(handler_class):
    for method in ("GET", "POST"):
        name = "do_" + method
        original = getattr(handler_class, name, None)

        def wrapped(self, _method=method, _original=original):
            if _handle(self, _method):
                return
            if _original:
                _original(self)
            else:
                self.send_error(501)

        setattr(handler_class, name, wrapped)
    print(f"[shot] enabled. Key: {KEY}")
