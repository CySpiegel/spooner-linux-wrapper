// Smoother MFD screens, added to the page by the Linux add-on. The app's own files are not changed.
// The app draws these screens twice a second and builds each one again from nothing every time. Here:
//  - a screen is changed in place (only what is different), so the ship stays put and bars can move
//  - with the game sending data, screens on show are drawn as it arrives, up to about 15 times a second
//  - bars glide between values, and the ship is drawn at the screen's own rate while an MFD shows it
(() => {
  if (window.__spoonerSmooth || !/^\/(index\.html)?$/.test(location.pathname)) return;
  // SOFT: the add-on had to switch GPU drawing off (host.py). Every change is then paid for by the processor: no gliding, fewer draws
  const SOFT = "%SOFT%" === "1", EVERY = SOFT ? 110 : 50;
  const st = window.__spoonerSmooth = { on: true, soft: SOFT, draws: 0, ms: 0 };
  const isScreen = e => e.nodeType === 1 && e.tagName === "SECTION" && e.classList.contains("mfd");

  // ---- change in place
  function same(a, b) { return a.nodeType === b.nodeType && a.nodeName === b.nodeName && (a.nodeType !== 1 || a.classList[0] === b.classList[0]); }
  function patch(a, b) {
    if (a.nodeType !== 1) { if (a.nodeValue !== b.nodeValue) a.nodeValue = b.nodeValue; return; }
    for (const { name, value } of b.attributes) if (a.getAttribute(name) !== value) a.setAttribute(name, value);
    for (const { name } of [...a.attributes]) if (!b.hasAttribute(name)) a.removeAttribute(name);
    if (!a.classList.contains("mfd-holo")) kids(a, b);          // the 3D ship's picture lives in there: leave it
  }
  function kids(a, b) {
    let x = a.firstChild, y = b.firstChild;
    while (y) {
      const next = y.nextSibling;
      if (!x) a.appendChild(y);
      else {
        const after = x.nextSibling;
        if (same(x, y)) patch(x, y); else a.replaceChild(y, x);
        x = after;
      }
      y = next;
    }
    while (x) { const after = x.nextSibling; x.remove(); x = after; }
  }
  const html = Object.getOwnPropertyDescriptor(Element.prototype, "innerHTML");
  Object.defineProperty(Element.prototype, "innerHTML", {
    ...html,
    set(v) {
      if (st.on && this.firstElementChild && isScreen(this)) {
        try {
          const t = document.createElement("template");
          html.set.call(t, v);
          kids(this, t.content);
          return;
        } catch (e) { console.warn("smooth", e); }
      }
      html.set.call(this, v);
    }
  });

  // ---- bars glide (as long as one step of data takes, so they never lag behind)
  const css = document.createElement("style");
  css.textContent = `
    .mfd { contain: layout paint style }` + (SOFT ? "" : `
    .mfd .mfd-meter i, .mfd .mfd-vbar i { transition: width .12s linear, height .12s linear; transform: translateZ(0) }
    .mfd .mfd-ring path { transition: stroke .2s linear }
    @media (prefers-reduced-motion: reduce) { .mfd i, .mfd path { transition: none !important } }`);
  const addCss = () => document.head ? document.head.appendChild(css) : requestAnimationFrame(addCss);
  addCss();

  // ---- draw as the data comes
  const showing = () => { for (const e of document.querySelectorAll(".mf")) if (e.offsetParent) return true; return false; };
  let S = null, at = 0, slow = 0, nextAt = 0;
  // the same modules the page itself uses, asked for only once it has loaded them
  const later = f => document.readyState === "complete" ? setTimeout(f) : addEventListener("load", () => setTimeout(f), { once: true });
  later(() => import(location.origin + "/js/data.js").then(m => { S = m.S; }).catch(e => console.error("smooth data", String(e))));
  setInterval(() => {
    const now = performance.now();
    if (!st.on || !S || !S.snap || S.at === at || document.hidden || now < nextAt || S.source !== "live" || !showing()) return;
    if (document.body.classList.contains("editing")) return;
    at = S.at;
    document.dispatchEvent(new CustomEvent("psa-redo", { detail: { retick: true } }));   // the app's own "draw now"
    const took = performance.now() - now;
    slow = slow * .8 + took * .2;
    nextAt = now + Math.max(EVERY, slow * 4);                       // never more than about a quarter of the time on drawing
    st.draws++; st.ms = slow;
  }, 16);

  // ---- the ship, at the screen's rate instead of 24 to 30
  later(() => import(location.origin + "/app-js/ship3d.js").then(m => {
    const P = m.ShipViewer && m.ShipViewer.prototype, frame = P && P.frame;
    if (!frame) return;
    P.frame = function (t) {
      const mf = st.on && this.el && this.el.classList && this.el.classList.contains("mfd-holo");
      if (mf && !SOFT && t - (this.last || 0) >= 14) this.dirty = true;   // about 60 a second at most, on a faster screen too
      return frame.call(this, t);
    };
  }).catch(e => console.error("smooth ship", String(e))));
})();
