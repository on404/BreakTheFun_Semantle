// BreakTheFun Semantle calculator: the browser-extension popup.
// The word model is packed in the extension (model/); each day's word and its 1000 closest
// words come from the site, the same files the site's own calculator uses.
(function () {
  "use strict";
  const SITE = "https://on404.github.io/BreakTheFun_Semantle/";
  const api = globalThis.browser || globalThis.chrome;
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

  // ---------- language (same texts as the site) ----------
  let LANG = "he";
  try { LANG = localStorage.getItem("lang") === "en" ? "en" : "he"; } catch (e) { /* private mode */ }
  const raw = (k) => (window.I18N[LANG] && window.I18N[LANG][k]) ?? window.I18N.he[k] ?? k;
  const t = (k, p = {}) => raw(k).replace(/\{(\w+)\}/g, (m, x) => (x in p ? p[x] : m));
  function tn(k, p = {}) {          // like t(), but {name} may be an element
    const out = [];
    raw(k).split(/(\{\w+\})/).forEach((part) => {
      const m = /^\{(\w+)\}$/.exec(part);
      if (!m) { if (part) out.push(document.createTextNode(part)); }
      else out.push(p[m[1]] instanceof Node ? p[m[1]] : document.createTextNode(m[1] in p ? String(p[m[1]]) : part));
    });
    return out;
  }
  document.documentElement.lang = LANG; document.documentElement.dir = LANG === "he" ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach((e) => { e.textContent = t(e.dataset.i18n); });
  document.querySelectorAll("[data-i18n-aria]").forEach((e) => e.setAttribute("aria-label", t(e.dataset.i18nAria)));
  document.querySelectorAll("[data-i18n-title]").forEach((e) => e.setAttribute("title", t(e.dataset.i18nTitle)));
  document.querySelectorAll("[data-i18n-ph]").forEach((e) => e.setAttribute("placeholder", t(e.dataset.i18nPh)));
  $("langBtn").textContent = t("LANG"); $("langBtn").title = t("LANGT"); $("langBtn").setAttribute("aria-label", t("LANGT"));
  $("langBtn").onclick = () => { try { localStorage.setItem("lang", LANG === "he" ? "en" : "he"); } catch (e) { /* ignore */ } location.reload(); };
  if (new URLSearchParams(location.search).has("tab")) document.body.classList.add("tab");
  const LOCALE = LANG === "he" ? "he-IL" : "en-GB";
  const fmtDate = (iso) => new Date(iso + "T00:00:00Z").toLocaleDateString(LOCALE, { timeZone: "UTC", day: "numeric", month: "short" });

  // ---------- saved data (extension storage, falls back to nothing) ----------
  const store = {
    get: async (k) => { try { const o = await api.storage.local.get(k); return o ? o[k] : undefined; } catch (e) { return undefined; } },
    set: async (k, v) => { try { await api.storage.local.set({ [k]: v }); } catch (e) { /* full or blocked: carry on */ } },
    del: async (k) => { try { await api.storage.local.remove(k); } catch (e) { /* ignore */ } },
    // keep the newest days only, so storage never fills up (each day is about 17 KB)
    prune: async (newest) => {
      try {
        const all = await api.storage.local.get(null), old = [];
        for (const k of Object.keys(all)) {
          const m = /^(top|target|tries):(\d+)$/.exec(k);
          if (m && +m[2] < newest - (m[1] === "tries" ? 60 : 14)) old.push(k);
        }
        if (old.length) await api.storage.local.remove(old);
      } catch (e) { /* ignore */ }
    },
  };
  // a past day's files never change: a saved copy is used without asking the site again
  async function savedOrSite(path, key) {
    const saved = await store.get(key);
    return saved !== undefined ? { data: saved, fresh: true } : fromSite(path, key);
  }
  // fetch from the site; keep a copy, and use the copy when the site can't be reached
  async function fromSite(path, key) {
    try {
      const r = await fetch(SITE + path, { cache: "no-cache" });
      if (!r.ok) throw new Error(r.status);
      const data = await r.json();
      if (key) store.set(key, data);
      return { data, fresh: true };
    } catch (e) {
      const data = key ? await store.get(key) : undefined;
      return { data, fresh: false };
    }
  }

  // ---------- the word model ----------
  let W, IDX, Q, SC, N, D;
  async function loadModel() {
    const [txt, buf] = await Promise.all([
      fetch("model/words.txt").then((r) => r.text()),
      fetch("model/vecs.bin").then((r) => r.arrayBuffer())]);
    const dv = new DataView(buf);
    N = dv.getUint32(4, true); D = dv.getUint32(8, true);
    SC = new Float32Array(buf.slice(12, 12 + 4 * N));
    Q = new Int8Array(buf, 12 + 4 * N, N * D);
    W = txt.split("\n"); IDX = new Map(W.map((w, i) => [w, i]));
  }
  const vec = (i) => { const v = new Float32Array(D), s = SC[i], o = i * D; for (let k = 0; k < D; k++) v[k] = Q[o + k] * s; return v; };
  const norm = (v) => { let s = 0; for (const x of v) s += x * x; s = Math.sqrt(s) || 1; return v.map((x) => x / s); };
  function nearest(v, k, skip) {
    const top = [];
    for (let i = 0; i < N; i++) {
      if (skip.has(i)) continue;
      let s = 0; const o = i * D; for (let j = 0; j < D; j++) s += Q[o + j] * v[j];
      s = 100 * s * SC[i];
      if (top.length < k || s > top[top.length - 1][1]) { top.push([i, s]); top.sort((a, b) => b[1] - a[1]); if (top.length > k) top.pop(); }
    }
    return top;
  }
  const clean = (w) => w.replace(/[֑-ׇ'"״׳]/g, "").trim();
  function parse(s) {
    const out = []; let sign = 1;
    for (const tok of s.replace(/[−–]/g, "-").split(/\s*([+\-])\s*|\s+/).filter((x) => x)) {
      if (tok === "+") sign = 1; else if (tok === "-") sign = -1; else { out.push([sign, clean(tok)]); sign = 1; }
    }
    return out.filter(([, w]) => w);
  }

  // ---------- the day's word ----------
  let DAY = null, revealed = false, DAYS = [];
  async function loadDay(entry) {
    DAY = null; revealed = false; $("revealBtn").textContent = t("C5");
    if (!entry) { $("vs").hidden = true; return; }
    let tv = null;
    if (IDX.has(entry.word)) tv = vec(IDX.get(entry.word));
    else {   // a newer word than the packed model: the site publishes its vector
      const { data } = await savedOrSite(`model/target/${entry.puzzle}.json`, `target:${entry.puzzle}`);
      if (data && Array.isArray(data.q) && data.q.length) tv = Float32Array.from(data.q, (x) => x * data.s);
    }
    if (!tv || tv.length !== D) { $("vs").hidden = true; return; }
    const { data: list0 } = await savedOrSite(`model/top/${entry.puzzle}.json`, `top:${entry.puzzle}`);
    const list = Array.isArray(list0) ? list0 : [];
    const top = new Map(); list.slice(0, 999).forEach(([w, sc], k) => top.set(w, [999 - k, sc]));
    const game = new Map();
    (entry.path || []).concat(entry.ladder || []).forEach(([w, sc, rk]) => game.set(w, [sc, rk > 0 ? rk : 0]));
    DAY = { v: tv, len: Math.hypot(...tv), puzzle: entry.puzzle, date: entry.date, word: entry.word, top, game,
            floor: list.length >= 999 ? list[998][1] : -100 };
    $("vs").hidden = false;
    $("vsLabel").textContent = t("C3", { n: DAY.puzzle });
    showTries();
  }
  function cosToDay(v) { let d = 0; for (let k = 0; k < D; k++) d += DAY.v[k] * v[k]; return 100 * d / DAY.len; }
  function rankOf(score, word) {
    if (word === DAY.word) return 1000;
    if (word && DAY.top.has(word)) return DAY.top.get(word)[0];
    if (score < DAY.floor) return 0;
    let above = 0; for (const [, sc] of DAY.top.values()) if (sc > score) above++;
    return Math.max(1, 999 - above);
  }
  function showScore(score, rank, fromGame, word = null) {   // word: a sum's top result
    const win = rank === 1000;
    $("vsLabel").textContent = (word ? t("C56", { word: "\u2068" + word + "\u2069", n: DAY.puzzle }) : t("C3", { n: DAY.puzzle }))
      + (revealed ? ` (${DAY.word})` : "");
    $("vsScore").textContent = win ? "100.00" : score.toFixed(2);
    const rk = $("vsRank"); rk.replaceChildren();
    if (win) rk.append(el("span", "win", t("C7")));
    else if (rank > 0) rk.append(...tn("C8", { rank: el("b", null, String(rank)) }), rank >= 990 ? t("C9") : rank >= 900 ? t("C10") : t("C11"));
    else rk.append(t("C12"));
    rk.append(el("div", "src", win ? "" : fromGame ? t("C13") : t("C14")));
    const bar = $("vsBar"); bar.className = win ? "win" : rank >= 900 ? "hot" : "";
    bar.style.width = (win ? 100 : rank > 0 ? 25 + rank * 0.07 : Math.max(2, Math.min(24, score / 2))) + "%";
  }

  // ---------- your tries, kept per puzzle ----------
  let TRIES = [];
  async function showTries() {
    TRIES = (await store.get(`tries:${DAY.puzzle}`)) || [];
    const list = TRIES.slice().sort((a, b) => b.score - a.score);
    $("triesSec").hidden = !list.length;
    const box = $("tries"); box.replaceChildren();
    if (!list.length) return;
    const tbl = el("table"), head = el("tr");
    ["C34", "C35", "C36"].forEach((h) => head.append(el("th", null, t(h))));
    tbl.append(head);
    list.slice(0, 30).forEach((x, k) => {
      const tr = el("tr", k === 0 ? "best" : null), w = el("td", "w", x.text); w.lang = "he";
      tr.append(w, el("td", "n", x.score.toFixed(2)), el("td", "n", x.rank === 1000 ? "🎉" : x.rank > 0 ? x.rank + "/1000" : t("C37")));
      tbl.append(tr);
    });
    box.append(tbl);
  }
  function addTry(text, score, rank) {
    if (!DAY) return;
    TRIES = TRIES.filter((x) => x.text !== text); TRIES.push({ text, score, rank });
    store.set(`tries:${DAY.puzzle}`, TRIES.slice(-200)); showTries();
  }
  $("clearBtn").onclick = () => { if (DAY) { store.del(`tries:${DAY.puzzle}`); TRIES = []; showTries(); } };

  // ---------- calculation ----------
  function fail(text) {
    const m = $("msg"); m.className = "msg err"; m.textContent = text;
    $("results").replaceChildren(); $("resNote").textContent = "";
    if (DAY) { $("vsScore").textContent = "–"; $("vsRank").textContent = ""; $("vsBar").style.width = "0"; }
  }
  function calculate(text, record = true) {
    const m = $("msg"); m.className = "msg"; m.textContent = "";
    const terms = parse(text);
    if (!terms.length) return fail(t("C17"));
    const missing = terms.filter(([, w]) => !IDX.has(w)).map(([, w]) => w);
    if (missing.length) return fail(t("C18", { words: missing.join(", ") }));
    const sum = new Float32Array(D);
    terms.forEach(([s, w]) => { const v = vec(IDX.get(w)); for (let k = 0; k < D; k++) sum[k] += s * v[k]; });
    let len = 0; for (const x of sum) len += x * x;
    if (len < 1e-9) return fail(t("C19"));
    const r = norm(sum);
    const typed = new Set(terms.map(([, w]) => IDX.get(w)));
    const incl = $("incl").checked;
    const top = nearest(r, 10, incl ? new Set() : typed);
    $("resNote").textContent = terms.length > 1 ? (incl ? t("K3") : t("K2")) : "";
    const ol = $("results"); ol.replaceChildren();
    top.forEach(([i, s]) => {
      const li = el("li", typed.has(i) ? "typed" : null), w = el("span", "w", W[i]);
      w.lang = "he"; w.style.setProperty("--pct", Math.max(0, s) + "%"); w.tabIndex = 0;
      const pick = () => { $("expr").value = W[i]; go(); };
      w.onclick = pick; w.onkeydown = (e) => { if (e.key === "Enter") pick(); };
      li.append(w, el("span", "s", s.toFixed(2))); ol.append(li);
    });
    if (DAY) {
      // as in the site's calculator, one word is scored: the word typed, or for a sum its top result
      const single = terms.length === 1 && terms[0][0] === 1 ? terms[0][1] : null;
      const word = single || W[top[0][0]];
      const game = word !== DAY.word && DAY.game.has(word) ? DAY.game.get(word) : null;
      const score = word === DAY.word ? 100 : game ? game[0] : DAY.top.has(word) ? DAY.top.get(word)[1] : cosToDay(norm(vec(IDX.get(word))));
      const rank = game && game[1] ? game[1] : rankOf(score, word);
      showScore(score, rank, !!game, single ? null : word);
      const pretty = terms.map(([s, w], k) => (k ? (s > 0 ? " + " : " − ") : s < 0 ? "−" : "") + w).join("");
      if (record) addTry(single ? pretty : `${pretty} ≈ ${word}`, score, rank);
    }
    const link = SITE + "calc.html#" + encodeURIComponent(text);
    $("fullLink").href = link; $("siteLink").href = link;
  }
  const go = (record = true) => { if (W) calculate($("expr").value, record); };
  $("form").onsubmit = (e) => { e.preventDefault(); go(); };
  $("incl").onchange = () => go();
  $("revealBtn").onclick = () => { if (!DAY) return; revealed = !revealed; $("revealBtn").textContent = revealed ? t("C6") : t("C5"); go(); };

  ["כלב", "שוקולד", "מלך - גבר + אישה"].forEach((x) => {
    const b = el("button", "chip ghost", x); b.type = "button"; b.lang = "he";
    b.onclick = () => { $("expr").value = x; go(); }; $("chips").append(b);
  });

  // ---------- start ----------
  // Saved days show at once; the site is asked in the background and only waited for when today's
  // puzzle isn't saved yet. (Started before the word model loads, so the two run side by side.)
  const IL = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jerusalem", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  const NOW = new Set([new Date().toISOString().slice(0, 10), IL]);
  const savedAnswers = store.get("answers");
  const freshAnswers = fromSite("data/days.json", "answers");   // the archive without old written hints
  const hasToday = (d) => Array.isArray(d) && d.some((e) => e && NOW.has(e.date) && e.word);
  function showDays(data, fresh) {
    DAYS = (Array.isArray(data) ? data : []).filter((e) => e && e.word && e.puzzle != null && e.date).sort((a, b) => (a.date < b.date ? 1 : -1)).slice(0, 60);
    const sel = $("daySel"), keep = sel.value; sel.replaceChildren();
    DAYS.forEach((e) => { const o = el("option", null, `#${e.puzzle} · ${fmtDate(e.date)}`); o.value = e.puzzle; sel.append(o); });
    const today = DAYS.find((e) => NOW.has(e.date));
    $("dayNote").textContent = !fresh && DAYS.length ? t("B4") : !today && DAYS.length ? t("B3") : "";
    if (!DAYS.length) { $("msg").textContent = t("B4"); }
    if (keep && DAYS.some((e) => String(e.puzzle) === keep)) sel.value = keep;
    if (DAYS.length) store.prune(Math.max(...DAYS.map((e) => +e.puzzle)));
    return today || DAYS[0];
  }
  async function setupDays() {
    const saved = await savedAnswers;
    let data = saved, fresh = true;
    if (!hasToday(saved)) ({ data, fresh } = await freshAnswers);
    else freshAnswers.then((r) => {           // refresh the list quietly (a later day, a fixed entry)
      if (r.fresh && JSON.stringify(r.data) !== JSON.stringify(saved)) showDays(r.data, true);
    });
    const pick = showDays(data, fresh);
    const sel = $("daySel");
    if (pick) sel.value = pick.puzzle;
    sel.onchange = async () => { await loadDay(DAYS.find((e) => String(e.puzzle) === sel.value)); go(); };
    await loadDay(pick);
  }
  async function startText() {
    let text = "";
    try { text = decodeURIComponent(location.hash.slice(1)); } catch (e) { /* broken link */ }
    const p = await store.get("pending");            // a word picked from the right-click menu
    if (p && Date.now() - p.at < 60000) { text = p.text; store.del("pending"); }
    return (text || "").slice(0, 300).trim();
  }
  loadModel().then(setupDays).then(startText).then((text) => {
    $("expr").value = text || "מלך";
    go(Boolean(text));                        // the opening example is not one of your tries
    $("expr").focus(); $("expr").select();
  }).catch(() => { $("results").replaceChildren(el("li", "loading", t("C20"))); });
})();
