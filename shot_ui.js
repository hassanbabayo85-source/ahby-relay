(() => {
  const DEFAULT_KEY = '66bd6087';
  const store = {
    get: k => { try { return localStorage.getItem(k) || ""; } catch { return ""; } },
    set: (k, v) => { try { localStorage.setItem(k, v); } catch {} },
  };
  let key = store.get("shotKey") || DEFAULT_KEY;
  store.set("shotKey", key);
  let seen = store.get("shotNonce");

  const btn = document.createElement("button");
  btn.type = "button";
  btn.id = "shotBtn";
  btn.textContent = "Shot";

  const panel = document.createElement("div");
  panel.id = "shotPanel";
  panel.style.cssText = "margin-top:8px;font-size:12px;color:#cbd5e1;";
  const status = document.createElement("div");
  status.id = "shotStatus";
  const link = document.createElement("a");
  const img = document.createElement("img");
  img.style.cssText = "max-width:100%;display:block;margin-top:6px;border-radius:6px;";
  link.hidden = true;
  link.append("Save screenshot", img);
  panel.append(status, link);

  function place() {
    const existing = document.getElementById("shotBtn");
    if (existing && existing.isConnected) return true;
    const push = [...document.querySelectorAll("button")]
      .find(b => /Push\s+Reply\s*(&|and)\s*Start\s+Writing/i.test(b.textContent));
    if (!push) return false;
    btn.className = push.className;
    if (push.getAttribute("style")) btn.setAttribute("style", push.getAttribute("style"));
    push.before(btn);
    if (!document.getElementById("shotPanel")) {
      push.parentElement.after(panel);
    }
    console.log("[SHOT] Shot button placed before Push Reply & Start Writing");
    return true;
  }

  const api = (path, opts = {}) => {
    const hdrs = Object.assign({ "X-Shot-Key": key }, opts.headers || {});
    return fetch(path, Object.assign({}, opts, { cache: "no-store", headers: hdrs }));
  };

  async function onShotClick(ev) {
    if (ev && typeof ev.preventDefault === "function") ev.preventDefault();
    if (!key) {
      key = (prompt("Shot key") || DEFAULT_KEY || "").trim();
      store.set("shotKey", key);
    }
    console.log("[SHOT] Button clicked -> sending POST /shot/request");
    status.textContent = "Sending POST /shot/request...";
    try {
      const r = await api("/shot/request", { method: "POST" });
      const txt = await r.text();
      console.log("[SHOT] POST /shot/request response:", r.status, txt);
      if (r.status === 403) {
        key = DEFAULT_KEY;
        store.set("shotKey", key);
        status.textContent = "Key reset (403). Tap Shot again.";
      } else if (r.ok) {
        status.textContent = "Capturing…";
      } else {
        status.textContent = "Relay error " + r.status + ": " + txt;
      }
    } catch (err) {
      console.error("[SHOT] POST /shot/request failed:", err);
      status.textContent = "Cannot reach relay: " + err.message;
    }
  }

  btn.addEventListener("click", onShotClick);

  let shownUrl = "";
  async function poll() {
    try {
      if (place() && key) {
        const have = shownUrl ? seen : "";
        const r = await api("/shot/latest?since=" + encodeURIComponent(have));
        const d = r.ok ? await r.json() : {};
        if (d.error) {
          status.textContent = "Shot failed: " + d.error;
        } else if (d.image) {
          const blob = await (await fetch(d.image)).blob();
          if (shownUrl) URL.revokeObjectURL(shownUrl);
          shownUrl = URL.createObjectURL(blob);
          link.href = img.src = shownUrl;
          link.download = "shot-" + d.nonce + ".jpg";
          link.hidden = false;
          status.textContent = "Screenshot ready.";
          if (d.nonce !== seen) {
            seen = d.nonce;
            store.set("shotNonce", seen);
            link.click();
          }
        }
      }
    } catch {}
    setTimeout(poll, 1500);
  }
  poll();
})();
