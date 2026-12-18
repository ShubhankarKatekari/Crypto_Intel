"""Offline chronological replay. Run with a directory of Kraken minute CSVs or Atlas DB."""

import argparse, csv, sqlite3, datetime, json
from collections import Counter
from pathlib import Path
from core import *


def load(path):
    data = {}
    if path.is_file():
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        for s, *bar in db.execute("SELECT s,t,o,h,l,c,v FROM bars ORDER BY s,t"):
            data.setdefault(s, []).append(tuple(bar))
        db.close()
    else:
        for f in path.glob("*.csv"):
            s = (
                f.stem.split("_")[0]
                .removesuffix("USD")
                .replace("XBT", "BTC")
                .replace("XDG", "DOGE")
            )
            if "_" in f.stem and f.stem.split("_")[-1] != "1":
                continue
            rows = {}
            with f.open(encoding="utf-8-sig") as stream:
                for x in csv.reader(stream):
                    if not x or x[0].lower() in ("timestamp", "time", "start"):
                        continue
                    b = (int(x[0]), *map(float, x[1:6]))
                    if not good(b) or b[0] in rows and rows[b[0]] != b:
                        raise ValueError("Invalid or duplicate candle: " + str(f))
                    rows[b[0]] = b
            data[s] = [rows[k] for k in sorted(rows)]
    return data


def outcome(p, bars):
    for b in bars:
        if b[3] <= p["stop"]:
            return "stop", min(b[1], p["stop"]), b[0] + 60
        if b[2] >= p["target"]:
            return "target", p["target"], b[0] + 60
    return "timeout", bars[-1][4], bars[-1][0] + 60


def stats(samples):
    picked = []
    next_at = 0
    for x in sorted(samples, key=lambda x: (x["at"], -x["rr"], x["symbol"])):
        if x["at"] >= next_at:
            picked.append(x)
            next_at = x["exit_at"]
    vals = [x["net"] for x in picked]
    win = [v for v in vals if v > 0]
    loss = [v for v in vals if v < 0]
    capital = peak = 2000
    draw = 0
    for v in vals:
        capital += SIZE * v / 100
        peak = max(peak, capital)
        draw = max(draw, (peak - capital) / peak * 100)
    return dict(
        qualified_windows=len(samples),
        nonoverlap=len(vals),
        wins=len(win),
        win_rate_pct=100 * len(win) / len(vals) if vals else None,
        mean_net_pct=mean(vals) if vals else None,
        net_usd=round(capital - 2000, 4),
        max_drawdown_pct=draw if vals else None,
        profit_factor=sum(win) / -sum(loss) if loss else None,
        exits=dict(Counter(x["exit"] for x in picked)),
    )


def replay(data, horizon, ml=False):
    if not all(data.get(x) for x in ["BTC", "ETH"]):
        raise ValueError("BTC and ETH data required")
    if not 1 <= horizon <= 1440:
        raise ValueError("Invalid horizon")
    bench = {}
    for s in ("BTC", "ETH"):
        a = data[s]
        bench[s] = {
            b[0] + 60: {"end": b[0] + 60, "r15": change(b[4], a[i - 15][4])}
            for i, b in enumerate(a)
            if i >= 15 and b[0] - a[i - 15][0] == 900
        }
    sample = []
    counts = Counter()
    rejections = Counter()
    features = []
    start = min(a[0][0] for a in data.values() if a)
    end = max(a[-1][0] + 60 for a in data.values() if a)
    split = start + int((end - start) * 0.7 / 60) * 60
    for s, b in data.items():
        if s in ("BTC", "ETH"):
            continue
        for i in range(60, len(b) - horizon):
            counts["windows"] += 1
            t = b[i][0] + 60
            if b[i + horizon][0] - b[i - 60][0] != (60 + horizon) * 60:
                counts["gaps"] += 1
                continue
            btc, eth = [bench[x].get(t) for x in ["BTC", "ETH"]]
            if not btc or not eth:
                counts["benchmark_gaps"] += 1
                continue
            f = describe(b[i - 60 : i + 1])
            kind, why, blocked = setup(f, btc, eth)
            if kind not in ("Scanning", "Extended"):
                counts["patterns"] += 1
            if blocked:
                rejections.update(blocked)
                continue
            counts["technical_pass"] += 1
            # Additional 10 bps simulated impact on both legs beyond live slippage.
            entry = b[i + 1][1] * 1.001
            p, blocks = plan(f, kind, entry)
            if blocks:
                rejections.update(blocks)
                continue
            exit_type, price, x = outcome(p, b[i + 1 : i + 1 + horizon])
            v = net(entry, price * 0.999)
            r = dict(
                at=t, exit_at=x, symbol=s, kind=kind, rr=p["rr"], net=v, exit=exit_type
            )
            sample.append(r)
            features.append(
                (
                    [
                        f[k] or 0
                        for k in ["r1", "r5", "r15", "r60", "rsi", "vol", "touches"]
                    ]
                    + [btc["r15"], eth["r15"]],
                    int(v > 0),
                    t,
                )
            )
    report = dict(
        utc_start=datetime.datetime.fromtimestamp(
            start, datetime.timezone.utc
        ).isoformat(),
        utc_end=datetime.datetime.fromtimestamp(end, datetime.timezone.utc).isoformat(),
        assets=sorted(data),
        bars=sum(map(len, data.values())),
        horizon_min=horizon,
        fee_each=FEE,
        buffer_each=SLIP,
        extra_impact_each=0.001,
        notional=SIZE,
        target_net_pct=GOAL,
        min_rr=RR,
        counts=dict(counts),
        rejections=dict(rejections),
        overall=stats(sample),
        development=stats([r for r in sample if r["at"] + horizon * 60 <= split]),
        holdout=stats([r for r in sample if r["at"] >= split]),
        note="Minute-entry opportunity proxy. Excludes order books, live timing and master ranking. Fixed paper notional, $2000 simulated start. Same-bar stop first. Gaps excluded. No fitted thresholds.",
    )
    report["quarter_hour_proxy"] = stats([r for r in sample if r["at"] // 60 % 15 == 0])
    report["hourly_proxy"] = stats([r for r in sample if r["at"] // 60 % 60 == 55])
    if ml:
        train = [r for r in features if r[2] + horizon * 60 <= split]
        test = [r for r in features if r[2] >= split]
        if len(train) < 200 or len(test) < 50 or len(set(y for _, y, _ in train)) < 2:
            report["ml"] = "Insufficient independent time coverage or class diversity"
        else:
            from sklearn.ensemble import HistGradientBoostingClassifier
            from sklearn.metrics import brier_score_loss

            model = HistGradientBoostingClassifier(
                max_iter=60, max_leaf_nodes=7, random_state=4, early_stopping=False
            )
            model.fit([x for x, y, t in train], [y for x, y, t in train])
            probs = model.predict_proba([x for x, y, t in test])[:, 1]
            actual = [y for x, y, t in test]
            report["ml"] = dict(
                test_windows=len(test),
                brier=brier_score_loss(actual, probs),
                constant_baseline=brier_score_loss(
                    actual, [mean(y for x, y, t in train)] * len(test)
                ),
                scope="Offline only. Overlapping labels and changing market regimes limit interpretation.",
            )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--horizon", type=int, default=HORIZON)
    parser.add_argument("--ml", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            replay(load(args.source), args.horizon, args.ml), indent=2, allow_nan=False
        )
    )
