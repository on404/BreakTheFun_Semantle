// Shared helpers for the pages; also the theme switch and the offline/app support.
(function () {
  "use strict";
  // Shown inside another site's frame (a trick to make people click things unawares)? Break out to
  // the real page, or hide the page when the frame doesn't allow that. GitHub Pages can't send the
  // header that forbids framing, so the page does it itself.
  if (window.top !== window.self) {
    let sameSite = false;
    try { sameSite = window.top.location.origin === window.location.origin; } catch (e) { /* another site */ }
    if (!sameSite) {
      document.documentElement.style.visibility = "hidden";   // browsers often refuse the break-out quietly
      try { window.top.location.replace(window.self.location.href); } catch (e) { /* stays hidden */ }
    }
  }
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  };
  const IL = "Asia/Jerusalem";
  const todayUTC = () => new Date().toISOString().slice(0, 10);
  const dateIn = (tz) => new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  let DATE_FMT = null;   // one formatter for every date on the page, made on first use
  const fmtDate = (iso) => (DATE_FMT ||= new Intl.DateTimeFormat(LOCALE,
    { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })).format(new Date(iso + "T00:00:00Z"));

  // The game picks a new word at 00:00 UTC (02:00 Israel in winter, 03:00 in summer), so the solver's
  // useful runs are the ones after that. Until the next of them (the schedule in daily.yml, UTC):
  const RUNS_UTC = [0, 1, 2].flatMap((h) => [1, 11, 21, 31, 41, 51].map((m) => [h, m])).concat([[5, 13]]);
  function msToNextRun(now = Date.now()) {
    const day = 86400000, start = now - (now % day);
    const next = RUNS_UTC.map(([h, m]) => start + (h * 60 + m) * 60000).map((t) => (t > now ? t : t + day));
    return Math.min(...next) - now;
  }

  // per-browser memory (hint progress, theme); may be unavailable, so never required
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, String(v)); } catch (e) { /* ignore */ } },
  };

  // ---- language: Hebrew by default, English on request (remembered per browser)
  const LANG = store.get("lang") === "en" ? "en" : "he";
  const LOCALE = LANG === "he" ? "he-IL" : undefined;
  const DICT = (window.I18N || {})[LANG] || {};
  const raw = (key) => DICT[key] ?? ((window.I18N || {}).en || {})[key] ?? key;
  function t(key, p = {}) { return raw(key).replace(/\{(\w+)\}/g, (m, k) => (k in p ? p[k] : m)); }
  // like t(), but values may be elements (returns a list for .append(...))
  function tn(key, p = {}) {
    const s = raw(key), out = []; let last = 0;
    s.replace(/\{(\w+)\}/g, (m, k, off) => { out.push(s.slice(last, off), k in p ? p[k] : m); last = off + m.length; return m; });
    out.push(s.slice(last));
    return out.filter((x) => x !== "");
  }
  function applyI18n(root = document) {
    const params = (e) => ({ n: e.dataset.n, g: e.dataset.g, s: e.dataset.s, m: e.dataset.month ? new Date(e.dataset.month + "-15T12:00:00Z").toLocaleDateString(LOCALE, { month: "long", year: "numeric", timeZone: "UTC" }) : undefined,
      date: e.dataset.date ? fmtDate(e.dataset.date) : undefined });
    root.querySelectorAll("[data-i18n]").forEach((e) => { e.textContent = t(e.dataset.i18n, params(e)); });
    root.querySelectorAll("[data-i18n-html]").forEach((e) => { e.innerHTML = raw(e.dataset.i18nHtml); });
    root.querySelectorAll("[data-i18n-aria]").forEach((e) => e.setAttribute("aria-label", t(e.dataset.i18nAria)));
    root.querySelectorAll("[data-i18n-title]").forEach((e) => e.setAttribute("title", t(e.dataset.i18nTitle)));
    root.querySelectorAll("[data-i18n-ph]").forEach((e) => e.setAttribute("placeholder", t(e.dataset.i18nPh)));
    if (document.body && document.body.dataset.title) document.title = t(document.body.dataset.title, params(document.body));
    const lb = document.getElementById("langBtn");
    if (lb) { lb.textContent = t("LANG"); lb.lang = LANG === "he" ? "en" : "he"; lb.setAttribute("aria-label", t("LANGT")); lb.title = t("LANGT");
      lb.onclick = () => { store.set("lang", LANG === "he" ? "en" : "he"); location.reload(); }; }
  }

  let toastTimer;
  function toast(msg) {
    const t = $("toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("on"), 2400);
  }

  const loadJSON = (url, fallback) =>
    fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : fallback)).catch(() => fallback);

  // theme: follows the system until the visitor picks one
  function currentTheme() {
    const set = document.documentElement.dataset.theme;
    if (set) return set;
    return matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }
  function applyThemeColor() {
    const m = document.querySelector('meta[name="theme-color"]');
    if (m) m.content = currentTheme() === "light" ? "#f9f5fb" : "#1d1524";
  }
  document.addEventListener("DOMContentLoaded", () => {
    applyThemeColor();
    if ("auto" in document.body.dataset) applyI18n();
    const b = $("themeBtn");
    if (b) b.onclick = () => {
      const next = currentTheme() === "light" ? "dark" : "light";
      document.documentElement.dataset.theme = next;
      store.set("theme", next);
      applyThemeColor();
      document.dispatchEvent(new CustomEvent("themechange"));
    };
  });

  // ---- "Break friend game": visitors ask for another game to crack ----------
  // Put the address that should receive requests here. While it is empty, requests open as a
  // pre-filled GitHub issue on the repo instead (GitHub emails the owner about new issues).
  const CONTACT_EMAIL = "";
  const ISSUES = "https://github.com/on404/BreakTheFun_Semantle/issues/new";
  function friendGame() {
    const foot = document.querySelector("footer");
    if (!foot || document.getElementById("friendBtn")) return;
    const sec = el("aside", "friend"); sec.setAttribute("aria-label", t("F1"));
    const txt = el("div"); txt.append(el("p", null, t("F2")));
    const open = el("button", null, t("F1")); open.type = "button"; open.id = "friendBtn";
    sec.append(txt, open);
    foot.before(sec);

    const dlg = el("dialog", "friendDlg"); dlg.setAttribute("aria-labelledby", "friendT");
    const form = el("form"); form.method = "dialog"; form.noValidate = true;
    const h = el("h3", null, t("F1")); h.id = "friendT";
    const field = (id, label, tag = "input") => {
      const wrap = el("label", "fld"), inp = el(tag); inp.id = id; inp.name = id; inp.dir = "auto";
      wrap.append(el("span", null, label), inp); return [wrap, inp];
    };
    const [f1, name] = field("fgName", t("F4")); name.required = true; name.maxLength = 80; name.autocomplete = "off";
    const [f2, link] = field("fgLink", t("F5")); link.type = "url"; link.placeholder = "https://"; link.dir = "ltr";
    const [f3, note] = field("fgNote", t("F6"), "textarea"); note.rows = 3; note.maxLength = 1000;
    const err = el("div", "ferr"); err.setAttribute("role", "alert");
    const how = el("p", "fhow", CONTACT_EMAIL ? t("F10") : t("F11"));
    const row = el("div", "frow");
    const send = el("button", null, CONTACT_EMAIL ? t("F7") : t("F12")); send.type = "submit"; send.value = "send";
    const cancel = el("button", "ghost", t("F8")); cancel.type = "button"; cancel.onclick = () => dlg.close();
    row.append(send, cancel);
    form.append(h, el("p", "fsub", t("F2")), f1, f2, f3, err, how, row);
    dlg.append(form); document.body.append(dlg);

    open.onclick = () => { err.textContent = ""; dlg.showModal(); name.focus(); };
    name.oninput = () => { err.textContent = ""; };
    form.onsubmit = (e) => {
      e.preventDefault();
      const game = name.value.trim();
      if (!game) { err.textContent = t("F9"); name.focus(); return; }
      const subject = `Break friend game: ${game}`;
      const body = [`${t("F13")}: ${game}`, link.value.trim() && `${t("F14")}: ${link.value.trim()}`,
                    note.value.trim() && `${t("F15")}:\n${note.value.trim()}`, "", t("F16")].filter((x) => x !== "" && x !== false).join("\n");
      const url = CONTACT_EMAIL
        ? `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`
        : `${ISSUES}?title=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
      if (CONTACT_EMAIL) location.href = url; else window.open(url, "_blank", "noopener");
      dlg.close(); form.reset(); toast(t("F17"));
    };
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", friendGame); else friendGame();

  // installable app + works offline with the last data it saw
  if ("serviceWorker" in navigator && location.protocol === "https:") {
    window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
  }

  // fills a scrolling box's table a few rows at a time, adding more as the reader nears the end.
  // Returns a function that adds rows until the one with the given id is there (for links to a day)
  function growingRows(box, table, items, row) {
    const left = items.slice(), more = () => left.splice(0, 30).forEach((x) => table.append(row(x)));
    more();
    box.addEventListener("scroll", () => { if (left.length && box.scrollTop + box.clientHeight > box.scrollHeight - 300) more(); }, { passive: true });
    return (id) => { while (left.length && !document.getElementById(id)) more(); };
  }

  window.BTF = { growingRows, $, el, IL, todayUTC, dateIn, fmtDate, msToNextRun, store, toast, loadJSON, currentTheme,
                 LANG, LOCALE, t, tn, applyI18n };
})();
