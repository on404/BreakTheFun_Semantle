// Shared helpers for the pages; also the theme switch and the offline/app support.
(function () {
  "use strict";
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
  const fmtDate = (iso) => new Date(iso + "T00:00:00Z").toLocaleDateString(LOCALE,
    { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

  function msToNextRun() { // until the next 00:01 Israel time
    const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: IL, hour12: false,
      hour: "2-digit", minute: "2-digit", second: "2-digit" }).formatToParts(new Date()).map((x) => [x.type, x.value]));
    const since = ((+p.hour % 24) * 3600 + +p.minute * 60 + +p.second) * 1000;
    let ms = 60000 - since;
    if (ms <= 0) ms += 86400000;
    return ms;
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
    root.querySelectorAll("[data-i18n]").forEach((e) => { e.textContent = t(e.dataset.i18n); });
    root.querySelectorAll("[data-i18n-html]").forEach((e) => { e.innerHTML = raw(e.dataset.i18nHtml); });
    root.querySelectorAll("[data-i18n-aria]").forEach((e) => e.setAttribute("aria-label", t(e.dataset.i18nAria)));
    root.querySelectorAll("[data-i18n-title]").forEach((e) => e.setAttribute("title", t(e.dataset.i18nTitle)));
    root.querySelectorAll("[data-i18n-ph]").forEach((e) => e.setAttribute("placeholder", t(e.dataset.i18nPh)));
    if (document.body && document.body.dataset.title) document.title = t(document.body.dataset.title);
    const lb = document.getElementById("langBtn");
    if (lb) { lb.textContent = t("LANG"); lb.setAttribute("aria-label", t("LANGT")); lb.title = t("LANGT");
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
    if (m) m.content = currentTheme() === "light" ? "#f6f4ef" : "#0f1012";
  }
  document.addEventListener("DOMContentLoaded", () => {
    applyThemeColor();
    const b = $("themeBtn");
    if (b) b.onclick = () => {
      const next = currentTheme() === "light" ? "dark" : "light";
      document.documentElement.dataset.theme = next;
      store.set("theme", next);
      applyThemeColor();
      document.dispatchEvent(new CustomEvent("themechange"));
    };
  });

  // installable app + works offline with the last data it saw
  if ("serviceWorker" in navigator && location.protocol === "https:") {
    window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
  }

  window.BTF = { $, el, IL, todayUTC, dateIn, fmtDate, msToNextRun, store, toast, loadJSON, currentTheme,
                 LANG, LOCALE, t, tn, applyI18n };
})();
