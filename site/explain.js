// Step-by-step explanation of how a Semantle score is calculated from two word vectors.
// window.Explain.render(container, {parts, target, gameScore, rank})
//   parts:  [{sign: +1|-1, word, v: Float32Array}]  what the user typed (one word, or a word sum)
//   target: {label, v}                               the word it is compared with
//   gameScore: number|null  the game's own score for this word, when known
//   rank: {rank, floor, closest} | null              game-style rank info against the target
(function () {
  "use strict";
  const { el } = window.BTF;
  const f = (x, d = 4) => (Object.is(Math.round(x * 10 ** d), -0) ? 0 : x).toFixed(d);
  const NS = "http://www.w3.org/2000/svg";
  const svg = (tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  };

  // one strip of colour cells, one per dimension: warm = positive, cool = negative, faint = near 0
  function strip(name, values, scale, opts = {}) {
    const row = el("div", "xs-row");
    const lab = el("div", "xs-name");
    if (opts.sign) lab.append(el("span", "xs-sign " + (opts.sign > 0 ? "plus" : "minus"), opts.sign > 0 ? "+" : "−"));
    const nm = el("span", null, name); if (opts.he) { nm.lang = "he"; nm.dir = "rtl"; }
    lab.append(nm);
    const cells = el("div", "xs-strip");
    cells.setAttribute("role", "img");
    cells.setAttribute("aria-label", `${name}: ${values.length} numbers`);
    values.forEach((x, i) => {
      const c = el("span", "xs-cell");
      const p = Math.min(100, Math.round((Math.abs(x) / scale) * 100));
      c.style.background = `color-mix(in srgb, var(${x >= 0 ? "--hot" : "--cool"}) ${p}%, var(--panel))`;
      c.dataset.i = i;
      cells.append(c);
    });
    row.append(lab, cells);
    if (opts.note) row.append(el("div", "xs-note", opts.note));
    return row;
  }

  function step(n, title, ...body) {
    const s = el("section", "xs-step");
    const h = el("h3"); h.append(el("span", "xs-num", n), title);
    s.append(h, ...body);
    return s;
  }
  const p = (...kids) => { const e = el("p"); e.append(...kids); return e; };
  const he = (w) => { const s = el("b", "xs-he", w); s.lang = "he"; s.dir = "rtl"; return s; };

  function render(box, o) {
    box.replaceChildren();
    const D = o.target.v.length;
    const b = o.target.v;
    const a = new Float32Array(D);
    o.parts.forEach(({ sign, v }) => { for (let k = 0; k < D; k++) a[k] += sign * v[k]; });
    const prod = Array.from(a, (x, k) => x * b[k]);
    const dot = prod.reduce((s, x) => s + x, 0);
    const na = Math.hypot(...a), nb = Math.hypot(...b);
    const cos = dot / (na * nb);
    const score = 100 * cos;
    const angle = (Math.acos(Math.max(-1, Math.min(1, cos))) * 180) / Math.PI;
    const isSum = o.parts.length > 1 || o.parts[0].sign < 0;
    const guessName = isSum ? "your sum" : o.parts[0].word;
    const scale = Math.max(...a.map(Math.abs), ...b.map(Math.abs), 1e-9);

    // readout for hovering a dimension (shared by all strips)
    const readout = el("div", "xs-readout", "Point at any square to see its numbers.");
    const show = (i) => {
      box.querySelectorAll(".xs-cell.hl").forEach((c) => c.classList.remove("hl"));
      if (i == null) { readout.textContent = "Point at any square to see its numbers."; return; }
      box.querySelectorAll(`.xs-cell[data-i="${i}"]`).forEach((c) => c.classList.add("hl"));
      readout.replaceChildren(el("b", null, `Number ${+i + 1} of ${D}`),
        `   ${guessName}: ${f(a[i])}   ×   ${o.target.label}: ${f(b[i])}   =   ${f(prod[i], 5)}` +
        (prod[i] > 0 ? "  (pulls together)" : prod[i] < 0 ? "  (pulls apart)" : ""));
    };
    box.onpointerover = (e) => { const c = e.target.closest(".xs-cell"); if (c) show(c.dataset.i); };
    box.onpointerleave = () => show(null);

    let n = 1;
    const intro = el("p", "xs-lead");
    intro.append("How ", he(isSum ? o.parts.map((t, k) => (k ? (t.sign > 0 ? " + " : " − ") : t.sign > 0 ? "" : "− ") + t.word).join("") : o.parts[0].word),
      " gets its score against ", he(o.target.label), ", step by step. These are the real numbers from the model.");
    box.append(intro);

    // 1. what a vector is: the words typed, and the day's word
    box.append(step(n++, `A word is a list of ${D} numbers`,
      p("The model turns every word into ", String(D), " numbers (a vector), learned from which words appear near each other on Wikipedia. ",
        "No single number means anything on its own; what matters is how two lists line up. Red squares are positive numbers, blue are negative, and the stronger the colour the bigger the number."),
      ...o.parts.map((t) => strip(t.word, t.v, scale, { sign: isSum ? t.sign : 0, he: true })),
      strip(o.target.label, b, scale, { he: o.target.he })));

    // 2. word sums
    if (isSum) {
      box.append(step(n++, "Adding and subtracting words",
        p("A word sum works number by number: the first numbers are added or subtracted together, then the second ones, and so on. ",
          "The result is a new list of ", String(D), " numbers that isn't any one word, just a direction in the space of meanings."),
        ...o.parts.map((t) => strip(t.word, t.v, scale, { sign: t.sign, he: true })),
        strip("= your sum", a, scale, { note: `its length is ${f(na, 3)}; a single word's is 1.000` })));
    }

    // 2. multiply
    const pscale = Math.max(...prod.map(Math.abs), 1e-9);
    const order = prod.map((x, i) => [x, i]).sort((x, y) => y[0] - x[0]);
    const tops = order.slice(0, 3).map(([x, i]) => `#${i + 1} (${f(x, 4)})`).join(", ");
    const bots = order.slice(-2).reverse().map(([x, i]) => `#${i + 1} (${f(x, 4)})`).join(", ");
    box.append(step(n++, "Multiply them, number by number",
      p("Line the two lists up and multiply the first number by the first, the second by the second, and so on. ",
        "Where both numbers have the same sign the product is positive (red): on that dimension the words agree. Where the signs differ it is negative (blue): they disagree. ",
        "Point at a square to see the numbers behind it."),
      strip(guessName, a, scale, { he: !isSum }),
      strip(o.target.label, b, scale, { he: o.target.he }),
      strip("× products", prod, pscale),
      readout,
      p(el("span", "xs-dim", `Strongest agreement: numbers ${tops}. Strongest disagreement: ${bots}.`))));

    // 3. add up
    const pos = prod.filter((x) => x > 0).reduce((s, x) => s + x, 0);
    const neg = -prod.filter((x) => x < 0).reduce((s, x) => s + x, 0);
    const m = Math.max(pos, neg, 1e-9);
    const bars = el("div", "xs-bars");
    [["pulls together", pos, "plus", "+"], ["pulls apart", neg, "minus", "−"]].forEach(([t, v, cls, sg]) => {
      const r = el("div", "xs-bar");
      const fill = el("i", cls); fill.style.width = (v / m) * 100 + "%";
      r.append(el("span", null, t), el("span", "xs-track"), el("span", "xs-val", sg + f(v)));
      r.children[1].append(fill);
      bars.append(r);
    });
    box.append(step(n++, "Add up all the products: the dot product",
      p(`All ${D} products added together give one number, the dot product. Agreeing dimensions push it up, disagreeing ones pull it down.`),
      bars,
      p(el("span", "xs-eq", `dot product = ${f(pos)} − ${f(neg)} = ${f(dot)}`))));

    // 4. cosine
    box.append(step(n++, "Divide by the lengths: the cosine",
      p("Longer lists would give bigger dot products just for being long, so the dot product is divided by the length of each vector ",
        "(the square root of the sum of its squared numbers). What's left only depends on the direction the two vectors point, and is between −1 and 1."),
      p(el("span", "xs-eq", `cosine = ${f(dot)} ÷ (${f(na, 3)} × ${f(nb, 3)}) = ${f(cos)}`)),
      isSum ? p(el("span", "xs-dim", "Each single word has length 1 in this model; your sum doesn't, which is why dividing matters here.")) : ""));

    // 5. score
    const sc5 = p(el("span", "xs-eq", `score = ${f(cos)} × 100 = `), el("b", "xs-score", score.toFixed(2)));
    const parts5 = [p("Semantle shows the cosine times 100, rounded to two decimals. 100 means the very same direction (the same word); 0 means unrelated; negative means the words point in opposite directions."), sc5];
    if (o.gameScore != null && Math.abs(o.gameScore - score) >= 0.01) {
      parts5.push(p(el("span", "xs-dim", `The game's own score for this word was ${o.gameScore.toFixed(2)}. Our copy of the model is a separate training run of the same recipe, so its numbers differ by a couple of points.`)));
    }
    box.append(step(n++, "Times 100: the score you see in the game", ...parts5));

    // 6. angle, exact in the plane of the two vectors
    const W = 340, H = 200, R = 120, ox = angle > 90 ? 150 : 30, oy = 160;
    const th = (angle * Math.PI) / 180;
    const g = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "xs-angle", role: "img",
      "aria-label": `The two vectors drawn ${angle.toFixed(1)} degrees apart` });
    const bx = ox + R, by = oy, ax = ox + R * Math.cos(th), ay = oy - R * Math.sin(th);
    g.append(svg("line", { x1: ox, y1: oy, x2: bx, y2: by, class: "xs-vb" }),
             svg("line", { x1: ox, y1: oy, x2: ax, y2: ay, class: "xs-va" }),
             svg("line", { x1: ax, y1: ay, x2: ax, y2: oy, class: "xs-proj" }));
    const ar = 34;
    g.append(svg("path", { d: `M${ox + ar},${oy} A${ar},${ar} 0 0 0 ${ox + ar * Math.cos(th)},${oy - ar * Math.sin(th)}`, class: "xs-arc" }));
    g.append(svg("text", { x: ox + (ar - 12) * Math.cos(th / 2), y: oy - (ar - 12) * Math.sin(th / 2) + 4, "text-anchor": "middle", class: "xs-t" }, "θ"));
    if (cos > 0.12) {   // how far the arrow reaches along the other one = the cosine
      g.append(svg("line", { x1: ox, y1: oy + 8, x2: ax, y2: oy + 8, class: "xs-cosl" }));
      g.append(svg("text", { x: (ox + ax) / 2, y: oy + 22, "text-anchor": "middle", class: "xs-t" }, "cos θ = " + f(cos, 2)));
    }
    const lb = svg("text", { x: bx + 4, y: by + 5, "text-anchor": "start", class: "xs-t xs-tl" }, o.target.label);
    const la = svg("text", { x: ax, y: ay - 8, "text-anchor": "middle", class: "xs-t xs-tl" }, isSum ? "your sum" : o.parts[0].word);
    g.append(lb, la);
    g.append(svg("circle", { cx: ox, cy: oy, r: 3, class: "xs-o" }));
    box.append(step(n++, "What the cosine looks like: an angle",
      p("Any two vectors, however many numbers they have, lie flat in one plane, so this drawing is exact: the two arrows really are ",
        el("b", null, "θ = " + angle.toFixed(1) + "°"), " apart. The cosine is how far one arrow reaches along the other (the dotted line): ",
        "close words point almost the same way (small angle, cosine near 1), unrelated words are near 90° (cosine near 0)."),
      g));

    // 7. rank
    if (o.rank) {
      const { rank, floor, closest } = o.rank;
      const VW = Math.max(300, Math.min(640, box.clientWidth - 40));
      const lo = Math.min(-10, Math.floor(score) - 5), hi = 100, X = (v) => 16 + ((v - lo) / (hi - lo)) * (VW - 32);
      const s7 = svg("svg", { viewBox: `0 0 ${VW} 84`, width: VW, class: "xs-line", role: "img", "aria-label": "Where the score falls among the word's closest words" });
      const youX = X(Math.max(lo, Math.min(100, score)));
      s7.append(svg("line", { x1: X(lo), x2: X(hi), y1: 40, y2: 40, class: "xs-axis" }),
                svg("rect", { x: X(floor), y: 32, width: Math.max(2, X(closest) - X(floor)), height: 16, rx: 4, class: "xs-band" }),
                svg("text", { x: Math.min((X(floor) + X(closest)) / 2, VW - 175), y: 22, "text-anchor": "middle", class: "xs-t" }, "1,000 closest"),
                svg("circle", { cx: X(100), cy: 40, r: 5, class: "xs-target" }),
                svg("text", { x: X(100) + 4, y: 22, "text-anchor": "end", class: "xs-t" }, "100 = the word"),
                svg("line", { x1: youX, x2: youX, y1: 30, y2: 58, class: "xs-you" }),
                svg("text", { x: Math.min(Math.max(youX, 34), VW - 120), y: 76, "text-anchor": "middle", class: "xs-t xs-youT" }, "you: " + (o.gameScore ?? score).toFixed(2)),
                ...[0, 50].filter((v) => Math.abs(X(v) - youX) > 46).map((v) => svg("text", { x: X(v), y: 62, "text-anchor": "middle", class: "xs-t" }, String(v))));
      const txt = rank === 1000 ? "It's the word itself, so the rank is 1000."
        : rank > 0 ? `That puts it at rank ${rank}/1000: ${999 - rank} of the word's closest words score higher.`
        : `That is below all of them (the 1,000th scores ${floor.toFixed(2)}), so the game calls it "cold" and shows no rank.`;
      box.append(step(n++, "From score to rank",
        p("The game also sorts every word in its vocabulary by score against the secret word and gives the 1,000 closest a rank: 999 for the closest, down to 1. ",
          `For this word they score between ${floor.toFixed(2)} and ${closest.toFixed(2)} in our model. `, txt),
        s7));
    }
  }

  window.Explain = { render };
})();
