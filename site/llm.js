// The "How AI works" page (llm.html): three small demos on the site's real word vectors.
(function () {
  "use strict";
  const { $, el, t, applyI18n, LANG } = window.BTF;
  applyI18n();

  // The words the demos use: [English, the word's 100 numbers], one signed byte each (base64), made the
  // same way as the calculator's model. tests/test_llm_page.py checks them against the word model.
  const WORDS = {
    "כלב": ["dog", "MvcGxbM6+fMJ7NEKUz+7CMHzNOov/r3W4eES/xFTz0MN01XsQufj3iQ0ISwU9QwDoA6UgcYaGvUFBwNH4EdDtNQ2CvtaVCDdJPzUFEkzYQLd6820vP3AAyrVFLf9CSYe3ycu8A=="],
    "חתול": ["cat", "axk0qZb7OdbtugsAFT6t394qHdpA9rT51OXuEy9OsRPv6UVMagTywncQLxnwTrUUgcuUl6b2GNHdHill5SQp08YuAhlxWEaHNfuPU278fsu/162JusOuCGeV8OYPHlUvwRFCqQ=="],
    "מס": ["tax", "Hwj44iMwALgYPlSzMxW10sLuEwgnq0JN+9rm5VgA/CEp1AS8HtzxGwjqGiHh2MIrBUsKHtg9DBvz5DGBvlA1EefmzybiRLVEDfzOJo0yf+MSyc0nKrgNKAgO9AP+N0VREej49A=="],
    "קפה": ["coffee", "EdYbJenlBNwzvD4LAQCBF73Gq+oJmQ4x+O8fHdUe6zEMHkIDNRPm90znKlYkHA4x7yjaC+npDb8JygD02RgD89Mu/AdAa/igO+TnJw38ECPrK/cx7MIDwy/1oqcG8jPdKxwl4g=="],
    "תה": ["tea", "Ho8429bTOrUGsS4B/OyBQrrmuvcErQJH5fTqNOkT4QotHUs5GUHiKU3uA2kiX9kfoiPuz77eMdIR5uLT4xb2wPwN5A8jPQXrAKnWLCS/DSPhGvxQ8sLuz2as+8wxwE5ccCUr4A=="],
    "גיטרה": ["guitar", "JqY1B9IkRKZnxxzNGT++4QDj/Um10PUsLmDq/wz+2dYXCR8KCLMFCJ64GPw02xHBuU7cBR7x4DgpLRXHKMQZAdMdAhFIf0nsZdXa5qVa+b3bGiYd9Or8Ux3FD8wR0kb4x/LPwQ=="],
    "פסנתר": ["piano", "Nacr+QMnUZpN2UHPLSi23/cQF/rZ4AFG7k348n8W7tkJChH7+sL1DpKr8Ps39dXT52SyGu0F+B3MGyPfGQj2+tws7ig9aQXoQwMICqBEMqvYMzI4+sQTS/zAHtshEDb81fvOxw=="],
    "שתיתי": ["", "OgIKrpvWPuMhLCnevFeB1J3K5pTqrBb1tfQczxVyCfgMIllfFdn4yCjdDjckytrV4hvXtOfF8dg+I9f1BBfk3hHIGhN2S1DsMc/OO+cmCefqRD0MmboS8BQgDMLoBDH8/P4uAw=="],
    "כוס": ["", "T60upOzPZQAWsfLv7keo34EB7RofsiUIu/jhEeVpJf//Ln4mEhLo8kSkAzDwEuv7viTk0qjSF9owHKXX8jS3ECu1t0BMdhb2R7/v9ArTFA+68gFItP0HwAbp7ub+8gMy+PYVJA=="],
    "בוקר": ["", "TEdY7tT+OLnY9nY4H1y6YMQo4RgnrTo87s7NJjAdwQEFEmvoTu8l8hcgT3I26C4s1S+G7cMHKOv1MO4BHvMjzw06ANVKLz4rRjmtD8frjy4xUwr+8rQNy8rLD4HH/Qst7wMBUQ=="],
    "מים": ["water", "49FIsNsUWSYVAvcgGAAMGoHs1f4crvIbzCn+ID4P9BroADs7FiG++vi4EiEG38tPz+sSwt8U6LsTAR/PxRYG3yQB7AQxAbMXTNr1FfzRJ9v9HsIdn/yp7wDa1b7s2+ktC0kfJg=="],
    "חלב": ["milk", "Lyk70q3KJdcB1jjCGTaZGf7kqdboxBJPvvNe0d8+wD8EQCoFCPTsAyfN+Ton0vk3vBzJ4t7j+8QUgfvZ5M4GJtEwAP78aaL1Lrff2gKkIAr6Ad38ou2l3MwcHR399tA5MA045w=="],
    "מכונית": ["car", "KtoZpPAr+so61BIV0EvgF+AO0+0WLxb82eyyQOP2+QweGTURD+7rLBrLfxjQAigA2ejl6+n/9yP+x/09xSrbCP8/GSAjJRgLY9f61L4T/DjRPQMA9vu2Vg4I7cIhHCvS/gL/AQ=="],
    "ענן": ["cloud", "/c5/3fnsaBvgDhry/WXwzenw2RHd/Q451b3bzOb/7iXz0R1AIev2Ke8l9QQr9OML/hE4tj0hKPsg11vA4N/46xs/bUdAK9jHGAO/H8/aDeEt38/gv/zM5zQKuqNAHvITNiP4SA=="],
    "שחקן": ["", "Jgzc/8E+B+n1+CsOSH8b+tH2NT33FeYPwgXs7CAo3Eg9EWYMQR7t4LryIMdDGBu94eWE5dtKH+EA4CFkzewis7PJ++1HPCb98enm/erH7dIpCNgLKOkPLxP4xgfTRjzWZA0h2Q=="],
    "בעט": ["", "GQUy3A81KujV4xDsEWdO196UIjAF7AUh7hSj3Uo73yLUIzEJcNYCyLjV8vMqz+bK4eFFtZ/8ECoSbuP7q+ImA+8YrvAvdOa3f97iA/f4/f4NRR8dvtt3CC0lrcHP3Q8VyutCQQ=="],
    "כדור": ["", "Ivw8vcZCDwPyo1MEDHD+I+qdT2gOMAhI6e3I7vN1tF4A6U5HU6v39TDvFvcyEO4s+IEmGxAk/Tz/FyLa9fc8/fP17wliEMjWZvURo0PrKsgBQfQPrtQW6xkQj+XNMdsSA/U4Rg=="],
    "שער": ["goal", "Qyb59dY4/RkJS1/s+kXsOvuvFEAjEBgJAPOi3n8D2FTyDvjpSxLIpOLq5/9PDBfx9Ojc8MUq79r1GeDyuvAmGecY1T0qQc7ZTdLnDNPXCj4LHyntuSBSGxU96PPn+TlCECMvQA=="],
    "מגרש": ["pitch", "P/hJH8Vp9y9L8SESYUvuJNSsISoNOPo4EQDiMQs11UsvRgo4UN3MyRYPPSQP9Xf4F9WB0O7z6amrFQIPiTY55zCwFEE7fOHfKsD1JhYAJiTWLgtQx/Yg+lgXtbTpHCns7BQyXw=="],
    "מקרר": ["fridge", "O+5Qv+znDN8H2A8ZCVOh94H5t9Yc2/Vg2vu8M/svDSvKKUIqHt7dADnDDycs7NIV/Ru6o+biJ+3y2fwYv9MB5STeA/I6NwTgTMLy8/r0DTG2S+gGzs3bviADnKUo5iwzD+4jHw=="],
    "ים": ["sea", "39UUw88DJBEDQ7o58lkBDqffCDsSo/oi6CL03/Ds8OhNw/LeM+TxzdIhAiIWGBg6ovbtwMEzJcIXQFLgGDU71SQN9nFP9oEhC+HmEgsNPMvrH9Yj9NzmNAyy77Yu18EGIXEc9A=="],
    "ספר": ["book", "BiI+2h7eSTkZ5AcN7xqdNtAYJO3m3/9eIDjYvH8RCjAzAuoONR7P67/0NU3FRSr7RCfn8fps7tAbDQXVIi0mJNMc+QxeKgGrA/zaPO4PBhXH/9QU7+kQ9EPSN7P10RLpSAUQ2Q=="],
    "מלך": ["king", "KA0orc//Kx0MIT7aTynP98b2Gzp/FAcDvCAElDv04lIhGTMmVUesD/TEBfYm9BvgoiTttOElNO/9Zh0PxUda8un67SDnL+bQxPFVIOn33UP4zgjOz7MOGzTTCjPMI9/aNQEe9A=="],
    "רדף": ["", "HAwA1I/48x0u0hAOHGQD+q7h5f5A4kASAgwFvyAagd+b9yvD6/bY4iX6F0XHp/4Ru71QkroRCDbYTTX54SFbCLkg8/9U/S37++vpS+4x8yKzPsrEHvtJKwMJJ9D79y3mBfINHA=="],
    "עכבר": ["mouse", "DR9R0s3UOP8HGxb+LEPl8wPo4P4b7fru/gP66RhAySb38lkiDe3/CwwxFAcpRMYBxRzfwNQFLNncxh9/xPb828kFBONPZdrrTt2l7EfyOdkW+PuR+ikB8gasAMAYR0g04Af7yA=="],
    "ציפור": ["bird", "KuETmeIgUBcGAw8A/TPz3esaHsAFAuv4AB0BEfM00wYL2zErMwHzER8XHRQHK+bvgQbmLaoC2w//DOohDf8J29snDDcuHtH3WfHL+wsUQdnm1dfGu/YJEuTk+sw+5u8U0hMsDg=="],
    "שולחן": ["table", "/esEwScQcgHlz0XzEirJIfPU+jcE5RlF9PW3+wRWEv0kEkkcQwza+gX5KzTkG/sHM+sCgf8lF9Hu9NPawhH2DB3kBkw+cSYQJdzp9BioIPcJ+jhp9A0E6/XC5dnKCu7E6vMpEw=="],
    "עוגה": ["cake", "L90wvd0HSQAYtRkC60mI6uoU+PwR0xQc6f37Dt1RKCIOfy4FLAj5KhfsH0cWDa/6rQHY+6HpGcpRFNYL4/Wm7P7g6iYbYQ7+SbEN0AfbC1Hc58Q+Ds7xugm5FOJWIBcdJiUT8w=="],
    "לחם": ["", "FE8is9HsVNf7zj/vPQnFCQbw5ybvwiXsL9/73wgjTSIc9iQHzCPHGw3v9UUUtCoboy/evYE3ALwF5SrwIgWtMRYOEjEWWSnhF8zzTO3nHjbPvuYIC8z+6esSJR8Y8wI5SAJEMA=="],
    "אופה": ["", "NSIH/dIZ/wUQ7gX1CiTAFP8EygAB6uhD6jkqBzNL3AM0JFI+HB7/8vDzNx8I6vYw0tCBzfQeILPt7i8QpysA2uX9LCNNQxoCFrcg6uTjKnMZ5AX2zrgx4vgELRg5Kz4SHvkQJQ=="],
    "תנור": ["", "Nu1M2+fmFhMNqBbk9UTO8KfS2f4UygVQ2+sLFvc6CwXeITRBCvzB/BvcASw/BxQTIA3JgdICD/0nIdbJvwG2BRfu/BdEW+v9Wqot4fPWCjXeIttMxdm6tvT88sIz0hZV//EOJg=="],
    "חייל": ["", "VhxAzLEyAK3bzx0iTUng4L8fMfHWBNXFI87J5z4J3jld3TL8Kqis/vQlDiwn5kbzsgnKg5A5HRIWI3YJ7epI5d4G6zAXTybH2/XIZpYXISy+7t8E1PTef9Pex/LVOhntWdNBQg=="],
    "אויב": ["", "CvYnv+8n6er22UH3Ln8d3rwDfPgL5yf+JyTj0gjL5VwK7kYVDLjIsgsbHUUat+oksQUXxtEYSw7EIjw5xw8b6PP7KSRG/NUj3PjgCg4T8wErI8HL9t/iLPkhE8XmHen/DRNIWg=="],
    "בצק": ["dough", "GdcW1dsNLvsatCre2DbMFdr10RHxyggp2+4G99JMDEkGTys6AvfjFgrPCyRW8/H/0e7iw4IIJd8W7vXV7P6BDhnx6AkuZRfORZrh0fWzMQj4FAlUJMT3qwHgNt017go0KvsbAg=="],
    "לחמנייה": ["bun", "MuP03NrWR/gxxBwe6DSw/f3v+v4lx+8JA+gPAM4mLDkMKS8XNRkEJR3JDz4j/e/3nS2q47PeI8xBBuX0//ae/AgE5SMffyb7RaoF+wzSLgrQ6u0z7PTyzhPe+O0f7CctBwUg4g=="],
    "חיילים": ["soldiers", "M8Z6o8EqIabg6CkiQfbJHM3rLjI6Phn8e5nkwxH61980RDvqIrqS0b0NQD0nyQsqsQYmxIFMLNP5wmzP7d0nGRoI6RPpMfwP+O2/bOAq0UbYIOwK2L/gJf3uMdjCDt7R+zQ0Jg=="],
    "מלחמה": ["war", "C+1dls8TPuU7/vQR7ynpBdTlYA3z8gxEZz4BuDrrHBY5813SMMLZ9xUd90nAqh09yuwmApkoHcXTAm/e7twpSvAcBxPlAkEM6QwSOgjk7iXC8dX/A67uOMsKFegJ50AVMR9/Ew=="],
    "קרב": ["battle", "FkdoyvVBIejr+zkKHVAu+PebdE4M5FEZMgAOsCrh5SgL7E213xEh8xfXeVxF7iJQMAQz1oEILtey7iDesC8kyPH5HHfsagri9QTwNJzT3uXK4f3qNdEjNbvQR4kNyiz9DApaSQ=="],
  };
  const VEC = {};
  for (const w in WORDS) {
    const v = Array.from(atob(WORDS[w][1]), (c) => (c.charCodeAt(0) << 24) >> 24);
    const len = Math.hypot(...v);
    VEC[w] = v.map((x) => x / len);
  }
  const dot = (a, b) => a.reduce((s, x, k) => s + x * b[k], 0);
  // the average direction of several lists of numbers
  const blend = (list) => { const s = list[0].map((_, k) => list.reduce((x, v) => x + v[k], 0)), n = Math.hypot(...s); return s.map((x) => x / n); };

  // a Hebrew word; in English its meaning comes first
  function name(w, cls) {
    const box = el("span", cls), he = el("bdi", null, w); he.lang = "he";
    if (LANG === "he") box.append(he); else box.append(WORDS[w][0] + " (", he, ")");
    return box;
  }
  // an English text that ends with the Hebrew in brackets: the bracket moves to the next line whole
  function sentence(key) {
    const s = t(key), at = LANG === "he" ? -1 : s.indexOf("(\u2068"), box = el("span", null, at < 0 ? s : s.slice(0, at));
    if (at >= 0) box.append(el("span", "whole", s.slice(at)));
    return box;
  }
  // a row of choices: one is on at a time
  function choices(box, labels, pick) {
    const all = labels.map((label, k) => {
      const b = el("button", "choice"); b.type = "button"; b.append(label);
      b.onclick = () => { all.forEach((x) => x.setAttribute("aria-pressed", String(x === b))); pick(k); };
      box.append(b); return b;
    });
    all[0].onclick();
  }
  // rows of word + bar + number, kept between choices so the bars slide
  function bars(box, words) {
    box.replaceChildren();
    const rows = {};
    words.forEach((w) => {
      const li = el("li"), track = el("span", "track"), fill = el("i"), num = el("span", "num mono");
      track.append(fill); li.append(name(w, "w"), track, num); box.append(li);
      rows[w] = (pct, text) => { fill.style.width = Math.max(0, Math.min(100, pct)) + "%"; num.textContent = text; };
    });
    return rows;
  }

  // ---------- 1. two lists of numbers, and where they agree ----------
  const PAIRS = [["כלב", "חתול"], ["כלב", "מס"], ["קפה", "תה"], ["גיטרה", "פסנתר"]];
  const BIG = Math.max(...PAIRS.flat().flatMap((w) => VEC[w].map(Math.abs)));
  const PRODUCT = Math.max(...PAIRS.map(([a, b]) => Math.max(...VEC[a].map((x, i) => x * VEC[b][i]))));
  const NS = "http://www.w3.org/2000/svg";
  // 100 bars: up for a positive number, down for a negative one. top: the number that fills the upper
  // part, the same for every pair, so pairs can be compared by eye
  function strip(box, values, top, down, split) {
    const H = 30;
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", `0 0 300 ${H * (1 + down)}`); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("aria-hidden", "true");
    const draw = (cls, keep) => {
      const p = document.createElementNS(NS, "path"); p.setAttribute("class", cls);
      p.setAttribute("d", values.map((x, k) => (keep(x) ? `M${k * 3},${H}h2v${(-x / top * H).toFixed(2)}h-2z` : "")).join("")); svg.append(p);
    };
    if (split) { draw("yes", (x) => x > 0); draw("no", (x) => x <= 0); } else draw("val", () => true);
    box.replaceChildren(svg);
  }
  choices($("pairs"), PAIRS.map(([a, b]) => { const s = el("span"); s.append(name(a), " + ", name(b)); return s; }), (k) => {
    const [a, b] = PAIRS[k], A = VEC[a], B = VEC[b];
    const order = A.map((_, i) => i).sort((i, j) => A[j] * B[j] - A[i] * B[i]);   // strongest agreement first
    if (LANG === "he") order.reverse();                                           // ...on the side reading starts
    $("nameA").replaceChildren(name(a)); $("nameB").replaceChildren(name(b));
    strip($("stripA"), order.map((i) => A[i]), BIG, 1); strip($("stripB"), order.map((i) => B[i]), BIG, 1);
    strip($("stripAB"), order.map((i) => A[i] * B[i]), PRODUCT, .6, true);
    $("pairScore").textContent = (100 * dot(A, B)).toFixed(2);
  });

  // ---------- 2. completing a sentence ----------
  const SENTENCES = [
    { text: "M14", note: "M17", from: ["שתיתי", "כוס", "בוקר"], options: ["תה", "קפה", "מים", "חלב", "מכונית", "ענן"] },
    { text: "M15", note: "M18", from: ["שחקן", "בעט", "כדור"], options: ["שער", "מגרש", "מקרר", "ים", "ספר", "מלך"] },
    { text: "M16", note: "M19", from: ["חתול", "רדף"], options: ["עכבר", "כלב", "ציפור", "מכונית", "שולחן", "עוגה"] },
  ];
  const SOFT = 5;      // how sharply the scores (in points) turn into chances
  choices($("sentences"), SENTENCES.map((s) => sentence(s.text)), (k) => {
    const s = SENTENCES[k], q = blend(s.from.map((w) => VEC[w]));
    const scored = s.options.map((w) => [w, Math.exp(100 * dot(q, VEC[w]) / SOFT)]).sort((a, b) => b[1] - a[1]);
    const all = scored.reduce((x, [, e]) => x + e, 0), rows = bars($("chances"), scored.map(([w]) => w));
    scored.forEach(([w, e]) => { const p = 100 * e / all; rows[w](p, p > 0 && p < 1 ? "<1%" : Math.round(p) + "%"); });
    $("sentenceNote").textContent = t(s.note);
  });

  // ---------- 3. one spelling, two meanings ----------
  const FOOD = ["בצק", "לחמנייה", "עוגה"], WAR = ["חיילים", "מלחמה", "קרב"];
  const food = bars($("food"), FOOD), war = bars($("war"), WAR);
  const AROUND = [[], ["אופה", "תנור"], ["חייל", "אויב"]];      // the other words of each sentence
  choices($("contexts"), ["M23", "M24", "M25"].map(sentence), (k) => {
    const word = VEC["לחם"], near = AROUND[k].map((w) => VEC[w]);
    const mean = near.length ? near[0].map((_, i) => near.reduce((s, v) => s + v[i], 0) / near.length) : null;
    const now = mean ? blend([word, mean]) : word;
    const show = (rows, words) => words.forEach((w) => { const s = 100 * dot(now, VEC[w]); rows[w](s, s.toFixed(0)); });
    show(food, FOOD); show(war, WAR);
  });
})();
