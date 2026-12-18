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
  if (t === "market") {
    draw();
    if (!chartAt) loadChart();
  }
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
if (!/Mac|iPhone/.test(navigator.platform))
  document.querySelector("kbd").textContent = "Ctrl K";
const ico = (k) => icons[k] || "",
  $all = (s) => Array.from(document.querySelectorAll(s));
$all("[data-i]").forEach((i) => (i.outerHTML = ico(i.dataset.i)));
let seq = 0;
function token(s, big = false) {
  let n = "t" + ++seq + "_";
  return (
    '<span class="token ' +
    (big ? "large" : "") +
    '">' +
    (tokens[s]?.replaceAll("__", n) || esc(s[0])) +
    "</span>"
  );
}
const sig = (a) =>
  '<span class="chip ' +
  ({ "PAPER BUY NOW": "positive", WATCH: "amber", "AVOID CHASING": "negative" }[
    a
  ] || "") +
  '">' +
  ({
    "PAPER BUY NOW": "Paper buy",
    "NO SETUP": "No setup",
    WATCH: "Watch",
    "DATA GAP": "Data gap",
    "AVOID CHASING": "Extended",
  }[a] || esc(a)) +
  "</span>";
const selected = () => live?.rows.find((x) => x.symbol === coin);
const pins = new Set(
  (() => {
    try {
      return JSON.parse(localStorage.getItem("atlasPins") || "[]");
    } catch {
      return [];
    }
  })(),
);
let pinned = false,
  sector = "",
  focusList = "";
function resetList() {
  sector = "";
  pinned = false;
  focusList = "";
  $("filter").value = "";
  $("search").value = "";
  order = 0;
  $("sort").textContent = "15m ↕";
}
function renderTable() {
  if (!live) return;
  let q = $("search").value.trim().toUpperCase(),
    f = $("filter").value;
  let rows = live.rows.filter(
    (x) =>
      x.symbol.includes(q) &&
      (!f || x.action === f) &&
      (!sector || x.sector === sector) &&
      (!pinned || pins.has(x.symbol)) &&
      (!focusList || (focusList === "Positive" ? x.f.r60 > 0 : !x.book)),
  );
  if (order)
    rows.sort((a, b) =>
      a.f.r15 == null ? 1 : b.f.r15 == null ? -1 : order * (b.f.r15 - a.f.r15),
    );
  $("count").textContent = rows.length;
  $("pins").classList.toggle("selected", pinned);
  const extra = [sector, pinned ? "Favorites" : "", focusList]
    .filter(Boolean)
    .join(" · ");
  $("subset").innerHTML = extra
    ? '<button class="plain" data-clear="1">' + esc(extra) + " ×</button>"
    : "";
  let active = $("markets").contains(document.activeElement)
    ? document.activeElement?.dataset.coin
    : null;
  $("markets").innerHTML =
    rows
      .map(
        (x) =>
          '<button class="market gridrow ' +
          (coin === x.symbol ? "selected" : "") +
          '" data-coin="' +
          esc(x.symbol) +
          '"><span class="asset">' +
          token(x.symbol) +
          esc(x.symbol) +
          "</span><span>" +
          price(x.price) +
          '</span><span class="' +
          tone(x.f.r15) +
          '">' +
          pct(x.f.r15) +
          "</span>" +
          sig(x.action) +
          "</button>",
      )
      .join("") ||
    "<p>" +
      (pinned
        ? "Star a coin next to its name to save it here."
        : "No matches for these filters.") +
      '</p><button data-clear="1">Show all markets</button>';
  if (active)
    $all(".market")
      .find((x) => x.dataset.coin === active)
      ?.focus({ preventScroll: true });
}
const help = {
  score: [
    "Evidence score",
    "Each test adds points only when its data is available. Check how many points were assessed. A high score does not override stale prices, thin order books or an unsafe entry. The hourly master can open one simulated position at :55.",
  ],
  Support: [
    "Support",
    "A recent low where buyers stepped in. Falling below it can invalidate a rebound.",
  ],
  Resistance: [
    "Resistance",
    "A recent high where selling appeared. A target beyond it may require a breakout.",
  ],
  "Relative volume": [
    "Relative volume",
    "The latest minute’s dollar volume divided by the typical volume in the previous 20 minutes. 2× means twice the usual activity.",
  ],
  Spread: [
    "Spread",
    "The distance between the best buying and selling prices. 10 basis points is 0.1%. A wider spread costs more to cross.",
  ],
  chart: [
    "Reading the chart",
    "Each candle shows opening, highest, lowest and closing prices for one interval. Green means it closed higher than it opened. Drag to travel in time. Pinch or scroll to zoom. The latest completed candle may differ from the current ask. Indicators reset at gaps. The trading engine always uses one-minute bars.",
  ],
};
function modal(title, body) {
  $("mtitle").textContent = title;
  $("mbody").innerHTML = body;
  $("modal").showModal();
}
$("dismiss").onclick = () => $("modal").close();
$("modal").onclick = (e) => {
  if (e.target === $("modal")) $("modal").close();
};
function findMarket() {
  modal(
    "Find a market",
    '<input id="lookup" placeholder="Symbol or sector" aria-label="Find a market"><div id="found"></div>',
  );
  const input = $("lookup");
  input.oninput = () => {
    $("found").innerHTML =
      (live?.rows || [])
        .filter((x) =>
          (x.symbol + " " + x.sector)
            .toLowerCase()
            .includes(input.value.toLowerCase().trim()),
        )
        .map(
          (x) =>
            '<button data-coin="' +
            esc(x.symbol) +
            '"><span class="asset">' +
            token(x.symbol) +
            esc(x.symbol) +
            "</span>" +
            price(x.price) +
            sig(x.action) +
            "</button>",
        )
        .join("") || "<p>No markets found</p>";
  };
  input.onkeydown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      e.stopPropagation();
      $("found").querySelector("button")?.click();
    }
  };
  input.oninput();
  input.focus();
}
$("finder").onclick = findMarket;
$("pins").onclick = () => {
  pinned = !pinned;
  renderTable();
};
function decision(r) {
  const p = live.position,
    held = p?.symbol === coin && p.status === "OPEN";
  const stale = !live.connected || r.action === "DATA GAP" || !r.book;
  const title = stale
    ? "Wait for current data"
    : held
      ? r.book.bid <= p.stop
        ? "Stop reached · check simulated exit"
        : r.book.bid >= p.target
          ? "Target reached · check simulated exit"
          : live.now >= p.expires
            ? "Time limit reached"
            : "Hold simulated position"
      : {
          "NO SETUP": "No entry",
          WATCH: "Watch for confirmation",
          "PAPER BUY NOW": "Paper buy now",
          "AVOID CHASING": "Avoid chasing",
        }[r.action];
  const pos = $("position");
  pos.innerHTML = "";
  if (p) {
    const market = live.rows.find((x) => x.symbol === p.symbol);
    const open = p.status === "OPEN",
      closed = p.closed && live.now - p.closed <= 3600;
    if (open || closed) {
      const bid = live.connected && market?.book?.bid;
      const status = open
        ? !bid
          ? "Waiting for bid"
          : bid <= p.stop
            ? "Stop reached"
            : bid >= p.target
              ? "Target reached"
              : live.now >= p.expires
                ? "Time limit reached"
                : "Hold simulation"
        : p.status === "UNOBSERVED"
          ? "Outcome unavailable"
          : "Paper exit · " + esc(p.status);
      pos.innerHTML =
        '<button data-coin="' +
        esc(p.symbol) +
        '" class="brief line"><b>' +
        esc(p.symbol) +
        " · " +
        status +
        "</b><small>Entry " +
        price(p.entry) +
        " · Stop " +
        price(p.stop) +
        " · Target " +
        price(p.target) +
        (open ? " · Expires " + when(p.expires) : " · " + when(p.closed)) +
        "</small>" +
        ico("chevron-right") +
        "</button>";
    }
  }
  const reason = held
    ? "Modeled stop " +
      price(p.stop) +
      " · target " +
      price(p.target) +
      " · expires " +
      when(p.expires)
    : stale
      ? "A fresh validated order book and consecutive minute closes are required."
      : r.blocks.slice(0, 2).join(" · ") || r.why.slice(0, 2).join(" · ");
  $("decision").innerHTML =
    '<div class="brief"><div class="line"><b>' +
    esc(title) +
    "</b><small>" +
    esc(coin) +
    " / USD</small></div><p>" +
    esc(reason) +
    "</p></div>" +
    (p
      ? '<button class="plain" data-coin="' +
        esc(p.symbol) +
        '">' +
        (p.status === "OPEN" ? "Open simulation" : "Last simulation") +
        " · " +
        esc(p.symbol) +
        " · " +
        esc(p.status) +
        " " +
        pct(p.net) +
        "</button>"
      : "");
  let depth = r.book && r.depth;
  if (depth) {
    const mx = Math.max(
      ...[...depth.bids, ...depth.asks].map((x) => x[0] * x[1]),
    );
    $("depth").innerHTML =
      '<p>Visible orders · price and dollar value at each level. Longer bars mean more liquidity.</p><div class="ladder">' +
      ["bids", "asks"]
        .map(
          (k, i) =>
            "<div><b>" +
            (i ? "Sellers" : "Buyers") +
            "</b>" +
            depth[k]
              .map(
                ([pr, v]) =>
                  '<div class="line level" style="background:linear-gradient(to right,' +
                  (i ? "#ff65892a" : "#27d79c29") +
                  " " +
                  (100 * pr * v) / mx +
                  '%,transparent 0)"><span class="' +
                  (i ? "negative" : "positive") +
                  '">' +
                  price(pr) +
                  "</span>" +
                  price(v * pr) +
                  "</div>",
              )
              .join("") +
            "</div>",
        )
        .join("") +
      "</div>";
  } else $("depth").innerHTML = "<p>Waiting for fresh, verified depth.</p>";
  const stories = (journal?.news || []).filter((n) => n.tags?.includes(coin));
  $("related").innerHTML =
    stories
      .map(
        (n) =>
          '<p><a rel="noopener noreferrer" target="_blank" href="' +
          esc(n.url) +
          '">' +
          esc(n.title) +
          "</a><br>" +
          esc(n.source) +
          " · " +
          when(n.seen) +
          "</p>",
      )
      .join("") || "<p>No related headlines in the latest feed.</p>";
  plan();
}
function plan() {
  const r = selected(),
    a = +$("cost").value,
    m = +$("size").value,
    g = +$("goal").value,
    l = +$("risk").value;
  if (!r || !(a > 0 && m > 0 && g > 0 && l > 0 && l < 100)) {
    $("sim").innerHTML =
      "<p>Enter a positive entry, size and target with a loss limit below 100%.</p>";
    return;
  }
  const { fee, slip } = live.settings,
    k = ((1 - fee) * (1 - slip)) / ((1 + fee) * (1 + slip)),
    bid = live.connected && r.book?.bid,
    ret = bid ? 100 * ((bid * k) / a - 1) : null;
  $("sim").innerHTML =
    item("Break-even", price(a / k)) +
    item("Target", price((a * (1 + g / 100)) / k)) +
    item("Stop", price((a * (1 - l / 100)) / k)) +
    item(
      "Estimated exit now",
      bid ? pct(ret) + " · " + price((ret * m) / 100) : "Bid unavailable",
    ) +
    "<p>" +
    (bid
      ? ret >= g
        ? "Target reached"
        : ret <= -l
          ? "Loss limit reached"
          : "Between your exit levels"
      : "Waiting for a verified bid") +
    ". Estimate uses " +
    pct(fee * 100) +
    " fees and " +
    pct(slip * 100) +
    " slippage per side. Large orders may move the price further.</p>";
}
$("planner").oninput = plan;
$("useAsk").onclick = () => {
  $("cost").value = selected()?.book?.ask || "";
  plan();
};
function statsView(rows, usable, buy, books, green) {
  const watch = rows.filter((x) => x.action === "WATCH"),
    leader = usable.slice().sort((a, b) => b.f.r60 - a.f.r60)[0];
  const art = (x) =>
    '<svg class="art" viewBox="0 0 92 56" fill="none" aria-hidden="true">' +
    x +
    "</svg>";
  const ring = (n, total) =>
    art(
      '<circle cx="60" cy="28" r="21" stroke="#313141" stroke-width="7"/><circle cx="60" cy="28" r="21" stroke="currentColor" stroke-width="7" stroke-linecap="round" transform="rotate(-90 60 28)" pathLength="100" stroke-dasharray="' +
        (total ? (100 * n) / total : 0) +
        ' 100"/><circle cx="60" cy="28" r="4" fill="currentColor"/>',
    );
  const card = (key, ic, title, value, desc, color, graphic) =>
    '<button class="stat" data-stat="' +
    key +
    '" style="--accent:' +
    color +
    '"><small>' +
    ico(ic) +
    title +
    '</small><div class="big">' +
    value +
    "</div><small>" +
    desc +
    "</small>" +
    graphic +
    "</button>";
  const values = usable.map((x) => x.f.r60).sort((a, b) => a - b),
    extent = Math.max(0.001, ...values.map(Math.abs));
  const dist = art(
    Array.from({ length: Math.min(19, values.length) }, (_, i) => {
      let v =
          values[
            Math.round(
              (i * (values.length - 1)) /
                Math.max(1, Math.min(18, values.length - 1)),
            )
          ],
        h = Math.max(2, 24 * Math.sqrt(Math.abs(v) / extent));
      return (
        '<rect x="' +
        i * 4.8 +
        '" y="' +
        (v > 0 ? 28 - h : 28) +
        '" width="3" height="' +
        h +
        '" rx="1" fill="' +
        (v > 0 ? "#42dcb0" : "#fa7588") +
        '"/>'
      );
    }).join(""),
  );
  const a = leader?.spark || [],
    lo = Math.min(...a),
    hi = Math.max(...a);
  const line = a
    .map(
      (v, i) =>
        (i * 90) / (a.length - 1) +
        "," +
        (46 - (36 * (v - lo)) / (hi - lo || 1)),
    )
    .join(" ");
  const radar = art(
    [10, 19, 27]
      .map(
        (v) =>
          '<circle cx="60" cy="28" r="' +
          v +
          '" stroke="currentColor" opacity=".36"/>',
      )
      .join("") +
      '<path d="M60 28L61 1A27 27 0 0 1 85 18Z" fill="currentColor" opacity=".3"/><path d="M60 28L85 18" stroke="currentColor"/>' +
      watch
        .slice(0, 10)
        .map(
          (_, i) =>
            '<circle cx="' +
            (60 + (11 + i) * Math.cos(i * 4 - 1)) +
            '" cy="' +
            (28 + (11 + i) * Math.sin(i * 4 - 1)) +
            '" r="2.4" fill="currentColor"/>',
        )
        .join("") +
      "</svg>",
  );
  $("stats").innerHTML =
    card(
      "watch",
      "radar",
      "On watch",
      watch.length,
      buy.length + " paper buy" + (buy.length === 1 ? "" : "s") + " now",
      "#b295ff",
      radar,
    ) +
    card(
      "green",
      "chart-column",
      "Market breadth",
      usable.length ? num((100 * green) / usable.length, 1) + "%" : "—",
      green + " of " + usable.length + " up · 1h",
      "#46deaf",
      dist,
    ) +
    card(
      "leader",
      "trending-up",
      "Top mover",
      leader
        ? esc(leader.symbol) +
            ' <span style="color:' +
            (leader.f.r60 >= 0 ? "var(--mint)" : "var(--red)") +
            ';font-size:14px">' +
            pct(leader.f.r60) +
            "</span>"
        : "—",
      "Highest return · 1h",
      leader?.f.r60 < 0 ? "var(--red)" : "var(--mint)",
      a.length > 1
        ? art(
            '<polyline points="' +
              line +
              '" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>',
          )
        : "",
    ) +
    card(
      "books",
      "shield-check",
      "Fresh books",
      books + " <span>/ " + rows.length + "</span>",
      "Verified market depth",
      "#81acff",
      ring(books, rows.length),
    );
  $("stats").dataset.leader = leader?.symbol || "";
}
function cycle() {
  if (!journal || !live) return;
  const hour = Math.floor(live.now / 3600) * 3600;
  $("cycle").innerHTML = [0, 15, 30, 45, 55]
    .map((m, i) => {
      let t = hour + m * 60,
        x = journal.runs.find((y) => y.slot === t);
      return item(
        ":" +
          String(m).padStart(2, "0") +
          " · " +
          [
            "Discovery",
            "Momentum",
            "Confirmation",
            "Execution",
            "Hourly master",
          ][i],
        x ? "Recorded" : live.now > t + 60 ? "Missing" : "Pending",
      );
    })
    .join("");
}
function detail() {
  if (!live) return;
  let r = live.rows.find((x) => x.symbol === coin);
  if (!r) return;
  let f = r.f,
    p = r.plan,
    b = r.book;
  $("summary").innerHTML =
    '<div class="line"><div class="asset">' +
    token(coin, true) +
    '<button class="plain asset" id="pick"><strong>' +
    esc(coin) +
    " <em>/ USD</em></strong>" +
    ico("chevron-down") +
    '</button><button class="plain" id="favorite" aria-label="Toggle favorite" style="color:' +
    (pins.has(coin) ? "var(--amber)" : "var(--muted)") +
    '">' +
    ico("star") +
    '</button></div><button class="plain" id="briefLink">' +
    sig(r.action) +
    ico("chevron-right") +
    '</button></div><div class="actions quote"><div class="big">' +
    price(r.price) +
    '</div><span class="' +
    tone(f.r60) +
    '">' +
    pct(f.r60) +
    " · 1h</span><small>" +
    esc(r.source) +
    "</small></div>";
  $("pick").onclick = findMarket;
  $("briefLink").onclick = () => {
    if (document.querySelector(".expanded")) $("expand").click();
    $("decision").scrollIntoView({ block: "center" });
  };
  $("favorite").onclick = () => {
    if (pins.has(coin)) pins.delete(coin);
    else pins.add(coin);
    try {
      localStorage.setItem("atlasPins", JSON.stringify([...pins]));
    } catch {}
    detail();
    renderTable();
  };
  decision(r);
  $("metrics").innerHTML = Object.entries({
    Support: price(f.support),
    Resistance: price(f.resistance),
    "Relative volume": f.vol == null ? "—" : num(f.vol) + "×",
    Spread: b ? num(b.spread, 3) + " bps" : "—",
  })
    .map(
      ([k, v]) =>
        '<div><button class="plain" data-help="' +
        k +
        '">' +
        k +
        " " +
        ico("info") +
        "</button><b>" +
        v +
        "</b></div>",
    )
    .join("");
  const open = [...$("evidence").querySelectorAll("details")].map(
    (d) => d.open,
  );
  $("evidence").innerHTML =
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
    (r.history
      ? item(
          "Stored in last 61 minutes",
          r.history.available +
            " / 61 · " +
            r.history.missing.length +
            " missing",
        )
      : "") +
    (r.history?.previous
      ? item(
          "Historical 1h move · excluded from entry",
          pct(r.history.previous.r60) +
            " ending " +
            when(r.history.previous.end),
        )
      : "") +
    "<details><summary>Evidence · " +
    num(r.points) +
    " of " +
    r.assessed +
    " assessed points</summary><p>Blank factors are unknown. This score is descriptive and does not estimate win probability.</p>" +
    Object.entries(r.factors)
      .map(
        ([k, v]) =>
          item(
            k,
            v == null
              ? "Unassessed"
              : num(v) + " / " + live.settings.weights[k],
          ) +
          (v == null
            ? ""
            : '<div class="track"><div style="width:' +
              (100 * v) / live.settings.weights[k] +
              '%"></div></div>'),
      )
      .join("") +
    (r.aggregate
      ? item(
          "24h turnover / cap",
          pct((100 * r.aggregate.volume) / r.aggregate.cap),
        ) +
        item(
          "Cap / diluted valuation",
          pct((100 * r.aggregate.cap) / r.aggregate.fdv),
        )
      : "") +
    (r.context
      ? item(
          "Positive over 1h",
          pct(100 * r.context.breadth) +
            " across " +
            r.context.count +
            " markets",
        )
      : "") +
    (r.perp
      ? item(
          r.perp.contract + " · funding",
          (r.perp.funding * 100).toFixed(5) + "%",
        ) + item("Open interest · contracts", num(r.perp.oi))
      : "") +
    "<p>Token metrics earn 5 each for $100M market cap, 1% daily turnover and 50% of diluted valuation. Market context awards 3 each for positive BTC and ETH hourly returns and 4 for at least 55% positive breadth. Active perpetual contracts earn 5 for funding within ±0.01%.</p>" +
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
  statsView(rows, usable, buy, books, green);
  cycle();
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
      .map(
        ([k, v]) =>
          '<button data-sector="' +
          esc(k) +
          '" class="' +
          tone(v) +
          '" style="background:rgba(' +
          (v >= 0 ? "47,209,160" : "255,99,126") +
          "," +
          Math.min(0.38, 0.09 + Math.abs(v) * 0.13) +
          ')">' +
          esc(k) +
          "<b>" +
          pct(v) +
          "</b></button>",
      )
      .join("") || "<p>Waiting for complete histories.</p>";
  renderTable();
  detail();
}
let style = "Area",
  interval = 1,
  cmp = false,
  compareBars = [],
  generation = 0,
  loaded = "",
  chart,
  studies = new Set(["Volume"]),
  hover,
  chartError = "";
const lib = LightweightCharts,
  bench = () => (coin === "ETH" ? "BTC" : "ETH");
const dates = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    month: "short",
    day: "numeric",
  }),
  hours = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    hourCycle: "h23",
    hour: "2-digit",
    minute: "2-digit",
  });
$("period").innerHTML = [1, 5, 15, 30, 60, 240, 1440]
  .map(
    (n, i) =>
      '<button class="' +
      (i ? "" : "selected") +
      '" data-n="' +
      n +
      '">' +
      ["1m", "5m", "15m", "30m", "1h", "4h", "1D"][i] +
      "</button>",
  )
  .join("");
function redraw(reset = false) {
  if (tab !== "market") return;
  const el = $("plot"),
    range = !reset && chart?.timeScale().getVisibleRange();
  chart?.remove();
  chart = null;
  $("hint").textContent = "";
  $("compare").textContent = (cmp ? "− Remove " : "+ Compare ") + bench();
  $("loading").textContent =
    chartError || (!bars.length ? "No closed candles available yet" : "");
  $("barinfo").textContent = bars.length
    ? bars.length + " bars · Last close " + when(bars.at(-1)[0] + interval * 60)
    : "";
  if (!bars.length) return;
  const digits = Math.min(
    12,
    Math.max(2, 5 - Math.floor(Math.log10(bars.at(-1)[4]))),
  );
  const chartOptions = {
    autoSize: true,
    layout: {
      background: { color: "#14151d" },
      textColor: "#979ab1",
      fontSize: 11,
      fontFamily: "Inter, sans-serif",
    },
    grid: {
      vertLines: { color: "#1e202c" },
      horzLines: { color: "#272936", style: 2 },
    },
    timeScale: {
      rightOffset: 3,
      timeVisible: interval < 1440,
      secondsVisible: false,
      borderVisible: false,
      tickMarkFormatter: (t) =>
        (interval >= 240 || t % 86400 === 0 ? dates : hours).format(t * 1000),
    },
    localization: { timeFormatter: (t) => when(t) },
    rightPriceScale: {
      borderVisible: false,
      scaleMargins: { top: 0.14, bottom: studies.has("Volume") ? 0.24 : 0.1 },
    },
    crosshair: {
      mode: 0,
      vertLine: { color: "#9c92cd" },
      horzLine: { color: "#9c92cd" },
    },
  };
  chart = lib.createChart(el, chartOptions);
  const color = "#ab91ff",
    green = "#40d6aa",
    red = "#fc7388";
  const fmt = cmp
    ? { type: "percent", precision: 2, minMove: 0.01 }
    : { type: "price", precision: digits, minMove: 10 ** -digits };
  const main = chart.addSeries(
    cmp || style === "Line"
      ? lib.LineSeries
      : style === "Area"
        ? lib.AreaSeries
        : lib.CandlestickSeries,
    {
      priceFormat: fmt,
      color,
      lineColor: color,
      lineWidth: 2,
      topColor: "#956bff68",
      bottomColor: "#8055ff02",
      upColor: green,
      downColor: red,
      wickUpColor: green,
      wickDownColor: red,
      borderVisible: false,
      priceLineColor: color,
    },
  );
  const times = new Map(bars.map((b) => [b[0], b])),
    match = compareBars.find((b) => times.has(b[0]));
  const withGaps = (arr, fn) =>
    arr.flatMap((b, i) => {
      const point = { time: b[0], ...fn(b) };
      if (i && b[0] - arr[i - 1][0] > interval * 60) {
        point.lineStyle = lib.LineStyle.Dotted;
        return [{ time: arr[i - 1][0] + interval * 60 }, point];
      }
      return [point];
    });
  if (cmp && match) {
    const relative = (arr, base) =>
      withGaps(
        arr.filter((b) => b[0] >= match[0]),
        (b) => ({ value: 100 * (b[4] / base - 1) }),
      );
    main.setData(relative(bars, times.get(match[0])[4]));
    chart
      .addSeries(lib.LineSeries, {
        color: "#ffc17c",
        lineWidth: 2,
        priceFormat: fmt,
        priceLineVisible: false,
      })
      .setData(relative(compareBars, match[4]));
    $("barinfo").textContent =
      coin + " (violet) vs " + bench() + " (gold) · % since " + when(match[0]);
  } else {
    main.setData(
      withGaps(bars, (b) =>
        style === "Candle"
          ? { open: b[1], high: b[2], low: b[3], close: b[4] }
          : { value: b[4] },
      ),
    );
    for (const [name, n, col] of [
      ["EMA 9", 9, "#63d8fa"],
      ["EMA 21", 21, "#ffc17c"],
      ["SMA 50", 50, "#ff8cab"],
    ]) {
      if (!studies.has(name)) continue;
      let prev,
        buffer = [];
      const series = chart.addSeries(lib.LineSeries, {
        color: col,
        lineWidth: 1,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
        priceFormat: fmt,
      });
      series.setData(
        bars.map(([time, , , , v], i) => {
          if (i && time - bars[i - 1][0] !== interval * 60) {
            buffer = [];
            prev = undefined;
          }
          buffer.push(v);
          if (buffer.length > n) buffer.shift();
          if (buffer.length < n) return { time };
          prev =
            prev == null || n === 50
              ? buffer.reduce((a, b) => a + b, 0) / n
              : prev + (2 / (n + 1)) * (v - prev);
          return { time, value: prev };
        }),
      );
    }
    if (studies.has("1m levels"))
      for (let k of ["support", "resistance"]) {
        let v = selected()?.f[k];
        if (v)
          main.createPriceLine({
            price: v,
            title: k,
            color: k === "support" ? green : red,
            lineWidth: 1,
            lineStyle: 2,
          });
      }
  }
  if (studies.has("Volume") && !cmp) {
    const vol = chart.addSeries(lib.HistogramSeries, {
      priceScaleId: "vol",
      priceFormat: { type: "volume" },
      priceLineVisible: false,
      lastValueVisible: false,
    });
    vol.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    vol.setData(
      bars.map(([time, o, , , c, value]) => ({
        time,
        value,
        color: c >= o ? "#42c9a773" : "#ef70816b",
      })),
    );
  }
  const extra = !cmp && ["RSI 14", "MACD", "Bands"].some((k) => studies.has(k));
  el.parentElement.classList.toggle(
    "technical",
    !cmp && (studies.has("MACD") || studies.has("RSI 14")),
  );
  $("studies").classList.toggle("active", studies.size > 1);
  if (extra) {
    let gains = [],
      losses = [],
      closes = [],
      fast,
      slow,
      signal;
    const points = bars.map(([time, , , , v], i) => {
      if (i && bars[i - 1][0] + interval * 60 !== time) {
        gains = [];
        losses = [];
        closes = [];
        fast = slow = signal = undefined;
      }
      let pt = { time };
      if (closes.length) {
        const delta = v - closes.at(-1);
        gains.push(Math.max(delta, 0));
        losses.push(Math.max(-delta, 0));
        if (gains.length > 14) {
          gains.shift();
          losses.shift();
        }
        if (gains.length === 14) {
          let gain = gains.reduce((a, b) => a + b),
            loss = losses.reduce((a, b) => a + b);
          pt.rsi = gain + loss ? (100 * gain) / (gain + loss) : 50;
        }
      }
      closes.push(v);
      if (closes.length >= 20) {
        let vs = closes.slice(-20),
          mid = vs.reduce((a, b) => a + b) / 20,
          dev = 2 * Math.sqrt(vs.reduce((a, b) => a + (b - mid) ** 2, 0) / 20);
        pt.high = mid + dev;
        pt.low = mid - dev;
      }
      fast = fast == null ? v : fast + (2 * (v - fast)) / 13;
      slow = slow == null ? v : slow + (2 * (v - slow)) / 27;
      if (closes.length >= 26) {
        pt.macd = fast - slow;
        signal = signal == null ? pt.macd : signal + 0.2 * (pt.macd - signal);
        if (closes.length >= 34) {
          pt.signal = signal;
          pt.hist = pt.macd - signal;
        }
      }
      return pt;
    });
    function study(key, col, pane, title = "", hist = false) {
      let line = chart.addSeries(
        hist ? lib.HistogramSeries : lib.LineSeries,
        {
          color: col,
          priceFormat:
            key === "rsi" ? { type: "price", precision: 1, minMove: 0.1 } : fmt,
          lineWidth: 1,
          title,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
        },
        pane,
      );
      line.setData(
        points.map((x) =>
          x[key] == null
            ? { time: x.time }
            : {
                time: x.time,
                value: x[key],
                ...(hist
                  ? { color: x.hist >= 0 ? "#40d6aa80" : "#ff748980" }
                  : {}),
              },
        ),
      );
      return line;
    }
    if (studies.has("Bands")) {
      study("high", "#9c9ac6", 0);
      study("low", "#9c9ac6", 0);
    }
    chart.panes()[0].setStretchFactor(3.5);
    if (studies.has("RSI 14")) {
      let s = study("rsi", color, 1);
      for (let v of [30, 70])
        s.createPriceLine({
          price: v,
          color: "#615477",
          lineWidth: 1,
          lineStyle: 2,
          title: "RSI",
        });
      s.priceScale().applyOptions({
        scaleMargins: { top: 0.12, bottom: 0.12 },
      });
    }
    if (studies.has("MACD")) {
      let n = chart.panes().length;
      study("hist", green, n, "", true);
      study("macd", "#73d8ff", n);
      study("signal", "#ffc17c", n);
    }
  }
  const hint = (t) => {
    let b = times.get(t);
    $("hint").textContent = b
      ? "O " +
        price(b[1]) +
        "   H " +
        price(b[2]) +
        "   L " +
        price(b[3]) +
        "   C " +
        price(b[4]) +
        "   Vol " +
        num(b[5])
      : "";
  };
  chart.subscribeCrosshairMove((x) => hint(x.time));
  if (range && range.from < range.to) chart.timeScale().setVisibleRange(range);
  else
    chart
      .timeScale()
      .setVisibleLogicalRange({
        from: Math.max(0, bars.length - (innerWidth < 650 ? 55 : 125)),
        to: bars.length + 3,
      });
}
function draw() {
  if (tab === "market") redraw(true);
}
async function loadChart(force = false) {
  const id = ++generation,
    key = coin + "-" + interval + "-" + cmp,
    changed = key !== loaded;
  if (changed) {
    bars = [];
    compareBars = [];
    chartError = "Loading " + coin + " history…";
    redraw(true);
  }
  const fetchBars = (s) =>
    get("chart?s=" + encodeURIComponent(s) + "&interval=" + interval);
  try {
    const [a, b] = await Promise.all([
      fetchBars(coin),
      cmp ? fetchBars(bench()) : [],
    ]);
    if (id !== generation) return;
    bars = a;
    compareBars = b;
    chartError = "";
    if (cmp && !b.some((x) => a.some((y) => x[0] === y[0]))) {
      cmp = false;
      compareBars = [];
      chartError = "No matching comparison history";
    }
    loaded = coin + "-" + interval + "-" + cmp;
    chartAt = Date.now();
    redraw(changed || force);
  } catch (e) {
    if (id === generation) {
      chartError = "Chart unavailable · retry with refresh";
      bars = [];
      redraw(true);
    }
  }
}
$("compare").onclick = () => {
  cmp = !cmp;
  loadChart(true);
};
$("reset").onclick = () => redraw(true);
$("expand").onclick = () => {
  const full = document.querySelector(".detail").classList.toggle("expanded");
  $("expand").innerHTML = ico(full ? "minimize-2" : "maximize-2");
  $("expand").title = full ? "Restore chart" : "Expand chart";
  $("expand").setAttribute("aria-label", $("expand").title);
};
$("studies").onclick = () => {
  if (cmp) {
    modal(
      "Comparison mode",
      "<p>Remove the benchmark to use price indicators or candle styles.</p>",
    );
    return;
  }
  modal(
    "Chart indicators",
    "<p>Toggle overlays. Averages use completed candles for the selected interval.</p>" +
      Object.entries({
        Volume: "Traded units per candle",
        "EMA 9": "Fast average · cyan",
        "EMA 21": "Slow average · gold",
        "SMA 50": "50-bar average · pink",
        Bands: "20 bars · two standard deviations",
        "RSI 14": "Momentum from 0 to 100 · rolling 14 bars",
        MACD: "12 / 26 EMAs · gold 9-bar signal",
        "1m levels": "Current scanner support and resistance",
      })
        .map(
          ([k, v]) =>
            '<label><input type="checkbox" value="' +
            k +
            '" ' +
            (studies.has(k) ? "checked" : "") +
            ">" +
            k +
            " <small>" +
            v +
            "</small></label>",
        )
        .join("") +
      "<p>" +
      help.chart[1] +
      "</p>",
  );
  $all("#mbody input").forEach(
    (el) =>
      (el.onchange = () => {
        if (el.checked) studies.add(el.value);
        else studies.delete(el.value);
        redraw();
      }),
  );
};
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
            x.why.join(" · ") +
            " · Close vs modeled entry before costs " +
            ["15", "60"]
              .map(
                (k) =>
                  k +
                  "m " +
                  (!(k in (x.moves || {}))
                    ? "pending"
                    : x.moves[k] == null
                      ? "gap"
                      : pct(x.moves[k])),
              )
              .join(" / "),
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
  const rows = live?.rows || [],
    count = (k) => rows.filter((x) => x[k]).length + " / " + rows.length;
  const gaps = rows.filter((x) => x.history);
  const master = j.runs.find((x) => x.stage === "Hourly master");
  $("health").innerHTML =
    '<div class="stats">' +
    tile(
      "Usable history",
      rows.length - gaps.length + " / " + rows.length,
      "61 consecutive closes",
    ) +
    tile("Coinbase", count("secondary"), "Recent USD trades") +
    tile("CoinGecko", count("aggregate"), "Verified asset IDs") +
    tile("Perpetuals", count("perp"), "Fresh funding and interest") +
    "</div>" +
    item("Build", j.build) +
    item(
      "Last hourly handoff",
      master
        ? when(master.slot) +
            " · " +
            (master.missing.length
              ? master.missing.length + " missing stages"
              : "All four stages recorded")
        : "Waiting for :55",
    ) +
    (gaps.length
      ? more(
          "Inspect " + gaps.length + " incomplete histories",
          gaps
            .map(
              (x) =>
                x.symbol +
                " · " +
                x.history.available +
                "/61 stored · last missing minute " +
                when(x.history.missing.at(-1)),
            )
            .join(" | "),
        )
      : "") +
    more(
      "Liquidations observed · up to 100 in the last hour",
      (j.liquidations || [])
        .map(
          (x) =>
            x.contract +
            " " +
            x.side +
            " " +
            x.qty +
            " at " +
            price(x.price) +
            " · " +
            when(x.at),
        )
        .join(" | ") ||
        "No events captured in this session. Check Futures trades below for connectivity.",
    ) +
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
      .map(([k, v]) =>
        item(
          k,
          v.info +
            " · " +
            when(v.at) +
            (v.ms != null ? " · " + v.ms + " ms" : "") +
            (v.failures
              ? " · " +
                v.failures +
                " consecutive failures · last OK " +
                when(v.last_ok)
              : ""),
        ),
      )
      .join("") || "No checks yet";
  headlines();
  cycle();
  if (selected()) decision(selected());
}
function headlines() {
  let q = $("newsSearch").value.toLowerCase();
  $("headlines").innerHTML =
    (journal?.news || [])
      .filter((n) =>
        (n.source + " " + n.title + " " + (n.tags || []).join(" "))
          .toLowerCase()
          .includes(q),
      )
      .map(
        (n) =>
          "<article><small>" +
          esc([n.source, ...(n.tags || [])].join(" · ")) +
          '</small><h2><a rel="noopener noreferrer" target="_blank" href="' +
          esc(n.url) +
          '">' +
          esc(n.title) +
          "</a></h2><small>" +
          (n.published > n.seen ? "Scheduled or future-dated " : "Published ") +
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
        r.depth = null;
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
    if (tab === "market" && Date.now() - chartAt > 50000) loadChart();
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
  if (d.tab) {
    navigate(d.tab);
    scrollTo(0, 0);
  }
  if (d.coin) {
    if ($("modal").open) $("modal").close();
    if (tab !== "market") navigate("market");
    if (coin !== d.coin) $("cost").value = "";
    coin = d.coin;
    detail();
    renderTable();
    loadChart(true);
    if (!document.querySelector(".expanded"))
      document.querySelector(".detail").scrollIntoView({ block: "nearest" });
  }
  if (d.n) {
    interval = +d.n;
    $all("[data-n]").forEach((x) => x.classList.toggle("selected", x === b));
    loadChart(true);
  }
  if (d.style) {
    style = d.style;
    $all("[data-style]").forEach((x) =>
      x.classList.toggle("selected", x === b),
    );
    if (cmp) {
      cmp = false;
      loadChart(true);
    } else redraw();
  }
  if (d.panel) {
    $all("[data-panel]").forEach((x) => {
      $(x.dataset.panel).hidden = x !== b;
      x.classList.toggle("selected", x === b);
    });
  }
  if (d.help) modal(help[d.help][0], "<p>" + esc(help[d.help][1]) + "</p>");
  if (d.stat || d.sector || d.clear) {
    resetList();
    if (d.stat === "leader") {
      let s = $("stats").dataset.leader;
      if (s) {
        coin = s;
        $("cost").value = "";
        detail();
        loadChart(true);
        renderTable();
      }
      return;
    }
    if (d.stat === "books") {
      navigate("system");
      scrollTo(0, 0);
      return;
    }
    if (d.stat === "green") focusList = "Positive";
    if (d.stat === "watch")
      $("filter").value = live.rows.some((x) => x.action === "PAPER BUY NOW")
        ? "PAPER BUY NOW"
        : "WATCH";
    if (d.sector) sector = d.sector;
    renderTable();
    $("markets").scrollTop = 0;
    document.querySelector(".list").scrollIntoView({ block: "nearest" });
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
$("refresh").onclick = () => {
  refresh(true);
  loadChart();
};
document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    findMarket();
  }
  if (
    e.key === "Escape" &&
    !$("modal").open &&
    document.querySelector(".expanded")
  )
    $("expand").click();
});
document.addEventListener("visibilitychange", () => {
  expire();
  if (!document.hidden) refresh(true);
});
refresh(true);
setInterval(() => {
  if (!document.hidden) refresh();
}, 10000);
setInterval(expire, 1000);

async function briefAccess(method="GET"){
 const status=$("shareStatus"), input=$("briefURL")
 if(method!=="GET"&&!confirm(method==="POST"?"Create a read-only report link? Any previous link stops working.":"Revoke report access immediately?"))return
 $("issue").disabled=$("revoke").disabled=true
 $("shareResult").hidden=true; input.value="";status.textContent=""
 try{
  const response=await fetch("/api/brief-access",{method,cache:"no-store",headers:{"X-Atlas-Control":"brief"}})
  if(!response.ok)throw Error()
  const info=await response.json()
  $("linkState").textContent=info.enabled?"Enabled":"Off"
  $("issue").textContent=info.enabled?"Replace report link":"Create report link"
  $("issue").disabled=false;$("revoke").disabled=!info.enabled
  if(info.path){
   const url=new URL(info.path,location.origin)
   const probe=await fetch(url,{cache:"no-store",credentials:"omit",redirect:"error"})
   const data=await probe.json()
   if(!probe.ok||data.schema!=="atlas-brief-1")throw Error()
   input.value=url.href;$("shareResult").hidden=false
   status.textContent="Read without dashboard credentials verified. Market data "+data.market_status+" · Hourly cycle "+data.master_status+"."
  }
  if(method==="DELETE")status.textContent="Access revoked."
 }catch{
  $("linkState").textContent="Unverified"
  status.textContent="Could not verify access. Check your dashboard login and refresh this page."
 }
}
$("issue").onclick=()=>briefAccess("POST")
$("revoke").onclick=()=>briefAccess("DELETE")
$("copyBrief").onclick=async()=>{
 const link=$("briefURL")
 try{await navigator.clipboard.writeText(link.value);$("shareStatus").textContent="Copied. Keep this read-only link private."}
 catch{link.select();$("shareStatus").textContent="Address selected. Copy it with Ctrl+C or your device’s copy command."}
}
briefAccess()
