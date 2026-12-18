import json, sqlite3, time, statistics
from core import *


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


STAGES = {
    0: "Discovery",
    15: "Momentum",
    30: "Confirmation",
    45: "Execution",
    55: "Hourly master",
}


class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
  PRAGMA journal_mode=WAL;
  PRAGMA busy_timeout=4000;
  CREATE TABLE IF NOT EXISTS bars(s TEXT,t INTEGER,o REAL,h REAL,l REAL,c REAL,v REAL,src TEXT,PRIMARY KEY(s,t)) WITHOUT ROWID;
  CREATE TABLE IF NOT EXISTS news(url TEXT PRIMARY KEY,source TEXT,title TEXT,published REAL,seen REAL);
  CREATE TABLE IF NOT EXISTS runs(t INTEGER PRIMARY KEY,data TEXT);
  CREATE TABLE IF NOT EXISTS paper(t INTEGER PRIMARY KEY,data TEXT);
  CREATE TABLE IF NOT EXISTS signals(s TEXT,t INTEGER,action TEXT,price REAL,PRIMARY KEY(s,t));
  CREATE TABLE IF NOT EXISTS pulses(s TEXT,t INTEGER,until_t INTEGER,details TEXT,PRIMARY KEY(s,t));
  CREATE TABLE IF NOT EXISTS research(s TEXT,t INTEGER,move REAL,early TEXT,PRIMARY KEY(s,t));
  """)

    def put(self, s, rows, source):
        with self.db:
            self.db.executemany(
                "INSERT INTO bars VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(s,t) DO UPDATE SET o=excluded.o,h=excluded.h,l=excluded.l,c=excluded.c,v=excluded.v,src=excluded.src WHERE bars.src!='rest' OR excluded.src='rest'",
                [(s, *b, source) for b in rows if good(b)],
            )

    def bars(self, s, end, n=301):
        rows = self.db.execute(
            "SELECT t,o,h,l,c,v FROM bars WHERE s=? AND t<? ORDER BY t DESC LIMIT ?",
            (s, end, n),
        ).fetchall()
        return contiguous([tuple(b) for b in reversed(rows)], end)

    def gap_info(self, s, end):
        rows = self.db.execute(
            "SELECT t,c FROM bars WHERE s=? AND t>=? AND t<? ORDER BY t DESC",
            (s, end - 180 * 60, end),
        ).fetchall()
        have = {x[0] for x in rows if x[0] >= end - 61 * 60}
        previous = None
        for i in range(len(rows) - 60):
            if rows[i][0] - rows[i + 60][0] == 3600:
                previous = dict(
                    end=rows[i][0] + 60, r60=change(rows[i][1], rows[i + 60][1])
                )
                break
        return dict(
            available=len(have),
            previous=previous,
            missing=[t for t in range(end - 3660, end, 60) if t not in have],
        )

    def outcomes(self, now):
        rows = self.pulses(now - 86400, now)
        for x in rows:
            x["moves"] = {}
            for minutes in (15, 60):
                end = (x["first"] // 60 + minutes + 1) * 60
                if end + 5 > now:
                    continue
                bars = self.bars(x["symbol"], end, minutes)
                x["moves"][str(minutes)] = (
                    change(bars[-1][4], x["plan"]["entry"])
                    if len(bars) == minutes
                    else None
                )
        return rows

    def news(self, items):
        with self.db:
            self.db.executemany(
                "INSERT INTO news VALUES(?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET title=excluded.title,published=excluded.published,seen=excluded.seen WHERE excluded.published>coalesce(news.published,0)",
                items,
            )

    def headlines(self):
        return [
            dict(x)
            for x in self.db.execute(
                "SELECT * FROM news ORDER BY coalesce(published,seen) DESC LIMIT 50"
            )
        ]

    def history(self, n=12):
        return [
            json.loads(x[0])
            for x in self.db.execute(
                "SELECT data FROM runs ORDER BY t DESC LIMIT ?", (n,)
            )
        ]

    def trades(self, n=200):
        return [
            json.loads(x[0])
            for x in self.db.execute(
                "SELECT data FROM paper ORDER BY t DESC LIMIT ?", (n,)
            )
        ]

    def pulse(self, rows, now):
        # A short-lived candidate between clock boundaries is preserved independently.
        with self.db:
            for r in rows:
                if r["action"] != "PAPER BUY NOW":
                    continue
                s = r["symbol"]
                t = int(now)
                prev = self.db.execute(
                    "SELECT t,until_t FROM pulses WHERE s=? ORDER BY t DESC LIMIT 1",
                    (s,),
                ).fetchone()
                if prev and t - prev["until_t"] <= 18:
                    self.db.execute(
                        "UPDATE pulses SET until_t=? WHERE t=? AND s=?",
                        (t, prev["t"], s),
                    )
                else:
                    details = {
                        k: r[k]
                        for k in ["kind", "plan", "why", "book", "points", "assessed"]
                    }
                    self.db.execute(
                        "INSERT OR IGNORE INTO pulses VALUES(?,?,?,?)",
                        (s, t, t, encode(details)),
                    )

    def pulses(self, start, end):
        return [
            dict(
                symbol=x["s"],
                first=x["t"],
                last=x["until_t"],
                **json.loads(x["details"]),
            )
            for x in self.db.execute(
                "SELECT * FROM pulses WHERE until_t>=? AND t<=? ORDER BY until_t DESC LIMIT 100",
                (start, end),
            )
        ]

    def observe(self, rows, now):
        with self.db:
            for r in rows:
                f = r["f"]
                if not f or now - f["end"] > 85:
                    continue
                s = r["symbol"]
                self.db.execute(
                    "INSERT OR IGNORE INTO signals VALUES(?,?,?,?)",
                    (s, int(now), r["action"], f["close"]),
                )
                if f["r60"] < 3:
                    continue
                if self.db.execute(
                    "SELECT 1 FROM research WHERE s=? AND t>?", (s, now - 3600)
                ).fetchone():
                    continue
                signals = self.db.execute(
                    "SELECT t,action FROM signals WHERE s=? AND t BETWEEN ? AND ? ORDER BY t",
                    (s, now - 3600, now - 1800),
                ).fetchall()
                label = (
                    "No coverage"
                    if len(signals) < 20
                    else (
                        "Paper candidate"
                        if any(x[1] == "PAPER BUY NOW" for x in signals)
                        else (
                            "Watch only"
                            if any(x[1] == "WATCH" for x in signals)
                            else "Missed"
                        )
                    )
                )
                self.db.execute(
                    "INSERT OR IGNORE INTO research VALUES(?,?,?,?)",
                    (s, int(now), f["r60"], label),
                )

    def review(self, now):
        # Matched clock-time close returns, no simulated fills. Gaps stay visible.
        out = []
        for horizon in (1, 4, 12, 24, 48):
            buckets = {}
            records = self.db.execute(
                "SELECT t,data FROM runs WHERE t<=? AND t>=? AND t%3600=3300 ORDER BY t DESC LIMIT 96",
                (now - horizon * 3600 - 90, now - horizon * 3600 - 96 * 3600),
            ).fetchall()
            for rec in records:
                report = json.loads(rec["data"])
                for s, x in report["coins"].items():
                    if not x["end"] or not x["price"]:
                        continue
                    key = x["action"]
                    z = buckets.setdefault(
                        key, {"n": 0, "missing": 0, "sum": 0, "up": 0, "moves": 0}
                    )
                    bar = self.db.execute(
                        "SELECT c FROM bars WHERE s=? AND t=?",
                        (s, x["end"] + horizon * 3600 - 60),
                    ).fetchone()
                    if not bar:
                        z["missing"] += 1
                        continue
                    move = change(bar["c"], x["price"])
                    z["n"] += 1
                    z["sum"] += move
                    z["up"] += move > 0
                    z["moves"] += move >= 3
            for action, z in buckets.items():
                out.append(
                    dict(
                        hours=horizon,
                        action=action,
                        n=z["n"],
                        missing=z["missing"],
                        mean=z["sum"] / z["n"] if z["n"] else None,
                        up=z["up"],
                        moves=z["moves"],
                    )
                )
        return out

    def audit(self):
        return [
            dict(x)
            for x in self.db.execute("SELECT * FROM research ORDER BY t DESC LIMIT 60")
        ]

    def prune(self, now):
        with self.db:
            for table, field, days in [
                ("bars", "t", 60),
                ("signals", "t", 14),
                ("pulses", "t", 90),
                ("runs", "t", 90),
                ("news", "seen", 90),
            ]:
                self.db.execute(
                    f"DELETE FROM {table} WHERE {field}<?", (now - days * 86400,)
                )

    def run(self, rows, now):
        hour = int(now // 3600) * 3600
        m = max(k for k in STAGES if k * 60 <= now - hour)
        t = hour + m * 60
        if (
            now - t > 55
            or self.db.execute("SELECT 1 FROM runs WHERE t=?", (t,)).fetchone()
        ):
            return
        old = self.history(6)
        prev = old[0] if old else {}
        expected = t - {0: 300, 55: 600}.get(m, 900)
        within = [r for r in old if hour <= r["slot"] < t]
        missing = sorted(
            set(hour + i * 60 for i in STAGES if i < m) - {r["slot"] for r in within}
        )
        compact = {}
        changes = []
        candidates = []
        for row in rows:
            s = row["symbol"]
            f = row["f"]
            a = row["action"]
            p = prev.get("coins", {}).get(s, {})
            x = dict(
                action=a,
                price=f.get("close"),
                pattern=row["kind"],
                points=row["points"],
                assessed=row.get("assessed"),
                factors=row.get("factors"),
                blocks=row["blocks"],
                plan=row["plan"],
                reasons=row["why"],
                end=f.get("end"),
                book=row["book"],
            )
            if p.get("action") != a and p:
                changes.append([s, p["action"], a])
            if p.get("price") and x["price"]:
                x["change"] = change(x["price"], p["price"])
            x["observations"] = sum(
                w["coins"].get(s, {}).get("action") in ["PAPER BUY NOW", "WATCH"]
                for w in within
            )
            if (
                a == "PAPER BUY NOW"
                and row.get("book")
                and 0 <= now - row["book"]["at"] <= 25
                and f
                and 0 <= now - f["end"] < 85
            ):
                candidates.append(s)
            compact[s] = x
        candidates.sort(
            key=lambda s: (-compact[s]["observations"], -compact[s]["plan"]["rr"])
        )
        focus = [
            s for s, x in compact.items() if x["action"] in ("WATCH", "PAPER BUY NOW")
        ]
        if m == 0:
            summary = f"{len(focus)} developing setups across {len(rows)} markets"
        elif m == 15:
            summary = "Leading since previous run · " + (
                ", ".join(
                    sorted(
                        [s for s in focus if compact[s].get("change", 0) > 0],
                        key=lambda s: -compact[s]["change"],
                    )[:5]
                )
                or "none"
            )
        elif m == 30:
            summary = "Seen again · " + (
                ", ".join(s for s in focus if compact[s]["observations"]) or "none"
            )
        elif m == 45:
            summary = f"{len(candidates)} pass depth and cost checks, {len(focus)-len(candidates)} still blocked"
        else:
            summary = (
                f"{len(within)}/4 quarter reports · {len(candidates)} qualifying now · "
                + (", ".join(candidates[:3]) or "no entry")
            )
        interim = self.pulses(t - 3600, now) if m == 55 else self.pulses(expected, now)
        faded = sorted(set(x["symbol"] for x in interim) - set(candidates))
        report = dict(
            interim=interim,
            faded=faded,
            slot=t,
            observed=now,
            stage=STAGES[m],
            prior=prev.get("slot"),
            gap=prev.get("slot") != expected,
            missing=missing,
            coins=compact,
            changes=changes,
            candidates=candidates,
            summary=summary,
            quarters=[
                dict(slot=r["slot"], stage=r["stage"], summary=r["summary"])
                for r in reversed(within)
            ],
            decision=(
                "PAPER BUY NOW"
                if candidates
                else (
                    "INSUFFICIENT DATA"
                    if not any(r["book"] and r["f"] for r in rows)
                    else "NO ENTRY"
                )
            ),
        )
        with self.db:
            self.db.execute("INSERT INTO runs VALUES(?,?)", (t, encode(report)))
            last = self.trades(1)
            if m == 55 and candidates and not (last and last[0]["status"] == "OPEN"):
                s = candidates[0]
                trade = dict(
                    slot=t,
                    symbol=s,
                    opened=now,
                    last=now,
                    expires=now + HORIZON * 60,
                    status="OPEN",
                    gap=False,
                    **compact[s]["plan"],
                    fee=FEE,
                    slip=SLIP,
                    size=SIZE,
                )
                self.db.execute("INSERT INTO paper VALUES(?,?)", (t, encode(trade)))
        return report

    def mark(self, books, now):
        recent = self.trades(1)
        if not recent or recent[0]["status"] != "OPEN":
            return
        p = recent[0]
        b = books.get(p["symbol"])
        if now - p["last"] > 60:
            p["gap"] = True
        if b and 0 <= now - b["at"] <= 25 and b["at"] > p["last"]:
            bid = sweep(b["bids"], p["qty"], False)
            if bid:
                p.update(last=b["at"], bid=bid)
                if bid <= p["stop"] or bid >= p["target"] or now >= p["expires"]:
                    reason = (
                        "TIMEOUT"
                        if now >= p["expires"]
                        else "STOP" if bid <= p["stop"] else "TARGET"
                    )
                    price = min(p["target"], bid) if reason == "TARGET" else bid
                    p.update(
                        status=reason,
                        closed=now,
                        exit=price,
                        net=net(p["entry"], price, p["fee"], p["slip"]),
                    )
        if now > p["expires"] + 25 and p["status"] == "OPEN":
            p.update(status="UNOBSERVED", gap=True, closed=now)
        with self.db:
            self.db.execute("UPDATE paper SET data=? WHERE t=?", (encode(p), p["slot"]))
