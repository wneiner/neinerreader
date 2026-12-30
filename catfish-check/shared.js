// catfish-check shared helpers. Injected into both pages at build time.
const NS = "catfish-check:";
const SVG_NS = "http://www.w3.org/2000/svg";

function el(tag, attrs, ...kids) {
  const n = tag.startsWith("svg:") ? document.createElementNS(SVG_NS, tag.slice(4)) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") n.setAttribute("class", v);
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(3)) if (kid != null && kid !== false) n.append(kid.nodeType ? kid : String(kid));
  return n;
}
const $ = (id) => document.getElementById(id);
const safeUrl = (u) => /^https?:\/\//i.test(u || "") ? u : null;

// ---------- per-browser storage; pages work without it
const store = {
  get(key, fallback) { try { const v = localStorage.getItem(NS + key); return v == null ? fallback : JSON.parse(v); } catch (e) { return fallback; } },
  set(key, value) { try { localStorage.setItem(NS + key, JSON.stringify(value)); return true; } catch (e) { return false; } },
};

// ---------- formatting: one way to show dates, numbers and plurals
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function parseStamp(s) {
  // Accepts ISO, "2019:06:14 18:22:05" (photo files) and "2026-10-20 10:15". Times are shown as written, not shifted to the viewer's zone.
  const m = /^(\d{4})[-:](\d{2})[-:](\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(String(s || ""));
  return m ? { y: +m[1], mo: +m[2], d: +m[3], h: m[4], mi: m[5] } : null;
}
function fmtDay(s) { const p = parseStamp(s); return p ? p.d + " " + MONTHS[p.mo - 1] + " " + p.y : String(s || ""); }
function fmtDateTime(s) { const p = parseStamp(s); return !p ? String(s || "") : fmtDay(s) + (p.h != null ? ", " + p.h + ":" + p.mi : ""); }
const fmtNum = (n) => typeof n === "number" ? n.toLocaleString("en-US") : String(n ?? "–");
const fmtBytes = (b) => !b ? "" : b < 1024 ? b + " B" : b < 1048576 ? Math.round(b / 1024) + " KB" : (b / 1048576).toFixed(1) + " MB";
const fmtSecs = (s) => s == null || s === "" ? "–" : s + "s";
const plural = (n, one, many) => fmtNum(n) + " " + (n === 1 ? one : (many || one + "s"));
const short = (s, head = 8, tail = 6) => s && s.length > head + tail + 1 ? s.slice(0, head) + "…" + s.slice(-tail) : s;

// ---------- levels: one meaning per colour
// bad = serious, warn = caution, good = reassuring, info = neutral fact
const LEVEL_RANK = { info: 0, good: 0, warn: 1, bad: 2 };
const levelOf = (signals) => (signals || []).reduce((top, s) => LEVEL_RANK[s.level] > LEVEL_RANK[top] ? s.level : top, "info");
const hasLevel = (list, level) => (list || []).some((x) => x && (x.signals || x.flags || []).some((f) => f.level === level));
const hasTag = (list, tag, level) => (list || []).some((x) => x && (x.signals || x.flags || []).some((f) => f.tag === tag && (!level || f.level === level)));

// The same wording and thresholds on the case page and the overview.
function verdict(score, strong, ticked, pending, threat) {
  const v = judged(score, strong, ticked, pending);
  if (threat) v.sub = "Don't pay and don't answer. What helps is under \"What to do now\".";
  return v;
}
function judged(score, strong, ticked, pending) {
  if (!ticked) return { key: "none", level: "info", label: "Not reviewed yet",
    sub: pending ? "The checks suggest ticking " + plural(pending, "box", "boxes") + " on the checklist. Tick the ones you agree with." : "Nothing stood out in the automatic checks. That is not proof they are genuine." };
  if (score <= 0 && !strong) return pending
    ? { key: "partial", level: "info", label: "Partly reviewed", sub: plural(pending, "suggestion") + " still to look at." }
    : { key: "low", level: "good", label: "Low concern so far", sub: "Nothing strong so far. Keep verifying before you trust them with anything." };
  if (score > 0 && score <= 2) return { key: "few", level: "warn", label: "A few things to check", sub: "Ask for a live video call before going further." };
  if (score <= 4 || !strong) return { key: "several", level: "bad", label: "Several warning signs", sub: "Pause. Don't share money, codes, photos or personal details until you have verified them." };
  return { key: "many", level: "bad", label: "Many warning signs, including strong ones", sub: "Stop sending anything and verify first. If you decide to stop, you don't owe them an explanation." };
}

// ---------- building blocks
function extLink(url, label, cls) {
  const u = safeUrl(url);
  if (!u) return document.createTextNode(label || url || "");
  return el("a", { class: "ext" + (cls ? " " + cls : ""), href: u, target: "_blank", rel: "noopener noreferrer" }, label || url, el("span", { class: "sr", text: " (opens in a new tab)" }));
}
const badge = (level, text, tip) => el("span", { class: "badge " + level, "data-tip": tip, tabindex: tip ? "0" : null, text });   // a finger and the keyboard have to reach the explanation too
const signalList = (signals, style) => signals && signals.length
  ? el("div", { class: "flags", style }, signals.map((f) => el("div", { class: "flag " + f.level }, el("span", { text: f.text }, safeUrl(f.url) ? " " : null, safeUrl(f.url) ? extLink(f.url, f.label || "Look") : null)))) : null;
// A value can come out of their file, so an address in it stays plain text. Only what the program looked up itself gets a link.
const factList = (facts) => facts && facts.length
  ? el("dl", { class: "kv" }, facts.flatMap((f) => [el("dt", { text: f.label }), el("dd", null, safeUrl(f.url) ? extLink(f.url, f.value) : f.value)])) : null;
const pills = (links) => links && links.length ? el("div", { class: "pill-links" }, links.filter((l) => safeUrl(l.url)).map((l) => extLink(l.url, l.label))) : null;
// Opened through the local page ("app"), things are added with its form. Opened as a file, with a command to copy.
const IN_APP = /^http/.test(location.protocol) && /^(localhost|127\.0\.0\.1)$/.test(location.hostname) && location.pathname.startsWith("/cases/");
const formLink = (label, params, cls) => el("a", { class: cls || "btn sm no-print", href: "/?" + new URLSearchParams(params), text: label });
function empty(text, command, params) {
  return el("div", { class: "empty" }, text, IN_APP && params ? el("div", { style: "margin-top:10px" }, formLink("Add it", params)) : command ? el("code", null, command, " ", copyBtn(command, "command")) : null);
}

// Names in here come from strangers. In single quotes the terminal takes them as plain text, whatever they contain.
const shellQuote = (s) => "'" + String(s).replace(/[\u0000-\u001f\u007f]/g, " ").replace(/'/g, "'\\''") + "'";

let toastTimer;
function toast(msg) {
  let t = $("toast");
  if (!t) { t = el("div", { class: "toast", id: "toast", role: "status", "aria-live": "polite" }); document.body.append(t); }
  t.textContent = msg; t.classList.add("show");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
}
async function copy(text, what) {
  if (!text) return false;
  const msg = "Copied " + (what || "");
  try { await navigator.clipboard.writeText(text); toast(msg); return true; }
  catch (e) {
    const ta = el("textarea", { style: "position:fixed;opacity:0" }); ta.value = text; document.body.append(ta); ta.select();
    let ok = false; try { ok = document.execCommand("copy"); } catch (_) {} ta.remove();
    toast(ok ? msg : "Couldn't copy. Select the text and copy it by hand"); return ok;
  }
}
const copyBtn = (value, what) => el("button", { type: "button", class: "icon no-print", "data-tip": "Copy " + (what || ""), "aria-label": "Copy " + (what || "value"),
  onclick: (e) => { e.preventDefault(); e.stopPropagation(); copy(value, what); } }, "⧉");

// ---------- theme
function initTheme(button) {
  // "~" can't be in a case's name. Under the plain word, a case called "theme" would have shared this setting.
  const old = store.get("theme"), saved = store.get("~theme", typeof old === "string" ? old : null);
  if (saved === "dark" || saved === "light") document.documentElement.dataset.theme = saved;
  if (!button) return;
  button.setAttribute("data-tip", "Switch between light and dark");
  button.addEventListener("click", () => {
    const root = document.documentElement;
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    store.set("~theme", root.dataset.theme);
  });
}

// ---------- tooltips: one mechanism for mouse, keyboard and touch
const GLOSSARY = [
  [/\bVoIP\b/, "An internet phone number from an app or provider. It isn't tied to a SIM card."],
  [/\bSPF\b|\bDKIM\b|\bDMARC\b/, "A check on whether an email really came from the address it shows."],
  [/\bIBAN\b/, "An international bank account number. Its first two letters show the country."],
  [/\bSHA-256\b/, "A fingerprint of a file. If the file changes at all, the fingerprint changes, so it proves the evidence is untouched."],
  [/\bContent Credentials\b/, "A tamper-evident label some cameras and AI tools add to say how an image was made."],
  [/\burlscan\.io\b/, "A public service where people submit websites to be scanned. A site nobody has scanned is usually new or obscure."],
  [/\bRegistrar\b/, "The company the website name was bought from."],
  [/\bUTC[+−-]\d+(?::30)?\b/, "A clock setting. UTC+1 means one hour ahead of London winter time; US Central time is UTC−6."],
  [/\bHolehe\b/, "A tool that asks sign-up pages whether an email address already has an account."],
  [/\bSherlock\b|\bMaigret\b|\bsocialscan\b/, "A tool that checks many websites for an account with this username."],
  [/\bGravatar\b/, "A profile picture service linked to an email address, used by many websites."],
  [/\bWayback Machine\b/, "An archive of old copies of web pages, which shows how long a page has existed."],
  [/\bpig-butchering\b/, "A scam where someone builds trust over weeks, then steers you to a fake investment site."],
  [/\bTwilio\b/, "A phone company service that reports a number's line type and registered caller name."],
  [/\bKarma\b/, "Reddit's activity score. Long-lived real accounts usually have plenty."],
  [/\bIP address\b|\bIP-logger\b/, "An IP address is the number your internet connection uses. It reveals your rough location."],
  [/\bcheck digits?\b|\bbuilt-in checks?\b/, "Passports include sums calculated from their own numbers. A crude fake usually gets them wrong."],
];
const term = (label, tip) => el("button", { type: "button", class: "term", "data-tip": tip, text: label });
function glossarize(root) {
  // Wrap the first use of each jargon term in a container so it can be explained on hover, focus or tap.
  const skip = new Set(["A", "BUTTON", "TEXTAREA", "SCRIPT", "STYLE", "SELECT", "CODE", "SUMMARY"]);
  for (const box of root.querySelectorAll(".flag > span, dd, dt, th, .detail, .hint, h3, .sub-title, .kpi .sub, .badge")) {
    if (box.closest("tbody.rows")) continue;   // hundreds of rows would mean hundreds of extra Tab stops. The column heading explains it once
    for (const [rx, tip] of GLOSSARY) {
      const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
      let node;
      while ((node = walker.nextNode())) {
        let p = node.parentNode, blocked = false;
        while (p && p !== box.parentNode) { if (skip.has(p.nodeName)) { blocked = true; break; } p = p.parentNode; }
        if (blocked) continue;
        const m = rx.exec(node.nodeValue);
        if (!m) continue;
        const after = node.splitText(m.index);
        after.nodeValue = after.nodeValue.slice(m[0].length);
        after.parentNode.insertBefore(term(m[0], tip), after);
        break;
      }
    }
  }
}
(function tooltips() {
  let tip, current, hideTimer;
  function show(target) {
    const text = target.getAttribute("data-tip");
    if (!text) return;
    if (!tip) { tip = el("div", { id: "tip", role: "tooltip", hidden: true }); document.body.append(tip); }
    clearTimeout(hideTimer);
    if (current && current !== target) current.removeAttribute("aria-describedby");
    current = target;
    tip.textContent = text; tip.hidden = false;
    target.setAttribute("aria-describedby", "tip");
    const r = target.getBoundingClientRect(), t = tip.getBoundingClientRect();
    let top = r.top - t.height - 8;
    if (top < 8) top = r.bottom + 8;
    tip.style.top = top + "px";
    tip.style.left = Math.max(8, Math.min(r.left + r.width / 2 - t.width / 2, innerWidth - t.width - 8)) + "px";
  }
  function hide() {
    if (!tip) return;
    tip.hidden = true;
    if (current) current.removeAttribute("aria-describedby");
    current = null;
  }
  let openAtPress = null;  // what was already showing when the finger or button went down
  document.addEventListener("pointerdown", () => { openAtPress = tip && !tip.hidden ? current : null; }, true);
  const find = (e) => e.target && e.target.closest ? e.target.closest("[data-tip]") : null;
  document.addEventListener("pointerover", (e) => { const t = find(e); if (t && e.pointerType !== "touch") show(t); });
  document.addEventListener("pointerout", (e) => { if (find(e)) hideTimer = setTimeout(hide, 120); });
  document.addEventListener("focusin", (e) => { const t = find(e); if (t) show(t); });
  document.addEventListener("focusout", hide);
  document.addEventListener("click", (e) => { const t = find(e); if (t && t.classList.contains("term")) { openAtPress === t ? hide() : show(t); } else if (!t) hide(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hide(); });
  document.addEventListener("scroll", hide, true);
})();

// Closed sections are opened for printing, so the printout is complete.
addEventListener("beforeprint", () => document.querySelectorAll("details:not([open])").forEach((d) => { if (d.closest(".no-print")) return; d.open = true; d.dataset.printOpened = "1"; }));
addEventListener("afterprint", () => document.querySelectorAll("details[data-print-opened]").forEach((d) => { d.open = false; delete d.dataset.printOpened; }));
