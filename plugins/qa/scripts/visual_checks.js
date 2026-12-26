// In-page measurements of the visual check, evaluated by visual_check.py through Playwright.
// Returns {faults: [{check, selector, path, box, text, value, threshold}], unverified}.
// Thresholds follow the design: contrast 4.5:1 (3:1 for large text), text >= 12px, targets >= 24x24 CSS px
// unless a 24px circle around them touches no other target (WCAG 2.5.8), lone-word only for text blocks of at
// most 80 characters. Text over an image, a gradient or another element painted under it is counted as
// `unverified`, never as a fault. evals/visual-check/compare.py checks known contrast values.
() => {
  const faults = [];
  let unverified = 0;
  const vw = document.documentElement.clientWidth;
  const startY = scrollY;
  // Instant even when the page sets `scroll-behavior: smooth`: the measurement follows on the next line.
  const jump = (top) => scrollTo({ left: 0, top, behavior: "instant" });

  const visible = (el) => {
    if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };
  const selector = (el) => {
    const steps = [];
    for (let e = el; e && e.nodeType === 1 && e !== document.documentElement; e = e.parentElement) {
      if (e.id) { steps.unshift(`#${CSS.escape(e.id)}`); break; }
      let step = e.tagName.toLowerCase();
      const cls = [...e.classList][0];
      if (cls) step += `.${CSS.escape(cls)}`;
      const same = e.parentElement
        ? [...e.parentElement.children].filter((s) => s.tagName === e.tagName && (!cls || s.classList.contains(cls)))
        : [];
      if (same.length > 1) step += `:nth-of-type(${[...e.parentElement.children].filter((s) => s.tagName === e.tagName).indexOf(e) + 1})`;
      steps.unshift(step);
    }
    return steps.join(" > ");
  };
  // Identity of a fault (visual_rules.fault_id): tags and positions, no class, so a class rename keeps the id.
  // An element id anchors the path only when the page has it once; `selector` is for reading and for old waivers.
  const path = (el) => {
    const steps = [];
    for (let e = el; e && e !== document.documentElement; e = e.parentElement) {
      const anchor = e.id && `#${CSS.escape(e.id)}`;
      if (anchor && document.querySelectorAll(anchor).length === 1) { steps.unshift(anchor); break; }
      const same = [...e.parentElement.children].filter((s) => s.tagName === e.tagName);
      steps.unshift(`${e.tagName.toLowerCase()}:nth-of-type(${same.indexOf(e) + 1})`);
    }
    return steps.join(" > ");
  };
  const box = (r) => ({ x: Math.round(r.left + scrollX), y: Math.round(r.top + scrollY), w: Math.round(r.width), h: Math.round(r.height) });
  // The text of a block, not its full width: the crop is centred on this box. No text = the element itself.
  const contentRect = (el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    const r = range.getBoundingClientRect();
    return r.width > 0 && r.height > 0 ? r : el.getBoundingClientRect();
  };
  const add = (check, el, value, threshold) => faults.push({
    check, selector: selector(el), path: path(el), box: box(contentRect(el)),
    text: (el.innerText || el.getAttribute("aria-label") || "").trim().replace(/\s+/g, " ").slice(0, 60),
    value, threshold,
  });

  // Any CSS colour (oklch, lab, color(), named, …) to sRGB [r, g, b, a] by letting the browser paint it.
  const paint = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const cache = new Map();
  const rgba = (css) => {
    if (cache.has(css)) return cache.get(css);
    paint.clearRect(0, 0, 1, 1);
    paint.fillStyle = "rgba(0, 0, 0, 0)";
    paint.fillStyle = css;
    paint.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = paint.getImageData(0, 0, 1, 1).data;
    const out = [r, g, b, a / 255];
    cache.set(css, out);
    return out;
  };
  const over = (top, under) => {
    const a = top[3];
    return [0, 1, 2].map((i) => top[i] * a + under[i] * (1 - a)).concat(1);
  };
  const lum = (c) => {
    const ch = c.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
  };
  const ratio = (a, b) => { const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x); return (hi + 0.05) / (lo + 0.05); };

  // The page canvas when no element paints a background: dark only when the page opts into a dark scheme
  // (meta or `color-scheme`) and that scheme is in use. Chromium's dark canvas is #121212.
  const scheme = `${getComputedStyle(document.documentElement).colorScheme} ${document.querySelector('meta[name="color-scheme"]')?.content || ""}`;
  const darkCanvas = scheme.includes("dark") && (!scheme.includes("light") || matchMedia("(prefers-color-scheme: dark)").matches);
  const canvas = darkCanvas ? [18, 18, 18, 1] : [255, 255, 255, 1];

  // Something painted under the text that is not one of its ancestors (a sibling image, an overlay card).
  const paintedUnder = (el) => {
    const r = el.getBoundingClientRect();
    if (r.top < 0 || r.bottom > innerHeight) {
      jump(Math.max(0, r.top + scrollY - innerHeight / 3));
    }
    const q = el.getBoundingClientRect();
    const stack = document.elementsFromPoint(q.left + q.width / 2, q.top + q.height / 2);
    const at = stack.findIndex((e) => e === el || el.contains(e));
    if (at < 0) return false;
    for (const e of stack.slice(at + 1)) {
      if (e.contains(el)) continue;
      if (["IMG", "VIDEO", "CANVAS", "PICTURE", "IFRAME", "svg"].includes(e.tagName)) return true;
      const cs = getComputedStyle(e);
      if ((cs.backgroundImage && cs.backgroundImage !== "none") || rgba(cs.backgroundColor)[3] > 0) return true;
    }
    return false;
  };
  // Effective background: composite translucent ancestor layers up to the first opaque one, over the canvas.
  const background = (el) => {
    if (paintedUnder(el)) return null;
    const layers = [];
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.backgroundImage && cs.backgroundImage !== "none") return null;
      const c = rgba(cs.backgroundColor);
      if (c[3] > 0) { layers.push(c); if (c[3] >= 1) break; }
    }
    return layers.reverse().reduce((under, top) => over(top, under), canvas);
  };

  const ownText = (el) => [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join("").trim();
  const wordLines = (el) => {
    const tops = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const re = /\S+/g;
      let m;
      while ((m = re.exec(n.textContent))) {
        const range = document.createRange();
        range.setStart(n, m.index);
        range.setEnd(n, m.index + m[0].length);
        const r = range.getClientRects()[0];
        if (r) tops.push([r.top + scrollY, r.bottom + scrollY]);
      }
    }
    const lines = [];
    for (const [top, bottom] of tops) { // same line = vertical overlap, so a button or a superscript stays on it
      const last = lines[lines.length - 1];
      if (last && top < last.bottom - 2 && bottom > last.top + 2) {
        last.words += 1;
        last.top = Math.min(last.top, top);
        last.bottom = Math.max(last.bottom, bottom);
      } else lines.push({ top, bottom, words: 1 });
    }
    return lines;
  };

  const sw = document.documentElement.scrollWidth;
  if (sw > vw + 1) faults.push({ check: "page-overflow", selector: "html", path: "html", box: { x: 0, y: 0, w: sw, h: 0 }, text: "", value: sw, threshold: vw });

  // Targets first: the 24px spacing exception compares each small target with all the others.
  const targets = [];
  for (const el of document.body.querySelectorAll("a, button, input:not([type=hidden]), select, textarea, [role=button]")) {
    if (!visible(el) || el.closest(":disabled, [aria-disabled=true]")) continue;
    const cs = getComputedStyle(el);
    if (el.matches("input[type=checkbox], input[type=radio]") && cs.appearance !== "none") continue; // native size, exempt
    if (el.tagName === "A" && cs.display === "inline" && ownText(el.parentElement || el) !== "") continue; // link in a sentence, exempt
    const r = el.getBoundingClientRect();
    targets.push({ el, r: { l: r.left + scrollX, t: r.top + scrollY, w: r.width, h: r.height } });
  }
  const centre = (t) => [t.r.l + t.r.w / 2, t.r.t + t.r.h / 2];
  const small = (t) => t.r.w < 24 || t.r.h < 24;
  const toRect = ([x, y], r) => Math.hypot(Math.max(r.l - x, 0, x - (r.l + r.w)), Math.max(r.t - y, 0, y - (r.t + r.h)));
  for (const t of targets.filter(small)) {
    const c = centre(t);
    const crowded = targets.some((o) => o !== t && (small(o) ? Math.hypot(c[0] - centre(o)[0], c[1] - centre(o)[1]) < 24 : toRect(c, o.r) < 12));
    if (crowded) add("tap-target", t.el, `${Math.round(t.r.w)}x${Math.round(t.r.h)}`, "24x24");
  }

  for (const el of document.body.querySelectorAll("*")) {
    if (!(el instanceof HTMLElement) || !visible(el)) continue; // SVG text is painted with `fill`, not `color`
    const text = ownText(el);
    if (!text) continue;
    const cs = getComputedStyle(el);
    const block = cs.display !== "inline" && cs.display !== "contents";
    const size = parseFloat(cs.fontSize);
    if (size < 12) add("small-text", el, size, 12);

    if (!el.closest(":disabled, [aria-disabled=true]")) {
      const bg = background(el);
      if (!bg) unverified += 1;
      else {
        const c = ratio(over(rgba(cs.color), bg), bg);
        const large = size >= 24 || (size >= 18.66 && Number(cs.fontWeight) >= 700);
        const limit = large ? 3 : 4.5;
        if (c < limit) add("contrast", el, Math.round(c * 100) / 100, limit);
      }
    }

    if (block && el.clientWidth > 0) {
      const clips = (v) => v === "hidden" || v === "clip";
      const wide = el.scrollWidth > el.clientWidth + 1;
      // Glyphs of a tight line-height, or an inline control, poke a few px out of the box; a spill is most of a line.
      const line = parseFloat(cs.lineHeight) || size * 1.2;
      const tall = el.scrollHeight > el.clientHeight + Math.max(2, line * 0.75);
      const spillsX = wide && (cs.overflowX === "visible" || (clips(cs.overflowX) && cs.textOverflow !== "ellipsis"));
      const spillsY = tall && (cs.overflowY === "visible" || (clips(cs.overflowY) && (cs.webkitLineClamp || "none") === "none"));
      if (spillsX || spillsY) add("text-overflow", el, spillsX ? `${el.scrollWidth}w` : `${el.scrollHeight}h`, spillsX ? `${el.clientWidth}w` : `${el.clientHeight}h`);
    }

    if (block && el.innerText.trim().length <= 80) {
      const lines = wordLines(el);
      if (lines.length >= 2 && lines[lines.length - 1].words === 1) add("lone-word", el, lines.length, "last line > 1 word");
    }

    for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
      const acs = getComputedStyle(a);
      const clips = (v) => v === "hidden" || v === "clip";
      if (clips(acs.overflowX) || clips(acs.overflowY)) {
        const ar = a.getBoundingClientRect();
        const r = el.getBoundingClientRect();
        const outside = r.right <= ar.left || r.left >= ar.right || r.bottom <= ar.top || r.top >= ar.bottom;
        const cut = r.left < ar.left - 1 || r.right > ar.right + 1 || r.top < ar.top - 1 || r.bottom > ar.bottom + 1;
        let moving = false; // a marquee or carousel track between the text and the clip cuts items on purpose
        for (let m = el; m && m !== a; m = m.parentElement) {
          const mcs = getComputedStyle(m);
          if (mcs.animationName !== "none" || mcs.transform !== "none") { moving = true; break; }
        }
        const srOnly = ar.width <= 1 || ar.height <= 1; // visually hidden text for screen readers
        if (cut && !outside && !moving && !srOnly) { // wholly outside = hidden on purpose (carousel slide, off-canvas menu)
          add("clipped", el, `${Math.round(r.width)}x${Math.round(r.height)}`, `${Math.round(ar.width)}x${Math.round(ar.height)}`);
        }
        break;
      }
      if (acs.overflowX !== "visible" || acs.overflowY !== "visible") break; // scroll container: clipping is intended
    }
  }
  jump(startY);
  return { faults, unverified };
}
