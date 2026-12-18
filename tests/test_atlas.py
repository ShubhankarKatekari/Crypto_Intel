import unittest, tempfile, os, sys, time, base64, copy
from pathlib import Path
from decimal import Decimal as D
from aiohttp.test_utils import TestServer, TestClient
from core import *
from ledger import Ledger, STAGES
from feeds import crc, update_book, parse_rest, public_book, articles
from app import application
from replay import outcome, stats, replay

T = 360000


def bars(end=T, n=61):
    # Simulate two distinct tests with recovery, adequate ceiling and positive close.
    a = []
    for i in range(n):
        p = 100.2 if i in [4, 28] else 101.4 if i < n - 7 else 100.25
        if i == n - 1:
            p = 100.45
        a.append(
            (
                end - (n - i) * 60,
                p,
                106 if i == 15 else p + 0.05,
                p - 0.05,
                p,
                30 if i == n - 1 else 10,
            )
        )
    return a


def book(t=T, bid=100.44):
    return dict(
        at=t,
        bid=bid,
        ask=bid + 0.01,
        asks=[[bid + 0.01, 100]],
        bids=[[bid, 100]],
        source="test",
    )


def row(t=T + 10):
    f = describe(bars(t // 60 * 60))
    return evaluate(
        "ALGO", f, f, f, book(t), t, {"seen": t, "status": "online", "tick_size": ".01"}
    )


class Math(unittest.TestCase):
    def test_roundtrip(self):
        for x in [0.00001, 0.5, 55, 10000]:
            for fee in [0, 0.003, 0.008]:
                self.assertAlmostEqual(net(x, target(x, 3, fee), fee), 3)

    def test_slip(self):
        self.assertLess(net(10, 10), 0)

    def test_buy(self):
        self.assertAlmostEqual(sweep([[10, 1], [20, 1]], 20, True), 20 / 1.5)

    def test_sell(self):
        self.assertEqual(sweep([[10, 1], [9, 1]], 2, False), 9.5)

    def test_depth(self):
        self.assertIsNone(sweep([[1, 2]], 3, False))

    def test_nan(self):
        self.assertFalse(good([0, 1, 2, 1, float("nan"), 1]))

    def test_bad_bar(self):
        self.assertFalse(good([0, 1, 1, 2, 1, 1]))

    def test_gap(self):
        self.assertEqual(len(contiguous(bars()[:-3] + bars()[-2:], T)), 2)

    def test_rest_excludes_current(self):
        self.assertEqual(
            len(
                parse_rest({"x": [[0, 1, 2, 1, 1, 0, 1, 0], [60, 1, 1, 1, 1, 0, 1, 1]]})
            ),
            1,
        )

    def test_xml(self):
        self.assertEqual(
            len(
                articles(
                    "<rss><item><title>Test</title><link>https://example.org/a</link></item><item><title>Bad</title><link>javascript:a</link></item></rss>",
                    "Test",
                    1,
                )
            ),
            1,
        )

    def test_unavailable_score(self):
        self.assertLess(row()["assessed"], 100)

    def test_partial_score(self):
        self.assertIsNone(row()["factors"]["Fundamentals"])


class Decisions(unittest.TestCase):
    def test_true_buy(self):
        r = row()
        self.assertEqual(r["action"], "PAPER BUY NOW", r["blocks"])
        self.assertEqual(r["kind"], "Range rebound")
        self.assertGreaterEqual(r["plan"]["gain"], GOAL - 1e-9)

    def test_broken_history(self):
        self.assertEqual(describe(bars()[:-1]), {})

    def test_support(self):
        self.assertEqual(describe(bars())["touches"], 3)

    def test_no_fake_retest(self):
        a = [(x[0], 100, 101, 99.99, 100, 40) for x in bars()]
        self.assertEqual(describe(a)["touches"], 1)

    def test_fall(self):
        f = describe(bars())
        self.assertTrue(setup(f, {**f, "r15": -3}, f)[2])

    def test_breakout(self):
        f = describe(bars())
        f.update(close=107, r5=1, vol=2)
        self.assertEqual(setup(f, f, f)[0], "Breakout")

    def test_overextension(self):
        f = describe(bars())
        f["r15"] = 5
        self.assertEqual(setup(f, f, f)[0], "Extended")

    def test_stale_inputs(self):
        f = describe(bars())
        pair = dict(seen=T, status="online")
        for q, region, bt, et, now in [
            (None, pair, f, f, T),
            (book(), {}, f, f, T),
            (book(), pair, {}, f, T),
            (book(), pair, f, {}, T),
            (book(), pair, f, f, T + 26),
            (book(T + 120), pair, f, f, T + 120),
            (book(), {**pair, "ordermin": 20}, f, f, T),
        ]:
            self.assertNotEqual(
                evaluate("X", f, bt, et, q, now, region)["action"], "PAPER BUY NOW"
            )

    def test_divergence(self):
        f = describe(bars())
        self.assertIn(
            "Cross-exchange divergence over 2%",
            evaluate("X", f, f, f, book(), T, dict(seen=T, status="online"), (T, 50))[
                "blocks"
            ],
        )

    def test_checksum(self):
        data = dict(
            asks=[dict(price=D("1.01"), qty=D("2.0"))],
            bids=[dict(price=D("1.00"), qty=D("2.0"))],
        )
        import zlib

        data["checksum"] = zlib.crc32(b"1012010020")
        raw = update_book(None, data, True, T)
        self.assertEqual(public_book(raw, "ws")["bid"], 1)
        data["checksum"] = 0
        self.assertIsNone(update_book(raw, data, False, T))


class Records(unittest.TestCase):
    def setUp(self):
        self.db = Ledger(":memory:")

    def tearDown(self):
        self.db.db.close()

    def test_store(self):
        self.db.put("A", bars(), "rest")
        self.db.put("A", bars(), "ws")
        self.assertEqual(self.db.bars("A", T), bars())

    def test_missing(self):
        self.assertEqual(len(self.db.run([row(T + 3310)], T + 3310)["missing"]), 4)

    def test_no_reconstruction(self):
        self.assertIsNone(self.db.run([row()], T + 110))

    def test_chain(self):
        for m in STAGES:
            t = T + m * 60 + 10
            r = self.db.run([row(t)], t)
            self.assertIsNone(self.db.run([row(t)], t))
        self.assertEqual(len(r["quarters"]), 4)
        self.assertFalse(r["gap"])
        self.assertFalse(r["missing"])
        self.assertEqual(len(self.db.trades()), 1)
        self.assertFalse(self.db.run([row(T + 3610)], T + 3610)["gap"])

    def test_no_live_trades(self):
        self.db.run([row()], T + 10)
        self.assertFalse(self.db.trades())

    def test_no_duplicate_paper(self):
        for t in (T + 3310, T + 6910):
            self.db.run([row(t)], t)
        self.assertEqual(len(self.db.trades()), 1)

    def test_target(self):
        t = T + 3310
        self.db.run([row(t)], t)
        self.db.mark({"ALGO": book(t + 8, 110)}, t + 8)
        self.assertEqual(self.db.trades()[0]["status"], "TARGET")

    def test_stop(self):
        t = T + 3310
        self.db.run([row(t)], t)
        self.db.mark({"ALGO": book(t + 8, 97)}, t + 8)
        self.assertLess(self.db.trades()[0]["net"], 0)

    def test_gap_exit(self):
        t = T + 3310
        self.db.run([row(t)], t)
        self.db.mark({}, t + HORIZON * 60 + 30)
        self.assertTrue(self.db.trades()[0]["gap"])

    def test_news_dedup(self):
        for i in range(2):
            self.db.news([("url", "feed", "headline", None, i)])
        self.assertEqual(self.db.headlines()[0]["seen"], 0)

    def test_review(self):
        t = T + 3310
        self.db.run([row(t)], t)
        self.db.put("ALGO", bars(T + 6900), "rest")
        self.assertEqual(self.db.review(T + 7200)[0]["n"], 1)

    def test_replay(self):
        self.assertEqual(
            outcome(dict(stop=99, target=103), [(0, 100, 105, 95, 100, 2)])[0], "stop"
        )

    def test_drawdown(self):
        self.assertEqual(
            stats([dict(at=0, exit_at=10, net=-1, symbol="A", rr=2, exit="stop")])[
                "nonoverlap"
            ],
            1,
        )

    def test_replay_gaps(self):
        a = bars(T, 200)
        z = replay(dict(BTC=a, ETH=a, ALGO=a[:90] + a[91:]), 30)
        self.assertGreater(z["counts"]["gaps"], 0)


class Server(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = TestClient(
            TestServer(application(Path(self.tmp.name), "secret", True))
        )
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        self.tmp.cleanup()

    async def test_auth(self):
        for url in ["/", "/api/master", "/api/live", "/api/journal", "/api/report"]:
            self.assertEqual((await self.client.get(url)).status, 401)

    async def test_health(self):
        self.assertEqual((await self.client.get("/healthz")).status, 200)

    async def test_studio_assets(self):
        headers = {
            "Authorization": "Basic " + base64.b64encode(b"admin:secret").decode()
        }
        for asset in ("charts.js", "icons.js", "ui.js", "inter.woff2", "style.css"):
            self.assertEqual((await self.client.get("/" + asset)).status, 401)
            r = await self.client.get("/" + asset, headers=headers)
            self.assertEqual(r.status, 200)
            self.assertGreater(len(await r.read()), 1000)

    async def test_chart_intervals(self):
        headers = {
            "Authorization": "Basic " + base64.b64encode(b"admin:secret").decode()
        }
        for interval, status in [(1, 200), (2, 400), (15, 503), (1440, 503)]:
            response = await self.client.get(
                "/api/chart?s=BTC&interval=" + str(interval), headers=headers
            )
            self.assertEqual(response.status, status)

    async def test_offline(self):
        r = await self.client.get(
            "/api/live",
            headers={
                "Authorization": "Basic " + base64.b64encode(b"admin:secret").decode()
            },
        )
        data = await r.json()
        self.assertEqual(len(data["rows"]), 57)
        self.assertFalse(any(x["action"] == "PAPER BUY NOW" for x in data["rows"]))


class Pulse(unittest.TestCase):
    def test_visible_after_expiry(self):
        db = Ledger(":memory:")
        db.pulse([row()], T + 10)
        db.pulse([row()], T + 18)
        self.assertEqual(len(db.pulses(T, T + 100)), 1)
        r = db.run([], T + 3310)
        self.assertEqual(r["faded"], ["ALGO"])
        self.assertFalse(r["candidates"])
        self.assertFalse(db.trades())
        db.db.close()

    def test_separate_after_gap(self):
        db = Ledger(":memory:")
        db.pulse([row()], T + 10)
        db.pulse([row()], T + 70)
        self.assertEqual(len(db.pulses(T, T + 100)), 2)
        db.db.close()
