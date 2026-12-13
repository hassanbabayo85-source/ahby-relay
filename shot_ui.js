(() => {
  if (window.__shotUi) return;
  window.__shotUi = true;
  const KEY = "66bd6087";

  const btn = document.createElement("button");
  btn.type = "button";
  btn.id = "shotBtn";
  btn.textContent = "Shot";

  const panel = document.createElement("div");
  panel.id = "shotPanel";
  panel.style.cssText = "margin-top:8px;font-size:12px;color:#cbd5e1;";
  const status = document.createElement("div");
  status.style.minHeight = "18px";
  const imagesBox = document.createElement("div");
  imagesBox.style.cssText = "display:flex;flex-direction:column;gap:8px;margin-top:6px;";
  panel.append(status, imagesBox);

  function place() {
    if (btn.isConnected) return true;
    const old = document.getElementById("shotBtn");
    const push = [...document.querySelectorAll("button")]
      .find(b => /Push\s+Reply\s*(&|and)\s*Start\s+Writing/i.test(b.textContent));
    const like = old || push;
    if (!like) return false;
    btn.className = like.className;
    if (like.getAttribute("style")) btn.setAttribute("style", like.getAttribute("style"));
    if (old) old.replaceWith(btn); else push.before(btn);
    document.getElementById("shotPanel")?.remove();
    btn.parentElement.after(panel);
    return true;
  }

  const api = (path, opts = {}) =>
    fetch(path, { ...opts, cache: "no-store", headers: { "X-Shot-Key": KEY } });

  btn.addEventListener("click", async ev => {
    ev.preventDefault();
    status.textContent = "Capturing… (scrolling the PC page in the background)";
    try {
      const r = await api("/shot/request", { method: "POST" });
      if (!r.ok) status.textContent = "Relay error " + r.status;
    } catch (e) {
      status.textContent = "Cannot reach relay: " + e.message;
    }
  });

  let seen = "";
  let liveUrls = [];

  async function poll() {
    try {
      if (place()) {
        const r = await api("/shot/latest?since=" + encodeURIComponent(seen));
        const d = r.ok ? await r.json() : {};
        if (d.error) {
          status.textContent = "Shot failed: " + d.error;
          seen = d.nonce;
        } else if (d.images && d.images.length && d.nonce !== seen) {
          for (const u of liveUrls) setTimeout(() => URL.revokeObjectURL(u), 30000);
          liveUrls = [];
          imagesBox.innerHTML = "";

          let n = 0;
          for (const src of d.images) {
            n++;
            const blob = await (await fetch(src)).blob();
            const url = URL.createObjectURL(blob);
            liveUrls.push(url);

            const img = document.createElement("img");
            img.style.cssText = "max-width:100%;display:block;border-radius:6px;";
            img.src = url;
            imagesBox.appendChild(img);

            const a = document.createElement("a");
            a.href = url;
            a.download = "shot-" + d.nonce + "-" + n + ".jpg";
            document.body.appendChild(a);
            a.click();
            a.remove();
          }

          status.textContent = "Saved " + d.images.length + " screenshot" + (d.images.length > 1 ? "s" : "") + " to phone.";
          seen = d.nonce;
        }
      }
    } catch {}
    setTimeout(poll, 1500);
  }
  poll();
})();
