// The calculator page: word model, scores, 3D view, axes, comparison and games.
(function () {
  "use strict";
  const { $, el, t, applyI18n } = window.BTF;
  applyI18n();
  const EXAMPLES = ["מלך - גבר + אישה", "שווארמה - פיתה + לאפה", "חתול - מיאו + נביחה", "חיפה - ים + מדבר", "סטודנט - כסף + מבחנים",
                    "חורף - גשם + שמש", "קפה - שינה + בוקר", "חופשה - עבודה + טיסה", "מחשב - מקלדת"];
  let W = null, D = 0, N = 0, Q = null, SC = null, IDX = null;  // the model
  let DAY = null;           // {puzzle, date, word, i, top: Map(word -> [rank, score]), floor}
  let revealed = false;
  const tries = new Map();  // per puzzle: [{text, score, rank}]

  // ---------- model ----------
  // read a response while moving the bar; without a usable length the bar stays indeterminate
  async function withProgress(r) {
    const bar = $("loadBar"), total = +r.headers.get("content-length") || 0;
    if (!r.body || !total || r.headers.get("content-encoding")) return r.arrayBuffer();
    const out = new Uint8Array(total), rd = r.body.getReader();
    let got = 0;
    for (;;) {
      const { done, value } = await rd.read();
      if (done) break;
      if (got + value.length > total) return null;   // length was wrong: give up on the bar
      out.set(value, got); got += value.length;
      if (bar) bar.value = got / total;
    }
    return out.buffer;
  }
  // the word list is small and arrives first: it already tells which words the calculator knows
  const wordsP = fetch("model/words.txt").then((r) => { if (!r.ok) throw 0; return r.text(); });
  let KNOWN = null;
  wordsP.then((txt) => { KNOWN = new Set(txt.split("\n")); if (EARLY && earlyText) early(earlyText); }, () => {});
  async function loadModel() {
    const [txt, buf] = await Promise.all([
      wordsP,
      fetch("model/vecs.bin").then((r) => { if (!r.ok) throw 0; return withProgress(r); })]);
    if (!buf) throw 0;
    const dv = new DataView(buf);
    N = dv.getUint32(4, true); D = dv.getUint32(8, true);
    SC = new Float32Array(buf.slice(12, 12 + 4 * N));
    Q = new Int8Array(buf, 12 + 4 * N, N * D);
    W = txt.split("\n"); IDX = new Map(W.map((w, i) => [w, i]));
  }
  const vec = (i) => { const v = new Float32Array(D), s = SC[i], o = i * D; for (let k = 0; k < D; k++) v[k] = Q[o + k] * s; return v; };
  const norm = (v) => { let s = 0; for (const x of v) s += x * x; s = Math.sqrt(s) || 1; return v.map((x) => x / s); };
  function nearest(v, k, skip) {           // v normalised; scores = 100 * cosine
    const sc = new Float32Array(N);
    for (let i = 0; i < N; i++) { let s = 0; const o = i * D; for (let j = 0; j < D; j++) s += Q[o + j] * v[j]; sc[i] = 100 * s * SC[i]; }
    const top = [];
    for (let i = 0; i < N; i++) {
      if (skip.has(i)) continue;
      if (top.length < k || sc[i] > top[top.length - 1][1]) {
        top.push([i, sc[i]]); top.sort((a, b) => b[1] - a[1]); if (top.length > k) top.pop();
      }
    }
    return { top, sc };
  }
  const clean = (w) => w.replace(/[֑-ׇ'"״׳]/g, "").trim();  // drop niqqud and quote marks, as the game does

  // "מלך - גבר + אישה" -> [[+1,"מלך"], [-1,"גבר"], [+1,"אישה"]]
  function parse(s) {
    const out = []; let sign = 1;
    for (const tok of s.replace(/[−–]/g, "-").split(/\s*([+\-])\s*|\s+/).filter((t) => t)) {
      if (tok === "+") sign = 1; else if (tok === "-") sign = -1; else { out.push([sign, clean(tok)]); sign = 1; }
    }
    return out.filter(([, w]) => w);
  }

  // ---------- the day's word ----------
  function cosToDay(v) {                     // v normalised -> score x100 against the day's word
    const o = DAY.i * D, s = SC[DAY.i]; let d = 0;
    for (let k = 0; k < D; k++) d += Q[o + k] * v[k];
    return 100 * d * s / DAY.len;     // divided by the day's word's length, as in the explanation
  }
  // game-style rank: 1000 = the word, 999 = its closest word ... 1 = its 999th; 0 = outside ("cold")
  function rankOf(score, word) {
    if (word === DAY.word) return 1000;
    if (word && DAY.top.has(word)) return DAY.top.get(word)[0];
    if (score < DAY.floor) return 0;
    let above = 0; for (const [, sc] of DAY.top.values()) if (sc > score) above++;
    return Math.max(1, 999 - above);
  }
  // ---------- before the model arrives ----------
  // the day list and today's top-1000 list are small, so they download alongside the 5 MB model; until
  // the model is in, a single word from that list (or one the game itself scored) already gets its
  // score and rank, exactly the numbers the full calculation gives for it
  const answersP = window.BTF.loadJSON("data/days.json", []);   // the archive without old written hints
  const topLists = new Map();      // puzzle -> its top-1000 list (a promise, fetched once)
  const topList = (p) => { if (!topLists.has(p)) topLists.set(p, window.BTF.loadJSON(`model/top/${p}.json`, [])); return topLists.get(p); };
  const topMap = (list) => { const m = new Map(); list.slice(0, 999).forEach(([w, sc], k) => m.set(w, [999 - k, sc])); return m; };
  const gameMap = (entry) => {     // words the game itself has scored that day (solver guesses, hint words)
    const m = new Map(); (entry.path || []).concat(entry.ladder || []).forEach(([w, sc, rk]) => m.set(w, [sc, rk > 0 ? rk : 0])); return m;
  };
  const newestFirst = (data) => (Array.isArray(data) ? data : []).filter((e) => e.word).sort((a, b) => (a.date < b.date ? 1 : -1));
  const todayOf = (days) => { const now = new Set([window.BTF.todayUTC(), window.BTF.dateIn(window.BTF.IL)]); return days.find((e) => now.has(e.date)) || days[0]; };
  let EARLY = null, earlyText = "";
  answersP.then(async (data) => {
    const e = todayOf(newestFirst(data));
    if (!e || W) return;
    const list = await topList(e.puzzle);
    if (W) return;
    EARLY = { puzzle: e.puzzle, word: e.word, top: topMap(list), game: gameMap(e) };
    const asked = earlyText || fromHash();
    if (asked) { $("expr").value = asked; early(asked); }
  });
  function early(text) {
    earlyText = text;
    const terms = parse(text), w = terms.length === 1 && terms[0][0] > 0 ? terms[0][1] : null, E = EARLY;
    const hit = !E || !w || !KNOWN || !KNOWN.has(w) ? null : w === E.word ? [100, 1000, false] : E.game.has(w) ? [E.game.get(w)[0], E.game.get(w)[1], true]
      : E.top.has(w) ? [E.top.get(w)[1], E.top.get(w)[0], false] : null;
    const clear = () => { $("vsScore").textContent = "–"; $("vsRank").textContent = ""; $("vsBar").style.width = "0"; };
    if (KNOWN) {                         // the same messages the full calculation gives
      if (!terms.length) { clear(); fail(t("C17")); return; }
      const missing = terms.filter(([, x]) => !KNOWN.has(x)).map(([, x]) => x);
      if (missing.length) { clear(); fail(t("C18", { words: missing.join(", ") })); return; }
    }
    const msg = $("msg"); msg.className = "msg";
    if (hit) { msg.dir = window.BTF.LANG === "he" ? "rtl" : "ltr"; msg.textContent = t("C16", { word: w }); }   // as calculate() says it
    else { msg.dir = window.BTF.LANG === "he" ? "rtl" : "ltr"; msg.textContent = t("C21"); }
    if (hit) { showScore(hit[0], hit[1], hit[2], E); $("vs").hidden = false; }
    else clear();                        // no stale score from an earlier word
  }

  async function loadDay(entry) {
    if (!entry || !IDX.has(entry.word)) { DAY = null; $("vs").hidden = true; return; }
    const list = await topList(entry.puzzle);
    const top = topMap(list), game = gameMap(entry);
    const tv = vec(IDX.get(entry.word));
    DAY = { len: Math.hypot(...tv), puzzle: entry.puzzle, date: entry.date, word: entry.word, i: IDX.get(entry.word), top, game,
            floor: list.length >= 999 ? list[998][1] : -100, closest: list.length ? list[0][1] : 100 };
    revealed = false; $("revealBtn").textContent = t("C5");
    $("vs").hidden = false;
    showTries();
  }
  function showScore(score, rank, fromGame, day = DAY) {
    const win = rank === 1000;
    $("vsLabel").textContent = t("C3", { n: day.puzzle }) + (revealed ? ` (${day.word})` : "");
    $("vsScore").textContent = win ? "100.00" : score.toFixed(2);
    const rk = $("vsRank"); rk.replaceChildren();
    if (win) rk.append(el("span", "win", t("C7")));
    else if (rank > 0) rk.append(...window.BTF.tn("C8", { rank: el("b", null, String(rank)) }), rank >= 990 ? t("C9") : rank >= 900 ? t("C10") : t("C11"));
    else rk.append(t("C12"));
    rk.append(el("div", "src", win ? "" : fromGame ? t("C13") : t("C14")));
    const bar = $("vsBar"); bar.className = win ? "win" : rank >= 900 ? "hot" : "";
    bar.style.width = (win ? 100 : rank > 0 ? 25 + rank * 0.07 : Math.max(2, Math.min(24, score / 2))) + "%";
  }
  function showTries() {
    const list = (tries.get(DAY.puzzle) || []).slice().sort((a, b) => b.score - a.score);
    $("triesH").hidden = !list.length;
    const box = $("tries"); box.replaceChildren();
    if (!list.length) return;
    const tbl = el("table", "tries"), head = el("tr");
    ["C34", "C35", "C36"].forEach((h) => head.append(el("th", null, t(h))));
    tbl.append(head);
    list.forEach((x, k) => {
      const tr = el("tr", k === 0 ? "best" : null), w = el("td", "w", x.text); w.lang = "he";
      tr.append(w, el("td", "mono", x.score.toFixed(2)), el("td", "mono", x.rank === 1000 ? "🎉" : x.rank > 0 ? x.rank + "/1000" : t("C37")));
      tbl.append(tr);
    });
    box.append(tbl);
  }

  // ---------- calculation ----------
  let scene = null;
  function fail(text) {
    const msg = $("msg"); msg.className = "msg err"; msg.dir = "ltr"; msg.textContent = text;
    if (DAY) { $("vsScore").textContent = "–"; $("vsRank").textContent = ""; $("vsBar").style.width = "0"; }
    $("explain").hidden = $("explainH").hidden = true;
    $("results").replaceChildren(); scene = null; redraw();
  }
  function calculate(text) {
    const msg = $("msg"); msg.className = "msg"; msg.textContent = "";
    const terms = parse(text);
    if (!terms.length) { fail(t("C17")); return; }
    const missing = terms.filter(([, w]) => !IDX.has(w)).map(([, w]) => w);
    if (missing.length) { fail(t("C18", { words: missing.join(", ") })); return; }
    const sum = new Float32Array(D);
    terms.forEach(([s, w]) => { const v = vec(IDX.get(w)); for (let k = 0; k < D; k++) sum[k] += s * v[k]; });
    let len = 0; for (const x of sum) len += x * x;
    if (len < 1e-9) { fail(t("C19")); return; }
    const r = norm(sum);
    const typed = new Set(terms.map(([, w]) => IDX.get(w)));
    const incl = $("incl").checked;
    const { top } = nearest(r, 10, incl ? new Set() : typed);
    $("resNote").textContent = terms.length > 1 ? (incl ? t("K3") : t("K2")) : "";
    const ol = $("results"); ol.replaceChildren();
    top.forEach(([i, s], k) => {
      const li = el("li", typed.has(i) ? "typed" : null); const w = el("span", "w", W[i]); w.lang = "he"; w.title = "Calculate from this word";
      w.style.setProperty("--pct", Math.max(0, Math.min(100, s)) + "%");
      w.onclick = () => { $("expr").value = W[i]; go(); };
      li.append(el("span", "n", k + 1), w, el("span", "s", s.toFixed(2))); ol.append(li);
    });
    msg.dir = terms.length > 1 || window.BTF.LANG === "he" ? "rtl" : "ltr";
    msg.textContent = terms.length > 1
      ? t("C15", { sum: terms.map(([s, w], k) => (k ? (s > 0 ? " + " : " − ") : s > 0 ? "" : "− ") + w).join(""), word: W[top[0][0]], score: top[0][1].toFixed(2) })
      : t("C16", { word: terms[0][1] });
    // points for the 3D view
    const pts = terms.map(([s, w]) => ({ v: vec(IDX.get(w)), label: w, sign: s > 0 ? "+" : "−", kind: s > 0 ? "plus" : "minus" }));
    if (terms.length > 1) pts.push({ v: r, label: t("G17"), sign: "=", kind: "result" });
    top.filter(([i]) => !typed.has(i)).slice(0, 8).forEach(([i], k) => pts.push({ v: vec(i), label: W[i], kind: "near", rank: k }));
    if (DAY) {
      const single = terms.length === 1 && terms[0][0] > 0 ? terms[0][1] : null;
      const fromGame = single && single !== DAY.word && DAY.game.has(single) ? DAY.game.get(single) : null;
      const exact = single && DAY.top.has(single) ? DAY.top.get(single)[1] : null;
      const score = single === DAY.word ? 100 : fromGame ? fromGame[0] : exact != null ? exact : cosToDay(r);
      const rank = fromGame ? fromGame[1] : rankOf(score, single);
      showScore(score, rank, !!fromGame);
      const key = DAY.puzzle, list = tries.get(key) || [];
      const pretty = terms.map(([s, w], k) => (k ? (s > 0 ? " + " : " − ") : s > 0 ? "" : "− ") + w).join("");
      if (!list.some((x) => x.text === pretty)) list.push({ text: pretty, score, rank });
      tries.set(key, list); showTries();
      pts.push({ v: vec(DAY.i), label: revealed ? DAY.word : "?", kind: "target", rank: -1 });
      // a word sum is explained through one word: the top result, scored like a single typed word
      let ex = { parts: terms.map(([s, w]) => ({ sign: s, word: w, v: vec(IDX.get(w)) })),
                 gameScore: fromGame ? fromGame[0] : null, rank: { rank, floor: DAY.floor, closest: DAY.closest } };
      if (!single) {
        const wi = top[0][0], word = W[wi];
        const g = word !== DAY.word && DAY.game.has(word) ? DAY.game.get(word) : null;
        const sc = word === DAY.word ? 100 : g ? g[0] : DAY.top.has(word) ? DAY.top.get(word)[1] : cosToDay(norm(vec(wi)));
        ex = { parts: [{ sign: 1, word, v: vec(wi) }], gameScore: g ? g[0] : null,
               rank: { rank: g ? g[1] : rankOf(sc, word), floor: DAY.floor, closest: DAY.closest }, from: { sum: pretty, word } };
      }
      window.Explain.render($("explain"), { ...ex, target: { label: revealed ? DAY.word : t("X2"), he: true, v: vec(DAY.i) } });
      $("explain").hidden = $("explainH").hidden = false;
      $("explain").classList.remove("pending"); $("explain").removeAttribute("aria-busy");
    }
    scene = project(pts); redraw();
    LAST = { pts, r };
    pointsTable(); drawAxes();
    try { history.replaceState(null, "", "#" + encodeURIComponent(text)); } catch (e) { /* ignore */ }
  }

  // ---------- text version of the 3D picture ----------
  let LAST = null;
  const cosv = (a, b) => { let d = 0, na = 0, nb = 0; for (let k = 0; k < D; k++) { d += a[k] * b[k]; na += a[k] * a[k]; nb += b[k] * b[k]; } return 100 * d / (Math.sqrt(na * nb) || 1); };
  const KIND = { plus: "K5", minus: "K6", result: "K7", near: "K8", target: "K9" };
  function table(head, rows) {
    const tb = el("table"), hr = el("tr"); head.forEach((h) => hr.append(el("th", null, h))); tb.append(hr);
    rows.forEach((r) => { const tr = el("tr"); r.forEach(([cls, v], k) => { const td = el("td", cls, v); if (k === 0) td.lang = "he"; tr.append(td); }); tb.append(tr); });
    return tb;
  }
  function pointsTable() {
    if (!LAST) return;
    $("ptsTable").replaceChildren(table([t("K24"), t("K25"), t("K26")],
      LAST.pts.map((p) => [["w", p.label], [null, t(KIND[p.kind])], ["mono", p.kind === "result" ? "100.00" : cosv(p.v, LAST.r).toFixed(2)]])));
  }

  // ---------- your own axes ----------
  const AX_PRESETS = [["גבר", "אישה", "ילד", "זקן"], ["קר", "חם", "קטן", "גדול"], ["עני", "עשיר", "רע", "טוב"], ["לילה", "יום", "ישן", "חדש"], ["כפר", "עיר", "ים", "מדבר"]];
  let AX = null;          // {words:[xa,xb,ya,yb], dirs}
  function setAxes(words) {
    const miss = words.filter((w) => !IDX.has(w));
    if (words.some((w) => !w)) { $("axMsg").className = "msg err"; $("axMsg").textContent = t("K27"); return false; }
    if (miss.length) { $("axMsg").className = "msg err"; $("axMsg").textContent = t("C18", { words: miss.join(", ") }); return false; }
    $("axMsg").className = "msg"; $("axMsg").textContent = "";
    AX = { words, v: words.map((w) => vec(IDX.get(w))) };
    ["xa", "xb", "ya", "yb"].forEach((id, k) => ($(id).value = words[k]));
    return true;
  }
  // x = closeness to the second word minus closeness to the first, in game points
  const place = (v) => [cosv(v, AX.v[1]) - cosv(v, AX.v[0]), cosv(v, AX.v[3]) - cosv(v, AX.v[2])];
  function axPoints() {
    const out = AX.words.map((w, k) => ({ label: w, v: AX.v[k], kind: "axis" }));
    if (LAST) LAST.pts.forEach((p) => { if (!AX.words.includes(p.label)) out.push(p); });
    return out.map((p) => ({ ...p, xy: place(p.v) }));
  }
  const axc = $("ax"), actx = axc.getContext("2d");
  function drawAxes() {
    if (!AX || !W) return;
    const dpr = window.devicePixelRatio || 1, w = axc.clientWidth, h = axc.clientHeight;
    if (!w) return;
    axc.width = w * dpr; axc.height = h * dpr; actx.setTransform(dpr, 0, 0, dpr, 0, 0); actx.clearRect(0, 0, w, h);
    const pts = axPoints();
    let m = 5; pts.forEach((p) => p.xy.forEach((x) => (m = Math.max(m, Math.abs(x)))));
    m *= 1.08;
    const rtl = document.documentElement.dir === "rtl", sx = rtl ? -1 : 1;   // the first word sits where the form puts it
    const pad = 34, X = (x) => w / 2 + sx * (x / m) * (w / 2 - pad), Y = (y) => h / 2 - (y / m) * (h / 2 - pad);
    const col = { plus: css("--cool"), minus: css("--hot"), result: css("--ok"), near: css("--dim"), target: css("--warm"), axis: css("--ink") };
    const line = css("--line"), ink = css("--ink"), dim = css("--dim"), bg = css("--bg");
    actx.strokeStyle = line; actx.lineWidth = 1;
    actx.beginPath(); actx.moveTo(pad / 2, h / 2); actx.lineTo(w - pad / 2, h / 2); actx.moveTo(w / 2, pad / 2); actx.lineTo(w / 2, h - pad / 2); actx.stroke();
    // end labels of each direction
    actx.font = `700 14px Rubik, sans-serif`; actx.fillStyle = dim; actx.direction = "rtl";
    const [lw, rw] = rtl ? [AX.words[1], AX.words[0]] : [AX.words[0], AX.words[1]];
    actx.textAlign = "left"; actx.fillText("◂ " + lw, 6, h / 2 + 18);
    actx.textAlign = "right"; actx.fillText(rw + " ▸", w - 6, h / 2 + 18);
    actx.textAlign = "start"; actx.direction = "ltr"; actx.fillText("▴ " + AX.words[3], w / 2 + 6, 16); actx.fillText("▾ " + AX.words[2], w / 2 + 6, h - 8);
    actx.font = "11px " + css("--mono"); actx.textAlign = "left";
    actx.fillText(`±${m.toFixed(0)}`, 6, 14);
    const order = pts.slice().sort((a, b) => (a.kind === "near") - (b.kind === "near") || (a.rank || 0) - (b.rank || 0));
    const boxes = [];
    order.reverse().forEach((p) => {        // dots: near words first, so the important ones sit on top
      const x = X(p.xy[0]), y = Y(p.xy[1]), c = col[p.kind];
      actx.fillStyle = c; actx.strokeStyle = bg; actx.lineWidth = 2; actx.beginPath();
      if (p.kind === "target") { const r = 7; actx.moveTo(x, y - r); actx.lineTo(x + r, y); actx.lineTo(x, y + r); actx.lineTo(x - r, y); actx.closePath(); }
      else actx.arc(x, y, p.kind === "near" ? 4 : p.kind === "axis" ? 3.5 : 6, 0, 7);
      actx.fill(); actx.stroke();
    });
    order.reverse().forEach((p) => {        // labels: important first, skip near-word labels that collide
      const x = X(p.xy[0]), y = Y(p.xy[1]), big = p.kind !== "near" && p.kind !== "axis";
      actx.font = `${big ? 800 : 400} ${big ? 16 : 13}px Rubik, sans-serif`; actx.direction = "rtl"; actx.textAlign = "center";
      const tw = actx.measureText(p.label).width, lx = Math.max(tw / 2 + 4, Math.min(w - tw / 2 - 4, x));
      const bx = { x0: lx - tw / 2, x1: lx + tw / 2, y0: y - 24, y1: y - 8 };
      if (!big && boxes.some((b) => bx.x0 < b.x1 && bx.x1 > b.x0 && bx.y0 < b.y1 && bx.y1 > b.y0)) return;
      boxes.push(bx);
      actx.lineWidth = 4; actx.strokeStyle = bg; actx.fillStyle = big ? ink : dim;
      actx.strokeText(p.label, lx, y - 10); actx.fillText(p.label, lx, y - 10);
    });
    $("axTable").replaceChildren(table([t("K24"), t("K25"), `${AX.words[0]} ↔ ${AX.words[1]}`, `${AX.words[2]} ↔ ${AX.words[3]}`],
      pts.map((p) => [["w", p.label], [null, p.kind === "axis" ? t("K28") : t(KIND[p.kind])], ["mono", p.xy[0].toFixed(1)], ["mono", p.xy[1].toFixed(1)]])));
  }
  $("axForm").onsubmit = (e) => { e.preventDefault(); if (W && setAxes(["xa", "xb", "ya", "yb"].map((id) => clean($(id).value)))) drawAxes(); };
  AX_PRESETS.forEach((p) => { const b = el("button", "chip", `${p[0]}↔${p[1]} · ${p[2]}↔${p[3]}`); b.type = "button"; b.lang = "he";
    b.onclick = () => { if (W && setAxes(p)) drawAxes(); }; $("axChips").append(b); });
  window.addEventListener("resize", () => drawAxes());

  // ---------- games ----------
  let GAME = "closer", G = null, gOk = 0, gN = 0;
  // everyday nouns, so the games use words people know (not inflected forms or names)
  const GAME_WORDS = "כלב חתול סוס פרה עז כבש חמור אריה נמר זאב שועל דוב פיל קוף זברה ארנב עכבר נחש צב צפרדע דג כריש לוויתן דולפין תמנון ציפור נשר יונה תרנגול ברווז ינשוף תוכי דבורה נמלה פרפר זבוב יתוש עכביש לחם חלב גבינה ביצה בשר עוף אורז פסטה פיצה מרק סלט עוגה עוגייה שוקולד גלידה דבש סוכר מלח פלפל תפוח בננה תפוז לימון ענבים אבטיח תות עגבנייה מלפפון גזר בצל שום אדמה קפה תה מיץ יין בירה מים ראש יד רגל עין אוזן אף פה שן לשון לב בטן גב כתף ברך אצבע שיער עור עצם דם מוח אבא אמא אח אחות סבא סבתא דוד דודה בן בת תינוק ילד ילדה נער אישה גבר חבר שכן מורה רופא שוטר חייל טבח נהג טייס צייר זמר שחקן סופר עורך מהנדס חקלאי דייג בית חדר מטבח מקלחת מיטה כיסא שולחן ארון דלת חלון קיר תקרה רצפה מנורה מראה שטיח כרית שמיכה מקרר תנור כיריים כוס צלחת סכין מזלג כפית סיר מחבת עיר כפר רחוב כביש גשר נמל שדה יער הר גבעה עמק נהר אגם ים חוף מדבר אי מערה סלע חול אבן עץ פרח דשא עלה שורש שמש ירח כוכב שמיים ענן גשם שלג רוח סערה ברק רעם קשת ערפל חורף קיץ אביב סתיו בוקר ערב לילה מכונית אוטובוס רכבת מטוס אונייה סירה אופניים אופנוע משאית מונית מסוק טיל חולצה מכנסיים שמלה חצאית מעיל כובע נעל גרב כפפה צעיף חגורה משקפיים טבעת שעון תיק ארנק שמחה עצב כעס פחד אהבה שנאה קנאה גאווה בושה תקווה געגוע בדידות כדורגל כדורסל טניס שחייה ריצה אגרוף שחמט גיטרה פסנתר כינור תוף חליל שיר מנגינה ריקוד ספר עט עיפרון מחברת מכתב עיתון מחשב טלפון מצלמה מסך מקלדת כסף בנק מחיר שוק חנות קניון מסעדה מוזיאון ספרייה גן אוניברסיטה אדום כחול ירוק צהוב שחור לבן סגול ורוד כתום אפור זהב ברזל נחושת זכוכית פלסטיק נייר בד מלך מלכה נסיך נסיכה מלחמה שלום צבא נשק חרב מגן טירה".split(" ");
  let pool = null, S = null, PN = 0;
  const pick = (a) => a[Math.floor(Math.random() * a.length)];
  const shuffle = (a) => { for (let k = a.length - 1; k > 0; k--) { const j = Math.floor(Math.random() * (k + 1)); [a[k], a[j]] = [a[j], a[k]]; } return a; };
  // pool positions p, q -> score between the two words (all pairs worked out once)
  const sm = (p, q) => S[p * PN + q];
  const sim = (i, j) => cosv(vec(i), vec(j));   // by word number, for showing the scores
  function setupPool() {
    pool = GAME_WORDS.filter((w) => IDX.has(w)).map((w) => IDX.get(w)); PN = pool.length;
    const V = pool.map((i) => norm(vec(i))); S = new Float32Array(PN * PN);
    for (let p = 0; p < PN; p++) for (let q = p; q < PN; q++) { let d = 0; for (let k = 0; k < D; k++) d += V[p][k] * V[q][k]; S[p * PN + q] = S[q * PN + p] = 100 * d; }
  }
  const nearestP = (p, from, to) => [...Array(PN).keys()].filter((q) => q !== p).sort((x, y) => sm(p, y) - sm(p, x)).slice(from, to);

  // ---- difficulty: easy / medium / hard. Starts easy and moves up after 3 right answers in a
  // row, until the player picks a level, which then stays.
  const LEVELS = ["easy", "medium", "hard", "impossible"];
  // which is closer: the close word scores at least `min`; the gap between the two options is in
  // [gapLo, gapHi); the other option scores at least `farMin` (on hard both options are related)
  const CLOSER = { easy: { min: 50, gapLo: 30, gapHi: 999, farMin: -99 }, medium: { min: 38, gapLo: 14, gapHi: 30, farMin: 5 },
                   hard: { min: 30, gapLo: 3, gapHi: 12, farMin: 20 },
                   impossible: { min: 35, gapLo: 0.5, gapHi: 3, farMin: 30 } };
  // odd one out: the three belong together (each pair at least `group`); the odd word's best
  // score with any of them is in [oddLo, oddHi); and its average is lower than the next by [mLo, mHi)
  const ODD = { easy: { group: 50, oddLo: -99, oddHi: 15, mLo: 22, mHi: 999 }, medium: { group: 42, oddLo: 8, oddHi: 30, mLo: 10, mHi: 22 },
                hard: { group: 38, oddLo: 22, oddHi: 50, mLo: 3, mHi: 10 },
                impossible: { group: 35, oddLo: 35, oddHi: 99, mLo: 0.5, mHi: 3 } };
  let LEVEL = "easy", AUTO = true, streak = 0;
  function roundCloser(L) {
    for (let tries = 0; tries < 400; tries++) {
      const a = Math.floor(Math.random() * PN), c1 = pick(nearestP(a, 0, 11)), s1 = sm(a, c1);
      if (s1 < L.min) continue;
      const far = [];
      for (let q = 0; q < PN; q++) { const g = s1 - sm(a, q); if (q !== a && q !== c1 && g >= L.gapLo && g < L.gapHi && sm(a, q) >= L.farMin) far.push(q); }
      if (far.length) return { kind: "closer", a: pool[a], opts: shuffle([pool[c1], pool[pick(far)]]), ans: pool[c1] };
    }
    return null;
  }
  function roundOdd(L) {
    for (let tries = 0; tries < 1500; tries++) {
      const a = Math.floor(Math.random() * PN), near = nearestP(a, 0, 9).filter((q) => sm(a, q) >= L.group);
      if (near.length < 2) continue;
      const two = shuffle(near.slice()).slice(0, 2);
      if (sm(two[0], two[1]) < L.group) continue;
      const three = [a, ...two], cand = [];
      for (let q = 0; q < PN; q++) { if (three.includes(q)) continue; const best = Math.max(...three.map((x) => sm(x, q))); if (best >= L.oddLo && best < L.oddHi) cand.push(q); }
      for (const o of shuffle(cand).slice(0, 25)) {
        const four = three.concat([o]);
        const avg = four.map((p) => four.filter((q) => q !== p).reduce((s, q) => s + sm(p, q), 0) / 3);
        const srt = avg.slice().sort((x, y) => x - y), m = srt[1] - srt[0];
        if (avg.indexOf(srt[0]) === 3 && m >= L.mLo && m < L.mHi) {
          const order = shuffle([0, 1, 2, 3]);
          return { kind: "odd", opts: order.map((k) => pool[four[k]]), avg: order.map((k) => avg[k]), ans: pool[o] };
        }
      }
    }
    return null;
  }
  // the pair table takes a moment to build, so wait until the games are on screen
  function startGames() {
    const box = $("gQ");
    if (!("IntersectionObserver" in window)) return newRound();
    const io = new IntersectionObserver((es) => {
      if (es.some((x) => x.isIntersecting)) { io.disconnect(); if (!G) newRound(); }
    }, { rootMargin: "300px" });
    io.observe(box);
  }
  function newRound() {
    if (!pool) setupPool();
    $("gOut").textContent = ""; $("gOut").className = "msg";
    G = GAME === "closer" ? roundCloser(CLOSER[LEVEL]) : roundOdd(ODD[LEVEL]);
    if (GAME === "closer" && G) $("gQ").replaceChildren(...window.BTF.tn("K29", { word: Object.assign(el("b", null, W[G.a]), { lang: "he" }) }));
    else if (G) $("gQ").textContent = t("K30");
    const box = $("gOpts"); box.replaceChildren();
    if (!G) return;
    G.done = false;
    G.opts.forEach((i, k) => { const b = el("button", null, W[i]); b.type = "button"; b.lang = "he"; b.onclick = () => answer(k); box.append(b); });
  }
  function showLevel() {
    LEVELS.forEach((lv) => $("gl-" + lv).setAttribute("aria-pressed", lv === LEVEL));
  }
  function setLevel(lv, byPlayer) {
    LEVEL = lv; if (byPlayer) AUTO = false; streak = 0; showLevel();
    $("gLevelNote").textContent = byPlayer ? "" : t("L6");
    if (W) newRound();
  }
  LEVELS.forEach((lv) => { $("gl-" + lv).onclick = () => setLevel(lv, true); });
  function answer(k) {
    if (!G || G.done) return;
    G.done = true; gN++;
    const right = G.opts[k] === G.ans; if (right) gOk++;
    streak = right ? streak + 1 : 0;
    let levelUp = "";
    if (AUTO && streak >= 3 && LEVEL !== "impossible") {      // 3 right in a row: one level up, next round
      LEVEL = LEVELS[LEVELS.indexOf(LEVEL) + 1]; streak = 0; showLevel();
      levelUp = " " + t("L5", { level: t({ easy: "L2", medium: "L3", hard: "L4", impossible: "L7" }[LEVEL]) });
    }
    const btns = [...$("gOpts").children];
    btns.forEach((b, j) => {
      b.disabled = true;
      const val = G.kind === "closer" ? sim(G.a, G.opts[j]) : G.avg[j];
      b.append(el("small", null, val.toFixed(2)));
      if (G.opts[j] === G.ans) b.classList.add("good"); else if (j === k) b.classList.add("badc");
    });
    const out = $("gOut"); out.className = "msg";
    out.textContent = (right ? t("K31") : t("K32")) + " " + (G.kind === "closer" ? t("K33", { word: W[G.a] }) : t("K34")) + levelUp;
    if (levelUp) out.classList.add("up");
    $("gScore").textContent = t("K35", { ok: gOk, n: gN });
  }
  function setGame(kind) { GAME = kind; $("gCloser").setAttribute("aria-pressed", kind === "closer"); $("gOdd").setAttribute("aria-pressed", kind === "odd"); if (W) newRound(); }
  $("gCloser").onclick = () => setGame("closer");
  $("gOdd").onclick = () => setGame("odd");
  $("gNext").onclick = () => { if (W) newRound(); };

  // ---------- PCA to 3D ----------
  function project(pts) {
    const n = pts.length, mean = new Float32Array(D);
    pts.forEach((p) => p.v.forEach((x, k) => (mean[k] += x / (n + 1))));        // the origin counts as a point too
    const X = pts.map((p) => p.v.map((x, k) => x - mean[k])).concat([mean.map((x) => -x)]);
    const C = Array.from({ length: D }, () => new Float32Array(D));
    X.forEach((x) => { for (let a = 0; a < D; a++) { const xa = x[a]; if (!xa) continue; const row = C[a]; for (let b = 0; b < D; b++) row[b] += xa * x[b]; } });
    const axes = [];
    for (let c = 0; c < 3; c++) {                 // power iteration with deflation
      let v = new Float32Array(D).map((_, k) => Math.sin(k * 12.9898 + c * 78.233));
      for (let it = 0; it < 80; it++) {
        const nv = new Float32Array(D);
        for (let a = 0; a < D; a++) { let s = 0; const row = C[a]; for (let b = 0; b < D; b++) s += row[b] * v[b]; nv[a] = s; }
        axes.forEach((u) => { let d = 0; for (let k = 0; k < D; k++) d += nv[k] * u[k]; for (let k = 0; k < D; k++) nv[k] -= d * u[k]; });
        v = norm(nv);
      }
      axes.push(v);
    }
    const proj = (x) => axes.map((u) => { let s = 0; for (let k = 0; k < D; k++) s += x[k] * u[k]; return s; });
    const P = X.map(proj), origin = P.pop();
    let m = 1e-6; P.concat([origin]).forEach((p) => p.forEach((x) => (m = Math.max(m, Math.abs(x)))));
    return { pts: pts.map((p, i) => ({ ...p, p: P[i].map((x) => x / m) })), origin: origin.map((x) => x / m) };
  }

  // ---------- 3D drawing ----------
  const cv = $("cv"), ctx = cv.getContext("2d");
  let yaw = 0.6, pitch = 0.35, zoom = 1, auto = true, dragging = null;
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  function draw() {
    const dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
    if (cv.width !== w * dpr || cv.height !== h * dpr) { cv.width = w * dpr; cv.height = h * dpr; }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    if (!scene) return;
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const R = Math.min(w, h) * 0.36 * zoom, cam = 3.2;
    const to2d = ([x, y, z]) => {
      const x1 = x * cy - z * sy, z1 = x * sy + z * cy, y1 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
      const f = cam / (cam - z2);
      return { x: w / 2 + x1 * R * f, y: h / 2 - y1 * R * f, z: z2, f };
    };
    const col = { plus: css("--cool"), minus: css("--hot"), result: css("--ok"), near: css("--dim"), target: css("--warm") };
    const line = css("--line"), ink = css("--ink"), bg = css("--bg");
    // faint axes through the origin
    ctx.lineWidth = 1; ctx.strokeStyle = line;
    [[1, 0, 0], [0, 1, 0], [0, 0, 1]].forEach((a) => {
      const p = to2d(a.map((x, k) => scene.origin[k] + x * 1.1)), q = to2d(a.map((x, k) => scene.origin[k] - x * 1.1));
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke();
    });
    const O = to2d(scene.origin);
    const items = scene.pts.map((pt) => ({ ...pt, s: to2d(pt.p) })).sort((a, b) => a.s.z - b.s.z);  // far first
    items.forEach((it) => {
      const c = col[it.kind], a = 0.45 + 0.55 * Math.min(1, Math.max(0, (it.s.z + 1.2) / 2.4));
      ctx.globalAlpha = a;
      if (it.kind === "target") {              // the day's word: a ringed diamond
        const r0 = 8 * it.s.f;
        ctx.fillStyle = c; ctx.strokeStyle = bg; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(it.s.x, it.s.y - r0); ctx.lineTo(it.s.x + r0, it.s.y); ctx.lineTo(it.s.x, it.s.y + r0);
        ctx.lineTo(it.s.x - r0, it.s.y); ctx.closePath(); ctx.fill(); ctx.stroke();
        ctx.strokeStyle = c; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(it.s.x, it.s.y, r0 + 5, 0, 7); ctx.stroke();
      } else if (it.kind !== "near") {          // arrow from the origin
        ctx.strokeStyle = c; ctx.lineWidth = it.kind === "result" ? 3 : 2;
        ctx.beginPath(); ctx.moveTo(O.x, O.y); ctx.lineTo(it.s.x, it.s.y); ctx.stroke();
        const ang = Math.atan2(it.s.y - O.y, it.s.x - O.x), L = 9;
        ctx.fillStyle = c; ctx.beginPath(); ctx.moveTo(it.s.x, it.s.y);
        ctx.lineTo(it.s.x - L * Math.cos(ang - 0.45), it.s.y - L * Math.sin(ang - 0.45));
        ctx.lineTo(it.s.x - L * Math.cos(ang + 0.45), it.s.y - L * Math.sin(ang + 0.45)); ctx.fill();
      } else {
        ctx.fillStyle = c; ctx.strokeStyle = bg; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(it.s.x, it.s.y, 4.5 * it.s.f, 0, 7); ctx.fill(); ctx.stroke();
      }
    });
    ctx.globalAlpha = 1; ctx.fillStyle = css("--dim"); ctx.beginPath(); ctx.arc(O.x, O.y, 3, 0, 7); ctx.fill();
    // labels: inputs and result first, then nearest words by rank; a label that would overlap is skipped
    const order = items.slice().sort((a, b) => (a.kind === "near") - (b.kind === "near") || (a.rank || 0) - (b.rank || 0));
    const boxes = [];
    order.forEach((it) => {
      const big = it.kind !== "near", size = Math.round((big ? 17 : 14) * Math.min(1.25, it.s.f));
      ctx.font = `${big ? 800 : 400} ${size}px Rubik, sans-serif`;
      ctx.direction = "rtl"; ctx.textAlign = "center";
      const tw = ctx.measureText(it.label).width, signW = it.sign ? size * 0.9 : 0;
      const lx = Math.max(tw / 2 + signW + 4, Math.min(w - tw / 2 - 4, it.s.x));
      it.s = { ...it.s, x: lx };
      const bx = { x0: it.s.x - tw / 2 - signW, x1: it.s.x + tw / 2, y0: it.s.y - 10 - size, y1: it.s.y - 6 };
      if (!big && boxes.some((b) => bx.x0 < b.x1 && bx.x1 > b.x0 && bx.y0 < b.y1 && bx.y1 > b.y0)) return;
      boxes.push(bx);
      ctx.lineWidth = 4; ctx.strokeStyle = bg; ctx.fillStyle = big ? ink : css("--dim");
      ctx.strokeText(it.label, it.s.x, it.s.y - 10); ctx.fillText(it.label, it.s.x, it.s.y - 10);
      if (it.sign) {                       // the + / − / = sign, drawn on its own so text direction can't move it
        ctx.direction = "ltr"; ctx.textAlign = "right"; ctx.fillStyle = col[it.kind];
        ctx.strokeText(it.sign, it.s.x - tw / 2 - 3, it.s.y - 10); ctx.fillText(it.sign, it.s.x - tw / 2 - 3, it.s.y - 10);
      }
    });
  }
  // draw only when something changed, and spin only while the canvas is on screen
  let dirty = true, onScreen = true, queued = false;
  function frame() {
    queued = false;
    const spin = auto && !dragging && onScreen && scene;
    if (spin) yaw += 0.003;
    if (dirty || spin) { dirty = false; draw(); }
    if (spin) kick();
  }
  function kick() { if (!queued) { queued = true; requestAnimationFrame(frame); } }
  const redraw = () => { dirty = true; kick(); };
  if ("IntersectionObserver" in window)
    new IntersectionObserver((es) => { onScreen = es[es.length - 1].isIntersecting; if (onScreen) redraw(); }).observe(cv);
  window.addEventListener("resize", redraw);
  document.addEventListener("themechange", redraw);
  cv.addEventListener("keydown", (e) => {
    const step = 0.12, k = e.key;
    if (k === "ArrowLeft") yaw -= step; else if (k === "ArrowRight") yaw += step;
    else if (k === "ArrowUp") pitch = Math.max(-1.4, pitch - step); else if (k === "ArrowDown") pitch = Math.min(1.4, pitch + step);
    else if (k === "+" || k === "=") zoom = Math.min(3, zoom * 1.1); else if (k === "-" || k === "_") zoom = Math.max(0.5, zoom * 0.9);
    else return;
    e.preventDefault(); auto = false; redraw();
  });
  cv.addEventListener("pointerdown", (e) => { dragging = { x: e.clientX, y: e.clientY }; auto = false; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    yaw += (e.clientX - dragging.x) * 0.008; pitch = Math.max(-1.4, Math.min(1.4, pitch + (e.clientY - dragging.y) * 0.008));
    dragging = { x: e.clientX, y: e.clientY }; redraw();
  });
  const stop = () => { dragging = null; kick(); };
  cv.addEventListener("pointerup", stop); cv.addEventListener("pointercancel", stop);
  cv.addEventListener("wheel", (e) => { e.preventDefault(); zoom = Math.max(0.5, Math.min(3, zoom * (e.deltaY < 0 ? 1.1 : 0.9))); redraw(); }, { passive: false });
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) auto = false;

  // ---------- UI ----------
  const go = () => { if (W) calculate($("expr").value); else early($("expr").value); };
  $("form").onsubmit = (e) => { e.preventDefault(); go(); };
  $("incl").onchange = go;
  EXAMPLES.forEach((x) => { const b = el("button", "chip", x); b.type = "button"; b.lang = "he"; b.onclick = () => { $("expr").value = x; go(); }; $("chips").append(b); });
  $("cmpForm").onsubmit = (e) => {
    e.preventDefault(); if (!W) return;
    const out = $("cmpOut"), ta = parse($("w1").value), tb = parse($("w2").value);
    if (!ta.length || !tb.length) { out.textContent = t("C43"); return; }
    const miss = ta.concat(tb).map(([, w]) => w).filter((w) => !IDX.has(w));
    if (miss.length) { out.textContent = t("C18", { words: miss.join(", ") }); $("cmpExplain").replaceChildren(); return; }
    const pretty = (t) => t.map(([s, w], k) => (k ? (s > 0 ? " + " : " − ") : s > 0 ? "" : "− ") + w).join("");
    const sumOf = (t) => { const v = new Float32Array(D); t.forEach(([s, w]) => { const x = vec(IDX.get(w)); for (let k = 0; k < D; k++) v[k] += s * x[k]; }); return v; };
    const va = sumOf(ta), vb = sumOf(tb);
    let dot = 0; for (let k = 0; k < D; k++) dot += va[k] * vb[k];
    const s = 100 * dot / (Math.hypot(...va) * Math.hypot(...vb));
    const single = ta.length === 1 && tb.length === 1 && ta[0][0] > 0 && tb[0][0] > 0;
    const parts = [];
    if (single) {     // for two single words, also where the second ranks among the first one's neighbours
      const { sc } = nearest(norm(va), 1, new Set());
      let rank = 0; for (let i = 0; i < N; i++) if (i !== IDX.get(ta[0][1]) && sc[i] > sc[IDX.get(tb[0][1])]) rank++;
      parts.push(...window.BTF.tn("C44", { score: el("b", null, s.toFixed(2)), word2: tb[0][1], n: rank + 1, word1: ta[0][1] }), rank < 1000 ? t("C45") : "");
    } else parts.push(...window.BTF.tn("C35"), " ", el("b", null, isFinite(s) ? s.toFixed(2) : "–"));
    out.replaceChildren(...parts);
    window.Explain.render($("cmpExplain"), { parts: ta.map(([sg, w]) => ({ sign: sg, word: w, v: vec(IDX.get(w)) })),
      target: { label: pretty(tb), he: true, v: vb }, gameScore: null, rank: null });
  };

  $("revealBtn").onclick = () => {
    if (!DAY) return;
    revealed = !revealed;
    $("revealBtn").textContent = revealed ? t("C6") : t("C5");
    go();
  };
  async function setupDays() {
    const days = newestFirst(await answersP).filter((e) => IDX.has(e.word));
    const sel = $("daySel"); sel.replaceChildren();
    days.forEach((e) => { const o = el("option", null, `#${e.puzzle} · ${window.BTF.fmtDate(e.date)}`); o.value = e.puzzle; sel.append(o); });
    const pick = todayOf(days);
    if (pick) sel.value = pick.puzzle;
    sel.onchange = async () => { await loadDay(days.find((e) => String(e.puzzle) === sel.value)); go(); };
    await loadDay(pick);
  }

  // the text after # in a shared link; a broken one is ignored rather than stopping the page
  const fromHash = () => { try { return decodeURIComponent(location.hash.slice(1)).slice(0, 300); } catch (e) { return ""; } };
  window.addEventListener("hashchange", () => {   // back/forward and shared links
    const t = fromHash();
    if (W && t && t !== $("expr").value) { $("expr").value = t; go(); }
  });

  loadModel().then(setupDays).then(() => {
    const start = earlyText || fromHash() || EXAMPLES[0];   // what was asked while the model loaded, if anything
    $("expr").value = start; setAxes(AX_PRESETS[0]); go(); kick(); startGames();
    $("results").removeAttribute("aria-busy"); $("loadNote").textContent = ""; $("loadBar").remove();
    if ($("explain").classList.contains("pending")) { $("explain").hidden = $("explainH").hidden = true; }   // no day to explain against
  }).catch(() => {
    $("results").replaceChildren(el("li", "loading", t("C20"))); $("loadBar").remove();
    $("explain").hidden = $("explainH").hidden = true; $("vs").hidden = true;
  });
})();
