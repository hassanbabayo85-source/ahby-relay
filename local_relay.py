import hmac
import json
import os
import threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

STATE_LOCK = threading.Lock()
DEFAULT_ROOM = "ahby-room-1"
MAX_BODY = 2_000_000
MAX_ROOMS = 50
TOKEN = os.environ.get("AHBY_RELAY_TOKEN", "")
ROOMS = {}

def _blank(room):
    return {
        "room_id": room,
        "captured_text": "",
        "captured_url": "",
        "captured_at": "",
        "reply_text": "",
        "reply_at": "",
        "ctrl_a_nonce": "",
        "ctrl_a_at": "",
        "page_capture_nonce": "",
        "page_capture_at": "",
    }

HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <style>
    body { font-family: Arial, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 16px; }
    .card { max-width: 640px; margin: auto; background: #1e293b; padding: 16px; border-radius: 10px; }
    h2 { margin-top: 0; color: #38bdf8; }
    label { display: block; margin: 10px 0 4px; font-size: 14px; color: #cbd5e1; }
    body { margin: 0; padding: 12px; transition: padding 0.15s ease; }
    .container, .wrap, .card, main { max-width: 100%; }
    label { font-size: 13px; margin-top: 10px; margin-bottom: 4px; transition: all 0.15s ease; }
    input, textarea { width: 100%; box-sizing: border-box; padding: 10px; border-radius: 6px; border: 1px solid #334155; background: #0f172a; color: #f8fafc; font-size: 14px; line-height: 1.4; transition: all 0.15s ease; }
    textarea { min-height: 110px; height: 120px; max-height: 360px; resize: vertical; }
    button { padding: 9px 12px; font-size: 13px; border-radius: 6px; transition: all 0.15s ease; }

    /* Compact mode when window is narrow or half-screen */
    @media (max-width: 520px), (max-height: 540px) {
      body { padding: 6px; }
      h1 { font-size: 16px; margin: 4px 0 6px; }
      label { margin-top: 5px; margin-bottom: 2px; font-size: 11px; }
      input, textarea { padding: 5px 7px; font-size: 12px; line-height: 1.25; }
      textarea { min-height: 34px; height: 38px; max-height: 140px; resize: vertical; }
      button { padding: 6px 8px; font-size: 11.5px; }
    }

    /* Extra compact when very short (e.g., split/half-screen on phone or desktop) */
    @media (max-height: 380px) {
      body { padding: 4px; }
      h1 { display: none; }
      label { margin-top: 3px; margin-bottom: 1px; font-size: 10px; }
      input, textarea { padding: 3px 6px; font-size: 11px; line-height: 1.2; }
      textarea { min-height: 26px; height: 28px; max-height: 90px; }
      button { padding: 4px 7px; font-size: 11px; }
    }
    .row { display: flex; gap: 10px; margin-top: 12px; }
    button { flex: 1; padding: 11px; border: none; border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 14px; }
    .btn-blue { background: #2563eb; color: #fff; }
    button { padding: 6px 12px; font-size: 12px; line-height: 1.25; border-radius: 6px; }
    .btn-green { background: #16a34a; color: #fff; flex: 1; min-width: 0; }
    .btn-blue { flex: 1; min-width: 0; }
    .status { margin-top: 12px; padding: 10px; border-radius: 6px; background: #0f172a; border: 1px solid #334155; font-size: 13px; color: #93c5fd; word-break: break-word; }
  </style>
</head>
<body>
  <div class="card">
    <div style="display: flex; align-items: baseline; justify-content: space-between; gap: 6px; margin: 0; padding: 0;">
      <label style="margin: 0; white-space: nowrap;">Room ID</label>
      <span style="font-size: 10px; line-height: 1; color: #94a3b8; white-space: nowrap;">Shortcut: <code>Ctrl+Shift+Y</code> — Type / Sync Reply</span>
    </div>
    <input id="roomId" value="ahby-room-1" />
    <div class="row" style="align-items: center; justify-content: flex-end; gap: 6px; flex-wrap: nowrap;">
      <button type="button" class="btn-blue" style="flex: 0 0 auto; padding: 6px 10px; font-size: 12px; white-space: nowrap;" onclick="refreshText()">Refresh Captured Text</button>
      <button type="button" class="btn-blue" style="flex: 0 0 auto; padding: 6px 10px; font-size: 12px; white-space: nowrap;" onclick="copyBox('capturedText', 'Captured Text')">Copy Captured</button>
      <button type="button" onclick="clearCaptured()" style="padding:6px 10px;font-size:12px;border:none;border-radius:6px;background:#374151;color:#fff;font-weight:600;cursor:pointer;white-space:nowrap;">Clear</button>
      <button type="button" onclick="triggerCtrlA()" style="padding:6px 10px;font-size:12px;border:none;border-radius:6px;background:#7c3aed;color:#fff;font-weight:600;cursor:pointer;white-space:nowrap;">Ctrl+A</button>
    </div>
    <textarea id="capturedText" placeholder="Captured page text will appear here..."></textarea>
    <div class="row" style="align-items: center; justify-content: flex-end; gap: 6px; flex-wrap: nowrap;">
      <button type="button" onclick="pushReply(true)" style="padding:5px 9px;font-size:11.5px;border:none;border-radius:6px;background:#d97706;color:#fff;font-weight:600;cursor:pointer;white-space:nowrap;">Repair Edit</button>
      <button type="button" onclick="triggerPushPageCapture()" style="padding:6px 10px;font-size:12px;border:none;border-radius:6px;background:#0284c7;color:#fff;font-weight:600;cursor:pointer;white-space:nowrap;">Push Page Capture</button>
      <button type="button" class="btn-blue" style="flex: 0 0 auto; padding: 6px 10px; font-size: 12px; white-space: nowrap;" onclick="copyBox('replyText', 'Reply Text')">Copy Reply</button>
      <button type="button" onclick="clearReply()" style="padding:6px 10px;font-size:12px;border:none;border-radius:6px;background:#374151;color:#fff;font-weight:600;cursor:pointer;white-space:nowrap;">Clear</button>
    </div>
    <textarea id="replyText" placeholder="Write your answer here and push to PC..."></textarea>
    <div class="row" style="margin-top: 8px; gap: 8px; flex-wrap: nowrap;">
      <button type="button" class="btn-green" onclick="pushReply(false, false)">Push Reply to PC</button>
      <button type="button" id="shotBtn" style="padding:10px 12px;font-size:13px;border:none;border-radius:8px;background:#059669;color:#fff;font-weight:600;cursor:pointer;white-space:nowrap;">Shot</button>
      <button type="button" class="btn-blue" onclick="pushReply(false, true)">Push Reply &amp; Start Writing</button>
    </div>
    <div id="statusBox" class="status">Ready on local Wi-Fi.</div>
  </div>
  <script>
    const statusBox = document.getElementById("statusBox");
    function setStatus(msg) { statusBox.textContent = msg; }
    async function refreshText() {
      const room = document.getElementById("roomId").value.trim() || "ahby-room-1";
      setStatus("Fetching captured text...");
      try {
        const res = await fetch(`/state?room_id=${encodeURIComponent(room)}`);
        const data = await res.json();
        const capText = data.captured_text || "";
        document.getElementById("capturedText").value = capText;
        if (typeof handleAutoCapturedClipboard === "function") {
          handleAutoCapturedClipboard(capText);
        }
        if (data.reply_text && !document.getElementById("replyText").value) {
          document.getElementById("replyText").value = data.reply_text;
        }
        setStatus(`Loaded ${(data.captured_text || "").length} chars from room "${room}".`);
      } catch (err) {
        setStatus("Error: " + err.message);
      }
    }
    async function pushReply(isRepair = false, autoStart = false) {
      const room = document.getElementById("roomId").value.trim() || "ahby-room-1";
      const reply = document.getElementById("replyText").value;
      const mode = isRepair ? "repair" : "replace";
      const repairTag = isRepair ? `::REPAIR::${Date.now()}::` : "";
      const startWriting = !isRepair && Boolean(autoStart);
      setStatus(
        isRepair
          ? "Pushing repair edit to PC..."
          : (startWriting ? "Pushing reply & starting writing on PC..." : "Pushing reply to PC...")
      );
      try {
        const res = await fetch("/reply", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            room_id: room,
            reply_text: reply,
            mode: mode,
            repair_nonce: repairTag,
            auto_start_typing: startWriting
          })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Failed");
        setStatus(
          isRepair
            ? `Repair edit pushed (${reply.length} chars) to room "${room}".`
            : (startWriting
                ? `Reply pushed (${reply.length} chars) + auto-start writing for "${room}".`
                : `Reply pushed (${reply.length} chars) to room "${room}".`)
        );
      } catch (err) {
        setStatus("Error: " + err.message);
      }
    }
    let lastAutoCapturedText = "";
    let pendingClipboardCapture = "";

    async function copyTextDirectToClipboard(txt) {
      if (!txt) return false;
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        try {
          await navigator.clipboard.writeText(txt);
          return true;
        } catch (_) {}
      }
      try {
        const tmp = document.createElement("textarea");
        tmp.value = txt;
        tmp.setAttribute("readonly", "");
        tmp.style.position = "fixed";
        tmp.style.top = "-9999px";
        tmp.style.opacity = "0";
        document.body.appendChild(tmp);
        tmp.focus();
        tmp.select();
        tmp.setSelectionRange(0, txt.length);
        const ok = document.execCommand("copy");
        document.body.removeChild(tmp);
        return Boolean(ok);
      } catch (_) {
        return false;
      }
    }

    async function handleAutoCapturedClipboard(capText) {
      if (!capText || !capText.trim()) return;
      if (capText === lastAutoCapturedText && !pendingClipboardCapture) return;
      pendingClipboardCapture = capText;
      const copied = await copyTextDirectToClipboard(capText);
      if (copied) {
        lastAutoCapturedText = capText;
        pendingClipboardCapture = "";
        if (typeof setStatus === "function") {
          setStatus(`Page capture copied to phone clipboard (${capText.length} chars). Ready to paste!`);
        }
      } else if (typeof setStatus === "function") {
        setStatus(`New page capture ready (${capText.length} chars). Tap screen or Copy Captured to copy to clipboard.`);
      }
    }

    document.addEventListener("pointerdown", async () => {
      if (pendingClipboardCapture) {
        const txt = pendingClipboardCapture;
        const copied = await copyTextDirectToClipboard(txt);
        if (copied) {
          lastAutoCapturedText = txt;
          pendingClipboardCapture = "";
          if (typeof setStatus === "function") {
            setStatus(`Page capture copied to phone clipboard (${txt.length} chars). Ready to paste!`);
          }
        }
      }
    }, { passive: true });

    async function copyBox(boxId, label) {
      const el = document.getElementById(boxId);
      const text = el ? el.value : "";
      if (!text) {
        setStatus(`Nothing to copy in ${label}.`);
        return;
      }
      if (document.activeElement && typeof document.activeElement.blur === "function") {
        document.activeElement.blur();
      }
      try {
        if (navigator.clipboard && window.isSecureContext) {
          await navigator.clipboard.writeText(text);
          setStatus(`Copied ${text.length} chars from ${label}.`);
          return;
        }
      } catch (_) {}
      const tmp = document.createElement("textarea");
      tmp.value = text;
      tmp.setAttribute("readonly", "");
      tmp.setAttribute("inputmode", "none");
      tmp.style.position = "fixed";
      tmp.style.top = "-9999px";
      tmp.style.left = "-9999px";
      tmp.style.opacity = "0";
      document.body.appendChild(tmp);
      tmp.select();
      tmp.setSelectionRange(0, tmp.value.length);
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (_) {}
      tmp.blur();
      document.body.removeChild(tmp);
      setStatus(ok ? `Copied ${text.length} chars from ${label}.` : `Copy failed for ${label}.`);
    }
    refreshText();
    

    async function triggerCtrlA() {
      const room = document.getElementById("roomId").value.trim() || "ahby-room-1";
      const nonce = Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 7);
      setStatus("Sending Ctrl+A to active box on PC...");
      try {
        const res = await fetch("/ctrl_a", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            room_id: room,
            ctrl_a_nonce: nonce,
            ctrl_a_at: new Date().toISOString()
          })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
        setStatus("Ctrl+A sent to PC room " + room + ". Click Refresh Captured Text.");
      } catch (err) {
        setStatus("Error: " + err.message);
      }
    }
    async function triggerPushPageCapture() {
      const room = document.getElementById("roomId").value.trim() || "ahby-room-1";
      const nonce = Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 7);
      if (document.activeElement && typeof document.activeElement.blur === "function") {
        document.activeElement.blur();
      }
      setStatus("Requesting full page capture from PC...");
      try {
        const res = await fetch("/page_capture", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            room_id: room,
            page_capture_nonce: nonce,
            page_capture_at: new Date().toISOString()
          })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
        setStatus("Page capture requested for room " + room + ". Click Refresh Captured Text.");
      } catch (err) {
        setStatus("Error: " + err.message);
      }
    }
    function clearCaptured() {
      document.getElementById("capturedText").value = "";
      setStatus("Cleared captured text.");
    }
    function clearReply() {
      const replyEl = document.getElementById("replyText");
      if (replyEl) {
        replyEl.value = "";
        if (typeof replyEl.blur === "function") replyEl.blur();
      }
      document.querySelectorAll("textarea").forEach((ta) => {
        if (ta.id === "replyText" || (ta.placeholder && ta.placeholder.toLowerCase().includes("answer"))) {
          ta.value = "";
          if (typeof ta.blur === "function") ta.blur();
        }
      });
      if (document.activeElement && typeof document.activeElement.blur === "function") {
        document.activeElement.blur();
      }
      if (typeof lastAutoSentText !== "undefined") {
        lastAutoSentText = "";
      }
      if (typeof setStatus === "function") setStatus("Cleared reply box.");
    }

  </script>
<script src="/shot/ui.js"></script>
</body>
</html>
"""

class RelayHandler(BaseHTTPRequestHandler):
    def _set_headers(self, code=200, content_type="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, apikey, X-Relay-Token")
        self.end_headers()

    def _json(self, code, obj):
        self._set_headers(code, "application/json")
        self.wfile.write(json.dumps(obj).encode("utf-8"))

    def _authorized(self):
        if not TOKEN:
            return True
        supplied = self.headers.get("X-Relay-Token", "")
        if not supplied:
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                supplied = auth[7:]
        if hmac.compare_digest(supplied.encode("utf-8"), TOKEN.encode("utf-8")):
            return True
        self._json(401, {"error": "Unauthorized"})
        return False

    def do_OPTIONS(self):
        self._set_headers(204)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/phone-relay.html"):
            self._set_headers(200, "text/html; charset=utf-8")
            self.wfile.write(HTML_PAGE.encode("utf-8"))
            return
        if parsed.path in ("/state", "/reply"):
            if not self._authorized():
                return
            room = (parse_qs(parsed.query).get("room_id") or [""])[0].strip() or DEFAULT_ROOM
            with STATE_LOCK:
                snapshot = dict(ROOMS.get(room) or _blank(room))
            self._json(200, snapshot)
            return
        self._json(404, {"error": "Not found"})

    def do_POST(self):
        if not self._authorized():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": "Bad Content-Length"})
            return
        if length > MAX_BODY:
            self._json(413, {"error": "Body too large"})
            return
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("JSON body must be an object")
        except Exception:
            self._json(400, {"error": "Invalid JSON body"})
            return

        path = urlparse(self.path).path
        if path not in ("/capture", "/reply", "/ctrl_a", "/page_capture"):
            self._json(404, {"error": "Not found"})
            return
        if path == "/capture" and not str(payload.get("captured_text", "")).strip():
            self._json(400, {"error": "Empty capture refused: nothing to store"})
            return

        room = str(payload.get("room_id") or DEFAULT_ROOM).strip()[:100] or DEFAULT_ROOM
        full = False
        chars = 0
        with STATE_LOCK:
            if room not in ROOMS and len(ROOMS) >= MAX_ROOMS:
                full = True
            else:
                st = ROOMS.setdefault(room, _blank(room))
                if path == "/capture":
                    st["captured_text"] = str(payload.get("captured_text", ""))
                    st["captured_url"] = str(payload.get("captured_url", ""))
                    st["captured_at"] = str(payload.get("captured_at", ""))
                    st["reply_text"] = ""
                    st["reply_at"] = ""
                    chars = len(st["captured_text"])
                elif path == "/page_capture":
                    nonce = str(payload.get("page_capture_nonce") or payload.get("nonce") or "").strip()
                    if not nonce:
                        import time
                        nonce = str(int(time.time() * 1000))
                    st["page_capture_nonce"] = nonce
                    st["page_capture_at"] = str(payload.get("page_capture_at") or "")
                    chars = len(nonce)
                elif path == "/ctrl_a":
                    nonce = str(payload.get("ctrl_a_nonce") or payload.get("nonce") or "").strip()
                    if not nonce:
                        import time
                        nonce = str(int(time.time() * 1000))
                    st["ctrl_a_nonce"] = nonce
                    st["ctrl_a_at"] = str(payload.get("ctrl_a_at") or "")
                    chars = len(nonce)
                else:
                    st["reply_text"] = str(payload.get("reply_text", ""))
                    st["mode"] = str(payload.get("mode") or "replace")
                    st["repair_nonce"] = str(payload.get("repair_nonce") or "")
                    st["auto_start_typing"] = bool(payload.get("auto_start_typing") or payload.get("autoStartTyping") or payload.get("start_writing"))
                    st["reply_at"] = str(payload.get("reply_at", ""))
                    st["mode"] = str(payload.get("mode") or "replace")
                    st["repair_nonce"] = str(payload.get("repair_nonce") or "")
                    chars = len(st["reply_text"])
        if full:
            self._json(429, {"error": "Too many rooms"})
            return
        self._json(200, {"ok": True, "chars": chars})

    def log_message(self, format, *args):
        print("[LOCAL-RELAY]", format % args)

if __name__ == "__main__":
    import shot_addon; shot_addon.install(RelayHandler)
    server = ThreadingHTTPServer(("0.0.0.0", 8787), RelayHandler)
    print("Local relay running on http://0.0.0.0:8787")
    server.serve_forever()
