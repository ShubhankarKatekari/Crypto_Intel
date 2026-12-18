import unittest, tempfile, base64
from aiohttp.test_utils import TestClient, TestServer
from pathlib import Path
from types import SimpleNamespace
from ledger import STAGES, Ledger
from test_atlas import row, T
from brief import report
from app import application


class Access(unittest.IsolatedAsyncioTestCase):
    async def start(self):
        self.c = TestClient(TestServer(application(Path(self.d.name), "test", True)))
        await self.c.start_server()

    async def asyncSetUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.auth = {
            "Authorization": "Basic " + base64.b64encode(b"admin:test").decode(),
            "X-Atlas-Control": "brief",
        }
        await self.start()

    async def asyncTearDown(self):
        await self.c.close()
        self.d.cleanup()

    async def issue(self):
        return (
            await (await self.c.post("/api/brief-access", headers=self.auth)).json()
        )["path"]

    async def test_private(self):
        path = await self.issue()
        for name in [
            "/",
            "/api/live",
            "/api/journal",
            "/api/report",
            "/api/brief-access",
            "/api/master",
            "/api/run",
            "/api/chart?s=BTC",
            "/api/review",
        ]:
            self.assertEqual(
                (await self.c.get(name + "?key=" + path.split("/")[-1])).status, 401
            )
        self.assertEqual((await self.c.post("/api/brief-access")).status, 401)
        self.assertEqual(
            (
                await self.c.post(
                    "/api/brief-access",
                    headers={"Authorization": self.auth["Authorization"]},
                )
            ).status,
            403,
        )
        self.assertEqual(
            (
                await self.c.post(
                    "/api/brief-access",
                    headers={**self.auth, "Sec-Fetch-Site": "cross-site"},
                )
            ).status,
            403,
        )
        self.assertEqual((await self.c.get("/brief/" + "a" * 43)).status, 404)
        self.assertNotEqual((await self.c.post(path)).status, 200)

    async def test_restart_rotate_revoke(self):
        path = await self.issue()
        await self.c.close()
        await self.start()
        res = await self.c.get(path)
        self.assertEqual(res.status, 200)
        self.assertIn("no-store", res.headers["Cache-Control"])
        data = await res.json()
        self.assertEqual(data["market_status"], "unavailable")
        self.assertFalse(data["live_setups"])
        new = await self.issue()
        self.assertEqual((await self.c.get(path)).status, 404)
        self.assertEqual((await self.c.get(new)).status, 200)
        await self.c.delete("/api/brief-access", headers=self.auth)
        self.assertEqual((await self.c.get(new)).status, 404)

    def test_chain(self):
        db = Ledger(":memory:")
        for m in STAGES:
            t = T + m * 60 + 10
            r = row(t)
            r.update(
                action="PAPER BUY NOW",
                plan=dict(entry=1, target=2, stop=0.5, rr=2, qty=123456789),
                blocks=[],
            )
            db.run([r], t)
        feeds = SimpleNamespace(
            online=True, ws_seen=t, system="online", books={"ALGO": r["book"]}
        )
        s = dict(at=t, feeds=feeds, rows=[r])
        data = report(s, db, t)
        self.assertEqual(data["master_status"], "complete")
        self.assertEqual(data["confirmed_master_candidates"], ["ALGO"])
        self.assertNotIn("123456789", str(data))
        self.assertNotIn("trades", data)
        self.assertFalse(report(s, db, t + 22)["live_setups"])
        self.assertEqual(report(s, db, t + 3700)["master_status"], "missing")
        db.db.execute("delete from runs where t=?", (T + 900,))
        data = report(s, db, t)
        self.assertEqual(data["master_status"], "incomplete")
        self.assertFalse(data["confirmed_master_candidates"])
        db.db.close()
