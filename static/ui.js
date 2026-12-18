"use strict";
const $ = (id) => document.getElementById(id),
  esc = (v) =>
    String(v ?? "—").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    ),
  num = (x, n = 2) =>
    x == null
      ? "—"
      : Number(x).toLocaleString("en-US", { maximumFractionDigits: n }),
  price = (v) =>
    v == null
      ? "—"
      : "$" +
        num(
          v,
          Math.min(
            12,
            Math.max(2, 5 - Math.floor(Math.log10(Math.abs(v) || 1))),
          ),
        ),
  pct = (x) => (x == null ? "—" : (x > 0 ? "+" : "") + num(x) + "%"),
  tone = (x) => (x == null ? "muted" : x >= 0 ? "positive" : "negative"),
  when = (t) =>
    t
      ? new Date(t * 1000).toLocaleString("en-US", {
          timeZone: "America/New_York",
          month: "short",
          day: "numeric",
          hour: "numeric",
          minute: "2-digit",
          second: "2-digit",
        }) + " ET"
      : "—",
  label = (a) =>
    '<span class="chip ' +
    (a === "PAPER BUY NOW" ? "positive" : a === "WATCH" ? "amber" : "") +
    '">' +
    esc(a) +
    "</span>",
  tile = (k, v, t = "") =>
    '<div class="stat"><small>' +
    esc(k) +
    '</small><div class="big">' +
    esc(v) +
    "</div><small>" +
    esc(t) +
    "</small></div>",
  metric = (k, v, c = "") =>
    "<div><small>" +
    esc(k) +
    '</small><b class="' +
    c +
    '">' +
    esc(v) +
    "</b></div>",
  item = (a, b) =>
    '<div class="item"><div class="line"><b>' +
    esc(a) +
    "</b><span>" +
    esc(b) +
    "</span></div></div>",
  more = (k, txt) =>
    "<details><summary>" +
    esc(k) +
    "</summary><p>" +
    esc(txt) +
    "</p></details>";
let live,
  journal,
  coin = "BTC",
  bars = [],
  period = 240,
  order = 0,
  selectedRun = null,
  lock = false,
  last = 0,
  lastJournal = 0,
  chartAt = 0,
  tab = "market",
  fail = false;
async function get(path) {
  let r = await fetch("/api/" + path, {
    cache: "no-store",
    signal: AbortSignal.timeout(15000),
  });
  if (!r.ok) throw Error(r.status);
  return r.json();
}
function navigate(t) {
  tab = t;
  document.querySelectorAll("section").forEach((s) => (s.hidden = s.id !== t));
  document
    .querySelectorAll("[data-tab]")
    .forEach((b) => b.classList.toggle("selected", b.dataset.tab === t));
  if (t === "market") draw();
  if (t === "research") {
    get("review")
      .then((a) => {
        $("review").innerHTML =
          a
            .map((x) =>
              more(
                x.hours + "h · " + x.action + " · " + pct(x.mean),
                x.n +
                  " observations, " +
                  x.up +
                  " positive, " +
                  x.moves +
                  " rose 3% or more. Missing endpoints: " +
                  x.missing,
              ),
            )
            .join("") ||
          "<p>Waiting for the first mature hourly observations.</p>";
      })
      .catch(() => {
        $("review").textContent = "Review unavailable.";
      });
  }
  if (t !== "market") refresh(true);
}
function renderTable() {
  if (!live) return;
  let q = $("search").value.trim().toUpperCase(),
    f = $("filter").value;
  let rows = live.rows.filter(
    (x) => x.symbol.includes(q) && (!f || x.action === f),
  );
  if (order)
    rows.sort((a, b) =>
      a.f.r15 == null ? 1 : b.f.r15 == null ? -1 : order * (b.f.r15 - a.f.r15),
    );
  $("count").textContent = rows.length + " pairs";
  $("markets").innerHTML =
    rows
      .map(
        (x) =>
          '<button class="market ' +
          (coin === x.symbol ? "selected" : "") +
          '" data-coin="' +
          esc(x.symbol) +
          '"><span><b>' +
          esc(x.symbol) +
          "</b><small>" +
          price(x.price) +
          '</small></span><span class="' +
          tone(x.f.r15) +
          '">' +
          pct(x.f.r15) +
          "</span>" +
          label(x.action) +
          "</button>",
      )
      .join("") || "<p>No matching pairs.</p>";
}
function detail() {
  let r = live.rows.find((x) => x.symbol === coin);
  if (!r) return;
  let f = r.f,
    p = r.plan,
    b = r.book;
  $("summary").innerHTML =
    '<div class="line"><h2>' +
    esc(coin) +
    " / USD</h2>" +
    label(r.action) +
    '</div><div class="line"><div class="big">' +
    price(r.price) +
    '</div><span class="' +
    tone(f.r60) +
    '">' +
    pct(f.r60) +
    " · 1h</span></div><small>" +
    esc(r.source) +
    " · " +
    esc(r.kind) +
    " · " +
    esc(r.sector) +
    "</small>";
  const open = [...$("evidence").querySelectorAll("details")].map(
    (d) => d.open,
  );
  $("evidence").innerHTML =
    '<div class="metrics">' +
    metric("Support", price(f.support)) +
    metric("Resistance", price(f.resistance)) +
    metric("Relative volume", f.vol == null ? "—" : num(f.vol) + "×") +
    metric("Spread", b ? num(b.spread, 3) + " bps" : "—") +
    "</div>" +
    (p
      ? "<h3>" +
        (r.action === "PAPER BUY NOW"
          ? "Paper entry"
          : "Scenario under review") +
        '</h3><div class="metrics">' +
        metric("Modeled fill", price(p.entry)) +
        metric("Target", price(p.target), "positive") +
        metric("Stop", price(p.stop), "negative") +
        metric("Reward / risk", num(p.rr) + "×") +
        "</div><p>" +
        pct(p.gain) +
        " target · " +
        pct(-p.loss) +
        " stop after modeled costs. The target is a required price, not a forecast.</p>"
      : "") +
    "<h3>Why this signal?</h3><p>" +
    esc(
      r.why.join(" · ") || "No qualifying pattern in the available history.",
    ) +
    "</p>" +
    (r.blocks.length
      ? '<p class="amber">' + esc(r.blocks.join(" · ")) + "</p>"
      : '<p class="positive">The entry passes the current paper-trading rules.</p>') +
    "<details><summary>Evidence · " +
    num(r.points) +
    " of " +
    r.assessed +
    " assessed points</summary><p>Blank factors are unknown. This score is descriptive and does not estimate win probability.</p>" +
    Object.entries(r.factors)
      .map(([k, v]) =>
        item(
          k,
          v == null ? "Unassessed" : num(v) + " / " + live.settings.weights[k],
        ),
      )
      .join("") +
    "</details>" +
    "<details><summary>Quotes, volume and price history</summary>" +
    item("Continuous minutes", r.minutes) +
    item("Last closed minute", when(f.end)) +
    item("Book", b ? b.source + " · " + when(b.at) : "No verified depth") +
    item(
      "Observed buyer share · 60s",
      pct(r.flow == null ? null : r.flow * 100),
    ) +
    item("Coinbase last", price(r.secondary?.[1])) +
    item("CoinGecko cap", price(r.aggregate?.cap)) +
    item("5m closed", pct(f.r5)) +
    item("15m closed", pct(f.r15)) +
    item("4h closed", pct(f.r240)) +
    item("RSI · simple 14", num(f.rsi)) +
    item("Support tests", f.touches) +
    "</details>" +
    more(
      "How is the entry calculated?",
      "Atlas walks the visible ask prices for a $" +
        live.settings.size +
        " simulated order. Both sides include " +
        num(live.settings.fee * 100, 4) +
        "% fees and " +
        num(live.settings.slip * 10000) +
        " basis points of extra slippage. A decision expires if the underlying data ages out.",
    );
  $("evidence")
    .querySelectorAll("details")
    .forEach((d, i) => (d.open = !!open[i]));
}
function market() {
  let d = live,
    rows = d.rows,
    usable = rows.filter((x) => x.f.end && d.now - x.f.end < 85),
    buy = rows.filter((x) => x.action === "PAPER BUY NOW"),
    books = rows.filter((x) => x.book).length,
    green = usable.filter((x) => x.f.r60 > 0).length;
  $("clock").textContent = "Scan · " + when(d.asof);
  $("status").textContent = d.connected
    ? "Kraken connected"
    : "Feed unavailable";
  $("status").className = d.connected ? "positive" : "amber";
  $("warning").textContent = !d.connected
    ? "Kraken is disconnected, warming up or offline. Paper entries are disabled."
    : !usable.length
      ? "Building continuous minute history. Quotes can arrive before the first complete scan."
      : journal?.maintenance?.length
        ? "Kraken notice · " +
          journal.maintenance[0].title +
          " · " +
          journal.maintenance[0].phase
        : "";
  $("stats").innerHTML =
    tile(
      "Paper buy now",
      buy.length,
      buy
        .slice(0, 3)
        .map((x) => x.symbol)
        .join(" · ") || "No active entries",
    ) +
    tile(
      "Watch",
      rows.filter((x) => x.action === "WATCH").length,
      "Developing patterns",
    ) +
    tile("Fresh books", books + " / " + rows.length, "Verified depth") +
    tile(
      "Positive over 1h",
      usable.length ? num((100 * green) / usable.length, 1) + "%" : "—",
      usable.length + " continuous histories",
    );
  let groups = {};
  for (let x of usable) (groups[x.sector] ??= []).push(x.f.r60);
  $("sectors").innerHTML =
    Object.entries(groups)
      .map(([k, v]) => {
        v.sort((a, b) => a - b);
        return [
          k,
          (v[Math.floor(v.length / 2)] + v[Math.floor((v.length - 1) / 2)]) / 2,
        ];
      })
      .sort((a, b) => b[1] - a[1])
      .map(([k, v]) => metric(k, pct(v), tone(v)))
      .join("") || "<p>Waiting for complete histories.</p>";
  renderTable();
  detail();
}
async function loadChart() {
  let s = coin;
  try {
    let data = await get("chart?s=" + encodeURIComponent(s));
    if (coin === s) {
      bars = data;
      chartAt = Date.now();
      draw();
    }
  } catch {
    if (coin === s) {
      bars = [];
      draw();
    }
  }
}
function draw(mouse) {
  let c = $("plot"),
    w = c.clientWidth,
    h = c.clientHeight;
  if (!w) return;
  let scale = window.devicePixelRatio || 1;
  c.width = w * scale;
  c.height = h * scale;
  let g = c.getContext("2d");
  g.scale(scale, scale);
  g.font = "11px system-ui";
  g.fillStyle = "#9caec1";
  let end = bars.at(-1)?.[0],
    start = end - 60 * (period - 1),
    a = bars.filter((b) => b[0] >= start);
  $("hint").textContent = "Minute closes · " + a.length + " bars";
  if (a.length < 2) {
    g.fillText("Waiting for minute history", 12, 60);
    return;
  }
  let lo = Math.min(...a.map((b) => b[4])),
    hi = Math.max(...a.map((b) => b[4])),
    delta = hi - lo || lo * 0.001,
    W = w - 83;
  let X = (b) => 6 + ((b[0] - start) / (end - start)) * (W - 10),
    Y = (v) => 15 + ((hi - v) / delta) * (h - 50);
  g.strokeStyle = "#263746";
  for (let i = 0; i < 5; i++) {
    let y = 15 + ((h - 50) * i) / 4;
    g.beginPath();
    g.moveTo(6, y);
    g.lineTo(W, y);
    g.stroke();
    g.fillText(price(hi - (delta * i) / 4), W + 6, y + 3);
  }
  let color = a.at(-1)[4] >= a[0][4] ? "#5ce3bc" : "#ff8d98";
  g.strokeStyle = color;
  g.lineWidth = 1.8;
  let grad = g.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, color + "40");
  grad.addColorStop(1, color + "00");
  let segments = [];
  for (let b of a) {
    if (!segments.length || b[0] - segments.at(-1).at(-1)[0] !== 60)
      segments.push([]);
    segments.at(-1).push(b);
  }
  for (let seg of segments) {
    g.beginPath();
    seg.forEach((b, i) => g[i ? "lineTo" : "moveTo"](X(b), Y(b[4])));
    g.stroke();
    g.lineTo(X(seg.at(-1)), h - 32);
    g.lineTo(X(seg[0]), h - 32);
    g.closePath();
    g.fillStyle = grad;
    g.fill();
  }
  g.fillStyle = "#9caec1";
  for (let i = 0; i < 3; i++) {
    let d = new Date(1000 * (start + (i * (end - start)) / 2));
    g.fillText(
      d.toLocaleTimeString("en-US", {
        timeZone: "America/New_York",
        hour: "numeric",
        minute: "2-digit",
      }),
      Math.max(1, ((W - 45) * i) / 2),
      h - 7,
    );
  }
  if (mouse != null) {
    let b = a.reduce((x, y) =>
      Math.abs(X(x) - mouse) < Math.abs(X(y) - mouse) ? x : y,
    );
    g.fillStyle = color;
    g.beginPath();
    g.arc(X(b), Y(b[4]), 4, 0, Math.PI * 2);
    g.fill();
    $("hint").textContent = price(b[4]) + " · " + when(b[0] + 60);
  }
}
async function showRun(t) {
  selectedRun = t;
  let r = await get("run?t=" + t);
  if (selectedRun !== t) return;
  $("run").innerHTML =
    "<small>HISTORICAL · " +
    when(r.observed) +
    "</small><h2>" +
    esc(r.stage) +
    "</h2>" +
    label(r.decision) +
    "<p>" +
    esc(r.summary) +
    "</p>" +
    (r.gap || r.missing.length
      ? '<p class="amber">Incomplete chain. Missing snapshots were left blank.</p>'
      : "") +
    item("Previous record", when(r.prior)) +
    item(
      "Qualified earlier, no longer active",
      (r.faded || []).join(", ") || "None",
    ) +
    r.quarters.map((q) => item(q.stage, q.summary)).join("") +
    "<h3>Evidence at this time</h3>" +
    Object.entries(r.coins)
      .slice(0, 12)
      .map(([s, x]) =>
        more(
          s + " · " + x.action + " · " + price(x.price),
          [
            ...x.reasons,
            ...x.blocks,
            "Prior developing observations this hour: " + x.observations,
          ].join(" · "),
        ),
      )
      .join("") +
    "<h3>Changes</h3>" +
    r.changes.map((x) => item(x[0], x[1] + " → " + x[2])).join("");
}
function journalView() {
  let j = journal;
  if (!j) return;
  $("runs").innerHTML =
    j.runs
      .map(
        (r) =>
          '<button class="item" data-run="' +
          r.slot +
          '"><small>' +
          when(r.slot) +
          "</small><b>" +
          esc(r.stage) +
          "</b><small>" +
          esc(r.summary) +
          "</small></button>",
      )
      .join("") ||
    "<p>The first snapshot will appear at the next scheduled interval.</p>";
  $("export").hidden = !j.runs.some((r) => r.stage === "Hourly master");
  if (j.runs.length && !selectedRun)
    showRun(j.runs[0].slot).catch(() => {
      $("run").textContent = "Report unavailable.";
    });
  if (!j.runs.length)
    $("run").textContent = "Reports run at :00, :15, :30, :45 and :55 ET.";
  let valid = j.trades.filter((p) => !p.gap && p.net != null),
    pnl = valid.reduce((s, p) => s + (p.net * p.size) / 100, 0);
  $("performance").innerHTML =
    '<div class="stats">' +
    tile(
      "Net simulated P&L",
      valid.length ? price(pnl) : "—",
      "Last 200 positions",
    ) +
    tile("Closed without gaps", valid.length) +
    tile(
      "Win rate",
      valid.length
        ? pct((100 * valid.filter((p) => p.net > 0).length) / valid.length)
        : "—",
    ) +
    tile("Excluded for gaps", j.trades.filter((p) => p.gap).length) +
    "</div>";
  $("pulses").innerHTML =
    j.pulses
      .map((x) =>
        more(
          x.symbol + " · " + x.kind + " · " + when(x.first),
          "First modeled entry " +
            price(x.plan.entry) +
            " · last observed " +
            when(x.last) +
            " · " +
            x.why.join(" · "),
        ),
      )
      .join("") || "<p>No qualifying scans recorded yet.</p>";
  $("trades").innerHTML =
    j.trades
      .map((p) =>
        more(
          p.symbol +
            " · " +
            p.status +
            " · " +
            pct(p.net) +
            (p.gap ? " · gap" : ""),
          when(p.opened) +
            " · Entry " +
            price(p.entry) +
            " · Target " +
            price(p.target) +
            " · Stop " +
            price(p.stop) +
            " · Exit " +
            price(p.exit),
        ),
      )
      .join("") || "<p>No simulated positions recorded.</p>";
  $("audits").innerHTML =
    j.audits
      .map((a) => item(a.s + " · " + pct(a.move), a.early + " · " + when(a.t)))
      .join("") || "<p>No qualifying windows logged.</p>";
  $("health").innerHTML =
    item("Exchange state", live?.system) +
    item("Database on disk", num(j.db / 1e6) + " MB") +
    item("Available space", num(j.disk / 1e9) + " GB") +
    item("Last successful scan", when(live?.asof)) +
    j.maintenance
      .map((m) => item(m.title, m.phase + " · " + m.expected_start_utc))
      .join("");
  $("feeds").innerHTML =
    Object.entries(j.health)
      .sort((a, b) => Number(a[1].ok) - Number(b[1].ok))
      .map(([k, v]) => item(k, v.info + " · " + when(v.at)))
      .join("") || "No checks yet";
  headlines();
}
function headlines() {
  let q = $("newsSearch").value.toLowerCase();
  $("headlines").innerHTML =
    (journal?.news || [])
      .filter((n) => (n.source + " " + n.title).toLowerCase().includes(q))
      .map(
        (n) =>
          "<article><small>" +
          esc(n.source) +
          '</small><h2><a rel="noopener noreferrer" target="_blank" href="' +
          esc(n.url) +
          '">' +
          esc(n.title) +
          "</a></h2><small>Published " +
          when(n.published) +
          "<br>First seen " +
          when(n.seen) +
          "</small></article>",
      )
      .join("") || "<p>No matching headlines.</p>";
}
function expire() {
  if (!live) return;
  let now = live.now + (Date.now() - last) / 1000;
  let stale = fail || now - live.asof > 18;
  let changed = false;
  for (let r of live.rows) {
    if (
      stale ||
      (r.book && now - r.book.at > 25) ||
      (r.f.end && now - r.f.end >= 85 && r.action === "PAPER BUY NOW")
    ) {
      if (
        r.book ||
        r.action === "PAPER BUY NOW" ||
        (stale && r.price != null)
      ) {
        r.action = "DATA GAP";
        r.blocks = ["Waiting for refreshed market evidence"];
        r.book = null;
        r.price = null;
        r.plan = null;
        changed = true;
      }
    }
  }
  if (stale) live.connected = false;
  if (changed) market();
  if (stale) {
    $("warning").textContent =
      "Feed stale or unavailable. Displayed history may be old. Entries suspended.";
    $("status").textContent = "Stale data";
    $("status").className = "amber";
  }
}
async function refresh(force = false) {
  if (lock) return;
  lock = true;
  try {
    let start = Date.now();
    live = await get("live");
    last = start;
    fail = false;
    market();
    expire();
    if (Date.now() - chartAt > 50000) loadChart();
    if (force || Date.now() - lastJournal > 55000) {
      try {
        journal = await get("journal");
        lastJournal = Date.now();
        journalView();
      } catch {
        $("warning").textContent = "Journal could not refresh.";
      }
    }
  } catch {
    fail = true;
    expire();
    $("warning").textContent =
      "Connection failed. Entries suspended until the next successful scan.";
  } finally {
    lock = false;
  }
}
$("guide").innerHTML = [
  [
    "Paper Buy Now",
    "A range rebound, breakout or acceleration meets the simulation rules. Only the hourly master can open a simulated position. No exchange order is sent.",
  ],
  [
    "Why a watch can become a buy",
    "A watch has a pattern and at least one unresolved condition. Open the asset to see the current blockers. A high partial score alone cannot qualify it.",
  ],
  [
    "Support and resistance",
    "The lowest and highest prices in the preceding hour. A repeated test needs a rebound between touches.",
  ],
  [
    "Relative volume",
    "The latest minute’s dollar volume divided by the median of the previous 20 minutes. A value of 2 means twice as much traded.",
  ],
  [
    "Spread and depth",
    "Spread is the distance between the cheapest seller and highest buyer. A basis point is 0.01%. Depth tells us how much can be filled at nearby prices.",
  ],
  [
    "RSI and ATR",
    "RSI compares total gains with all price changes over 14 minutes. ATR averages the 14 most recent true ranges and helps set a stop buffer.",
  ],
  [
    "Reward and risk",
    "Expected gain at the modeled target divided by loss at the modeled stop. Neither price is guaranteed to fill.",
  ],
  [
    "Workflow memory",
    "A new scan records the prior snapshot and changes. Each hourly master ranks currently valid candidates by earlier observations, then modeled reward/risk.",
  ],
  [
    "Evidence score",
    "Measured factors carry their original weights. Missing macro, derivatives and fundamental evidence stays blank. Scores are separate from executable price checks.",
  ],
  [
    "Data gaps",
    "A missing minute breaks the price history. A stale or invalid book blocks a paper entry. Reports preserve any missing predecessors.",
  ],
]
  .map((x) => more(...x))
  .join("");
document.addEventListener("click", (ev) => {
  let b = ev.target.closest("button");
  if (!b) return;
  let d = b.dataset;
  if (d.tab) navigate(d.tab);
  if (d.coin) {
    coin = d.coin;
    bars = [];
    draw();
    detail();
    renderTable();
    loadChart();
    if (innerWidth < 881) document.querySelector(".detail").scrollIntoView();
  }
  if (d.n) {
    period = +d.n;
    document
      .querySelectorAll("[data-n]")
      .forEach((x) => x.classList.toggle("selected", x === b));
    draw();
  }
  if (d.run)
    showRun(+d.run).catch(() => {
      $("run").textContent = "Record unavailable.";
    });
});
$("sort").onclick = () => {
  order = order === 0 ? 1 : order === 1 ? -1 : 0;
  $("sort").textContent =
    "15m " + (order === 1 ? "↓" : order === -1 ? "↑" : "↕");
  renderTable();
};
$("search").oninput = renderTable;
$("filter").onchange = renderTable;
$("newsSearch").oninput = headlines;
$("refresh").onclick = () => refresh(true);
$("plot").onpointermove = (e) => draw(e.offsetX);
$("plot").onpointerleave = () => draw();
window.onresize = () => draw();
document.addEventListener("visibilitychange", () => {
  expire();
  if (!document.hidden) refresh(true);
});
refresh(true);
setInterval(() => {
  if (!document.hidden) refresh();
}, 10000);
setInterval(expire, 1000);
