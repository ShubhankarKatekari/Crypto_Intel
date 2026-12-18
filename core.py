"""Atlas 4.0. Pure functions shared by live screening and historical replay."""

from statistics import median, mean
from math import isfinite, ceil, floor
import os

CORE = "ENA SYRUP XMR POPCAT PEPE AAVE TRX RUNE USELESS BTC FWOG ONDO BCH XLM WLFI AVAX SOL BERA HYPE DOGE CAKE ASTER SHIB ETHFI XRP CRO BNB PENGU SPX ADA SUI MOODENG ETH WLD ZEC DOT BONK VIRTUAL TURBO TRUMP UNI LINK TAO STX LTC GRT NEAR MNT ETC ARB TON DASH KAS FARTCOIN KAITO FET ALGO".split()
GROUPS = {
    "AI": "TAO FET KAITO VIRTUAL",
    "DeFi": "ENA SYRUP AAVE RUNE CAKE ETHFI UNI HYPE ASTER",
    "Memes": "POPCAT PEPE USELESS FWOG DOGE SHIB PENGU SPX MOODENG BONK TURBO TRUMP FARTCOIN",
    "Payments": "XRP XLM ALGO BCH LTC",
    "Privacy": "XMR ZEC DASH",
    "Networks": "SOL ADA SUI KAS TRX DOT AVAX NEAR BERA TON ETC",
    "Scaling": "ARB MNT STX",
    "Infrastructure": "LINK GRT WLD",
    "Exchange": "BNB CRO",
    "RWA": "ONDO WLFI",
    "Benchmarks": "BTC ETH",
}
SECTOR = {k: g for g, keys in GROUPS.items() for k in keys.split()}
WEIGHTS = {
    "Momentum": 15,
    "Volume": 15,
    "Relative strength": 15,
    "Fundamentals": 15,
    "Entry structure": 10,
    "Market context": 10,
    "Net reward / risk": 10,
    "Liquidity": 5,
    "Derivatives": 5,
}


def number(key, default, lo, hi):
    v = float(os.getenv(key, default))
    if not lo <= v <= hi:
        raise ValueError(key + " out of range")
    return v


FEE = number("TAKER_FEE", 0.004, 0, 0.03)
SLIP = number("SLIPPAGE_BPS", 5, 0, 100) / 10000
SIZE = number("PAPER_USD", 100, 5, 100000)
GOAL = number("TARGET_NET_PCT", 3, 0.25, 15)
RR = number("MIN_RR", 1.5, 0.5, 10)
HORIZON = int(number("HORIZON_MIN", 360, 15, 1440))


def net(entry, exit, fee=FEE, slip=SLIP):
    return 100 * (exit * (1 - fee) * (1 - slip) / (entry * (1 + fee) * (1 + slip)) - 1)


def target(entry, goal=GOAL, fee=FEE, slip=SLIP):
    return entry * (1 + goal / 100) * (1 + fee) * (1 + slip) / ((1 - fee) * (1 - slip))


def change(a, b):
    return 100 * (a / b - 1)


def contiguous(bars, end):
    # bars are (start, open, high, low, close, volume). end is exclusive UTC.
    n = 0
    for b in reversed(bars):
        if b[0] != end - 60 * (n + 1):
            break
        n += 1
    return bars[-n:] if n else []


def good(b):
    return (
        len(b) == 6
        and b[0] % 60 == 0
        and all(isfinite(x) for x in b)
        and 0 < b[3] <= min(b[1], b[4]) <= max(b[1], b[4]) <= b[2]
        and b[5] >= 0
    )


def describe(b):
    if len(b) < 61:
        return {}
    c = b[-1][4]
    prior = b[-61:-1]
    base = median(x[5] * x[4] for x in prior[-20:])
    lo = min(x[3] for x in prior)
    hi = max(x[2] for x in prior)
    # Require separation by a recovery. Adjacent bars at one low count once.
    hits = 0
    armed = True
    for x in prior:
        if armed and x[3] <= lo * 1.003:
            hits += 1
            armed = False
        elif not armed and x[4] >= lo * 1.009:
            armed = True
    dif = [x[4] - y[4] for x, y in zip(b[-14:], b[-15:-1])]
    movement = sum(abs(x) for x in dif)
    atr = mean(
        max(x[2] - x[3], abs(x[2] - y[4]), abs(x[3] - y[4]))
        for x, y in zip(b[-14:], b[-15:-1])
    )
    return dict(
        end=b[-1][0] + 60,
        close=c,
        r1=change(c, b[-2][4]),
        r5=change(c, b[-6][4]),
        r15=change(c, b[-16][4]),
        r60=change(c, b[-61][4]),
        r240=change(c, b[-241][4]) if len(b) > 240 else None,
        vol=c * b[-1][5] / base if base else None,
        turn=c * b[-1][5],
        support=lo,
        resistance=hi,
        touches=hits,
        atr=atr,
        rsi=100 * sum(max(0, x) for x in dif) / movement if movement else 50,
        low5=min(x[3] for x in b[-5:]),
        high20=max(x[2] for x in prior[-20:]),
    )


def setup(f, btc, eth):
    if not f:
        return "Warming", [], ["Need 61 consecutive closed minutes"]
    why = []
    blocks = []
    aligned = all(x and x["end"] == f["end"] for x in [btc, eth])
    relative = f["r15"] - max(btc["r15"], eth["r15"]) if aligned else None
    if not aligned:
        blocks.append("BTC or ETH minute history incomplete")
    elif btc["r15"] <= -1.5:
        blocks.append("BTC fell at least 1.5% in 15 minutes")
    if f["r15"] >= 4 or f["r5"] >= 3:
        return (
            "Extended",
            ["Fast move already occurred"],
            blocks + ["Reassess after momentum cools"],
        )
    v = f["vol"] or 0
    if v >= 1.3:
        why.append("Volume %.2f× its recent median" % v)
    if relative is not None and relative > 0.25:
        why.append("Ahead of both BTC and ETH")
    if f["turn"] < 250:
        blocks.append("Last minute traded below $250")
    if f["r1"] <= 0 or f["r5"] <= 0:
        blocks.append("Waiting for positive 1m and 5m closes")
    if (
        f["touches"] >= 2
        and f["close"] <= f["support"] * 1.015
        and f["resistance"] >= f["close"] * 1.02
    ):
        name = "Range rebound"
        why.append("Repeated support with a recovery between tests")
        if v < 1.2:
            blocks.append("Need at least 1.2× recent volume")
    elif f["close"] > f["high20"] and f["r5"] >= 0.35:
        name = "Breakout"
        why.append("Closed above the prior 20-minute high")
        if v < 1.8:
            blocks.append("Need 1.8× volume for breakout")
    elif f["r5"] >= 0.45 and relative is not None and relative >= 0.25:
        name = "Acceleration"
        why.append("Five-minute momentum with relative strength")
        if v < 1.5:
            blocks.append("Need 1.5× volume for acceleration")
    else:
        name = "Scanning"
        blocks.append("No range recovery, breakout or acceleration yet")
    return name, why, blocks


def sweep(levels, amount, buy):
    # buy spends quote currency, sell supplies base units
    value = qty = 0.0
    for p, q in levels:
        if not all(isfinite(x) and x > 0 for x in (p, q)):
            return None
        units = min(q, amount / p if buy else amount)
        value += p * units
        qty += units
        amount -= units * p if buy else units
        if amount <= 1e-9:
            return value / qty
    return None


def plan(f, kind, entry, tick=0):
    raw_stop = (f["support"] if kind == "Range rebound" else f["low5"]) - max(
        0.15 * f["atr"], entry * 0.0008
    )
    stop = floor(raw_stop / tick) * tick if tick else raw_stop
    goal = target(entry)
    goal = ceil(goal / tick) * tick if tick else goal
    loss = -net(entry, stop)
    gain = net(entry, goal)
    rr = gain / loss if loss > 0 else 0
    blocked = []
    if not 0 < stop < entry:
        blocked.append("Invalid stop level")
    if rr < RR:
        blocked.append("After-cost reward/risk below %.2f" % RR)
    if kind == "Range rebound" and goal > f["resistance"]:
        blocked.append("Range ceiling below after-cost target")
    if kind != "Range rebound" and f["resistance"] > entry and goal > f["resistance"]:
        blocked.append("Overhead resistance below target")
    return (
        dict(entry=entry, stop=stop, target=goal, gain=gain, loss=loss, rr=rr),
        blocked,
    )


def evaluate(symbol, f, btc, eth, book, now, pair, secondary=None):
    kind, why, blocks = setup(f, btc, eth)
    row = dict(
        symbol=symbol,
        sector=SECTOR.get(symbol, "Other"),
        kind=kind,
        f=f,
        why=why,
        blocks=blocks,
        plan=None,
        book=None,
    )
    if (
        not pair
        or pair.get("status") != "online"
        or not 0 <= now - pair.get("seen", 0) < 3600
    ):
        blocks.append("US listing or exchange status unconfirmed")
    if f and not 0 <= now - f["end"] < 85:
        blocks.append("Closed candles are stale")
    if not book or not 0 <= now - book["at"] <= 25 or book["bid"] >= book["ask"]:
        blocks.append("Fresh two-sided depth required")
    else:
        spread = 10000 * (book["ask"] / book["bid"] - 1)
        row["book"] = dict(
            at=book["at"],
            bid=book["bid"],
            ask=book["ask"],
            spread=spread,
            source=book["source"],
        )
        if spread > 20:
            blocks.append("Spread exceeds 0.20%")
        entry = sweep(book["asks"], SIZE / ((1 + FEE) * (1 + SLIP)), True)
        if not entry:
            blocks.append("Insufficient ask depth")
        elif f and kind not in ["Scanning", "Extended", "Warming"]:
            qty = SIZE / (entry * (1 + FEE) * (1 + SLIP))
            if pair and (
                qty < float(pair.get("ordermin") or 0)
                or qty * entry < float(pair.get("costmin") or 0)
            ):
                blocks.append("Below exchange order minimum")
            bid = sweep(book["bids"], qty, False)
            if not bid or bid < book["bid"] * 0.998:
                blocks.append("Insufficient exit depth")
            if abs(change(entry, f["close"])) > 1:
                blocks.append("Price moved over 1% since close")
            if (
                secondary
                and 0 <= now - secondary[0] < 60
                and abs(change(entry, secondary[1])) > 2
            ):
                blocks.append("Cross-exchange divergence over 2%")
            row["plan"], block = plan(
                f, kind, entry, float((pair or {}).get("tick_size") or 0)
            )
            blocks.extend(block)
            if row["plan"]["stop"] >= book["bid"]:
                blocks.append("Stop already crossed")
            row["plan"]["qty"] = qty
    row["action"] = (
        "PAPER BUY NOW"
        if row["plan"] and not blocks
        else (
            "DATA GAP"
            if not f or not 0 <= now - f["end"] < 85
            else (
                "AVOID CHASING"
                if kind == "Extended"
                else "WATCH" if kind != "Scanning" else "NO SETUP"
            )
        )
    )
    # No invented points for missing fundamentals, macro or derivatives.
    factors = dict.fromkeys(WEIGHTS)
    if f:
        factors["Momentum"] = sum(f[k] > 0 for k in ["r1", "r5", "r15"]) * 5
        factors["Volume"] = min(15, f["vol"] * 7.5) if f["vol"] is not None else None
        if (
            btc
            and eth
            and symbol not in ("BTC", "ETH")
            and btc["end"] == eth["end"] == f["end"]
        ):
            factors["Relative strength"] = (
                sum(f["r15"] > x["r15"] for x in (btc, eth)) * 7.5
            )
        factors["Entry structure"] = (
            10 if kind in ("Range rebound", "Breakout", "Acceleration") else 0
        )
    if row["plan"]:
        factors["Net reward / risk"] = min(10, 10 * row["plan"]["rr"] / RR)
    if row["book"]:
        factors["Liquidity"] = 5 if row["book"]["spread"] <= 20 else 0
    row["points"] = round(sum(x for x in factors.values() if x != None), 1)
    row["assessed"] = sum(WEIGHTS[k] for k, x in factors.items() if x != None)
    row["factors"] = factors
    return row


def rank(r):
    return (
        ["PAPER BUY NOW", "WATCH", "AVOID CHASING", "NO SETUP", "DATA GAP"].index(
            r["action"]
        ),
        len(r["blocks"]),
        -r["points"],
        r["symbol"],
    )
