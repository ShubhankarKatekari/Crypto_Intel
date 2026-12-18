import unittest, tempfile, json
from pathlib import Path
from evidence import enrich, markets, contracts, tags
from core import WEIGHTS
from test_atlas import Ledger, bars, T, row, STAGES
from feeds import Feeds


class Coverage(unittest.TestCase):
    def test_all_weights(self):
        r = dict(
            symbol="ALGO",
            factors={
                **WEIGHTS,
                "Derivatives": None,
                "Fundamentals": None,
                "Market context": None,
            },
            aggregate=dict(at=T, cap=1e9, volume=1e8, fdv=1e9),
        )
        fs = {k: dict(end=T, r60=1) for k in ["BTC", "ETH"]}
        enrich(r, fs, {"ALGO": dict(at=T, funding=0.00005)}, T)
        self.assertEqual((r["points"], r["assessed"]), (100, 100))

    def test_expired(self):
        r = dict(
            symbol="ALGO", factors=dict.fromkeys(WEIGHTS), aggregate=dict(at=T - 1800)
        )
        enrich(r, {}, dict(ALGO=dict(at=T - 120)), T)
        self.assertEqual(r["assessed"], 0)

    def test_identity(self):
        x = dict(
            id="bitcoin",
            symbol="btc",
            market_cap=1,
            total_volume=1,
            fully_diluted_valuation=1,
            last_updated="1970-01-01T00:00:00Z",
        )
        self.assertIn("BTC", markets([x], 1))
        self.assertFalse(markets([dict(x, id="fake")], 1))
        self.assertFalse(markets([x], 1800))

    def test_perp(self):
        d = dict(
            serverTime="1970-01-01T00:00:00Z",
            tickers=[dict(symbol="PF_XBTUSD", relativeFundingRate=0, openInterest=1)],
        )
        self.assertIn("BTC", contracts(d, 1))
        with self.assertRaises(ValueError):
            contracts(d, 121)

    def test_gap_repair(self):
        db = Ledger(":memory:")
        db.put("BTC", bars()[:-1], "ws")
        self.assertEqual(db.gap_info("BTC", T)["available"], 60)
        self.assertEqual(db.bars("BTC", T), [])
        db.put("BTC", bars()[-1:], "rest")
        self.assertEqual(len(db.bars("BTC", T)), 61)
        self.assertEqual(db.gap_info("BTC", T + 60)["previous"]["end"], T)
        self.assertEqual(db.bars("BTC", T + 60), [])
        db.db.close()

    def test_restart_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            for m in STAGES:
                db = Ledger(Path(tmp) / "atlas.db")
                t = T + m * 60 + 10
                run = db.run([row(t)], t)
                db.db.close()
            self.assertFalse(run["gap"])
            self.assertEqual(len(run["quarters"]), 4)
            self.assertEqual(run["missing"], [])

    def test_pulse(self):
        db = Ledger(":memory:")
        r = row()
        r.update(action="PAPER BUY NOW", plan=dict(entry=100))
        db.pulse([r], T + 10)
        self.assertFalse(db.outcomes(T + 120)[0]["moves"])
        db.put(r["symbol"], bars(T + 960, 61), "rest")
        self.assertIsNotNone(db.outcomes(T + 970)[0]["moves"]["15"])
        self.assertIsNone(db.outcomes(T + 3800)[0]["moves"]["60"])
        db.db.close()

    def test_feed_recovery(self):
        f = Feeds(None, None)
        for _ in range(2):
            f.report("BLS", "HTTP 403")
        self.assertEqual(f.health["BLS"]["failures"], 2)
        f.report("BLS")
        self.assertEqual(f.health["BLS"]["failures"], 0)

    def test_news(self):
        self.assertEqual(
            tags(dict(title="Bitcoin exploit", source="CoinDesk")), ["BTC", "Security"]
        )
