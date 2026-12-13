(() => {
  const store = {
    get: k => { try { return localStorage.getItem(k) || ""; } catch { return ""; } },
    set: (k, v) => { try { localStorage.setItem(k, v); } catch {} },
  };
  let key = store.get("shotKey");
  let seen = store.get("shotNonce");

  const btn = document.createElement("button");
  btn.type = "button";
  btn.id = "shotBtn";
  btn.textContent = "Shot";

  const panel = document.createElement("div");
  const status = document.createElement("div");
  const link = document.createElement("a");
  const img = document.createElement("img");
  img.style.cssText = "max-width:100%;display:block";
  link.hidden = true;
  link.append("Save screenshot", img);
  panel.append(status, link);

  function place() {
    if (btn.isConnected) return true;
    const push = [...document.querySelectorAll("button")]
      .find(b => /Push\s+Reply\s*(&|and)\s*Start\s+Writing/i.test(b.textContent));
    if (!push) return false;
    btn.className = push.className;
    if (push.getAttribute("style")) btn.setAttribute("style", push.getAttribute("style"));
    push.before(btn);
    push.parentElement.after(panel);
    return true;
  }

  const api = (path, opts = {}) =>
    fetch(path, { ...opts, cache: "no-store", headers: { "X-Shot-Key": key } });

  btn.onclick = async () => {
    if (!key) {
      key = (prompt("Shot key (printed when the relay starts)") || "").trim();
      store.set("shotKey", key);
    }
    try {
      const r = await api("/shot/request", { method: "POST" });
      if (r.status === 403) {
        key = ""; store.set("shotKey", "");
        status.textContent = "Wrong key. Tap Shot again.";
      } else {
        status.textContent = r.ok ? "Capturing…" : "Relay error " + r.status;
      }
    } catch { status.textContent = "Cannot reach the relay."; }
  };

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
