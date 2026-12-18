import asyncio, time, os, logging, base64, hmac, shutil, statistics
from pathlib import Path
from aiohttp import web, ClientSession, ClientTimeout
from core import *
from ledger import Ledger, encode
from feeds import Feeds

ROOT = Path(__file__).resolve().parent


def scan(feeds, db, now):
    end = int((now - 5) // 60) * 60
    histories = {s: db.bars(s, end) for s in feeds.order}
    fs = {s: describe(b) for s, b in histories.items()}
    live = feeds.online and now - feeds.ws_seen < 25 and feeds.system == "online"
    rows = []
    for s, f in fs.items():
        b = feeds.books.get(s) if live else None
        r = evaluate(
            s,
            f,
            fs["BTC"],
            fs["ETH"],
            b,
            now,
            feeds.pairs.get(s),
            feeds.secondary.get(s),
        )
        r["minutes"] = len(histories[s])
        if not f:
            r["blocks"][
                0
            ] = f"{len(histories[s])} of 61 consecutive minutes available. Checking Kraken history for missing bars."
        q = feeds.quotes.get(s)
        flow = [x for x in feeds.activity.get(s, []) if 0 <= now - x[0] < 60]
        v = sum(x[2] for x in flow)
        r["flow"] = sum(x[2] for x in flow if x[1] == "buy") / v if v else None
        r["price"] = (
            r["book"]["ask"] if r["book"] else q[1] if q and now - q[0] < 50 else None
        )
        r["source"] = "Ask" if r["book"] else "Last" if r["price"] else "Unavailable"
        r["secondary"] = (
            feeds.secondary.get(s)
            if s in feeds.secondary and 0 <= now - feeds.secondary[s][0] < 60
            else None
        )
        r["aggregate"] = (
            feeds.gecko.get(s)
            if now - feeds.gecko.get(s, {}).get("at", 0) < 1800
            else None
        )
        rows.append(r)
    return sorted(rows, key=rank)


def application(directory, password, offline=False):
    db = Ledger(directory / "atlas.db")
    state = {"rows": [], "at": 0}
    app = web.Application()

    async def service(app):
        async with ClientSession(
            timeout=ClientTimeout(total=25),
            trust_env=True,
            headers={"User-Agent": "AtlasResearch/4.0"},
        ) as http:
            feeds = Feeds(http, db)
            state["feeds"] = feeds

            async def worker():
                last = prune = 0
                while True:
                    now = time.time()
                    try:
                        rows = scan(feeds, db, now)
                        state.update(at=now, rows=rows)
                        db.pulse(rows, now)
                        db.mark(
                            (
                                feeds.books
                                if feeds.online
                                and feeds.system == "online"
                                and now - feeds.ws_seen < 25
                                else {}
                            ),
                            now,
                        )
                        if now - last >= 55:
                            db.observe(rows, now)
                            last = now
                        if now - int(now // 60) * 60 >= 6 and (
                            now - int(now // 60) * 60 >= 35
                            or any(r["book"] and r["f"] for r in rows)
                        ):
                            db.run(rows, now)
                        if now - prune >= 3600:
                            db.prune(now)
                            prune = now
                        feeds.report("Scanner")
                    except Exception as ex:
                        logging.exception("Scan")
                        feeds.report("Scanner", type(ex).__name__)
                    await asyncio.sleep(8)

            async def supervise(fn):
                while True:
                    try:
                        await fn()
                        return
                    except Exception as ex:
                        feeds.report(fn.__name__, type(ex).__name__)
                        logging.exception("Restarting %s", fn.__name__)
                        await asyncio.sleep(10)

            jobs = [
                asyncio.create_task(supervise(f))
                for f in [worker]
                + (
                    []
                    if offline
                    else [
                        feeds.universe,
                        feeds.warm,
                        feeds.ticker,
                        feeds.socket,
                        feeds.context,
                        feeds.news,
                        feeds.aggregate,
                    ]
                )
            ]
            try:
                yield
            finally:
                for task in jobs:
                    task.cancel()
                await asyncio.gather(*jobs, return_exceptions=True)
                db.db.close()

    app.cleanup_ctx.append(service)

    @web.middleware
    async def secure(request, handler):
        if password and request.path != "/healthz":
            token = b"Basic " + base64.b64encode(("admin:" + password).encode())
            if not hmac.compare_digest(
                request.headers.get("Authorization", "").encode(), token
            ):
                return web.Response(
                    status=401, headers={"WWW-Authenticate": 'Basic realm="Atlas"'}
                )
        resp = await handler(request)
        resp.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            }
        )
        return resp

    app.middlewares.append(secure)

    async def api(req):
        now = time.time()
        feeds = state["feeds"]
        key = req.match_info["key"]

        def reply(obj):
            return web.json_response(obj, dumps=encode)

        if key == "report":
            report = next(
                (r for r in db.history(12) if r["stage"] == "Hourly master"), None
            )
            if not report:
                raise web.HTTPNotFound(text="No hourly report yet")
            return web.Response(
                text=encode(report),
                content_type="application/json",
                headers={
                    "Content-Disposition": 'attachment; filename="atlas-hour.json"'
                },
            )
        if key == "chart":
            s = req.query.get("s")
            if s not in feeds.order:
                raise web.HTTPNotFound()
            return reply(
                [
                    tuple(x)
                    for x in reversed(
                        db.db.execute(
                            "SELECT t,o,h,l,c,v FROM bars WHERE s=? AND t<? ORDER BY t DESC LIMIT 720",
                            (s, int((now - 5) // 60) * 60),
                        ).fetchall()
                    )
                ]
            )
        if key == "run":
            t = req.query.get("t", "")
            r = db.db.execute("SELECT data FROM runs WHERE t=?", (t,)).fetchone()
            if not r:
                raise web.HTTPNotFound()
            return web.Response(text=r[0], content_type="application/json")
        runs = db.history(12)
        if key == "master":
            return reply(
                dict(
                    now=now,
                    historical=True,
                    report=next(
                        (r for r in runs if r["stage"] == "Hourly master"), None
                    ),
                )
            )
        if key == "review":
            return reply(db.review(now))
        if key == "journal":
            return reply(
                dict(
                    pulses=db.pulses(now - 86400, now),
                    news=db.headlines(),
                    trades=db.trades(),
                    audits=db.audit(),
                    runs=[
                        {k: v for k, v in x.items() if k not in ("coins", "interim")}
                        for x in db.history(48)
                    ],
                    health=feeds.health,
                    disk=shutil.disk_usage(directory).free,
                    db=sum(p.stat().st_size for p in directory.glob("atlas.db*")),
                    maintenance=feeds.maintenance,
                )
            )
        if key != "live":
            raise web.HTTPNotFound()
        fresh = (
            0 <= now - state["at"] < 18
            and feeds.online
            and now - feeds.ws_seen < 25
            and feeds.system == "online"
        )
        rows = []
        for r in state["rows"]:
            if r["book"] and (
                not fresh
                or now - r["book"]["at"] > 25
                or not feeds.books.get(r["symbol"])
                or now - feeds.books[r["symbol"]]["at"] > 25
            ):
                r = {
                    **r,
                    "action": "DATA GAP",
                    "book": None,
                    "price": None,
                    "plan": None,
                    "source": "Unavailable",
                    "blocks": ["Depth validation expired"],
                }
            if r["action"] == "PAPER BUY NOW" and now - r["f"]["end"] >= 85:
                r = {
                    **r,
                    "action": "DATA GAP",
                    "plan": None,
                    "blocks": ["Candle validation expired"],
                }
            rows.append(r)
        resp = reply(
            dict(
                now=now,
                asof=state["at"],
                connected=fresh,
                system=feeds.system,
                rows=rows,
                settings=dict(
                    fee=FEE,
                    slip=SLIP,
                    goal=GOAL,
                    rr=RR,
                    size=SIZE,
                    horizon=HORIZON,
                    weights=WEIGHTS,
                ),
            )
        )
        resp.enable_compression()
        return resp

    async def health(req):
        ready = time.time() - state["at"] < 60
        return web.json_response({"scanner": ready}, status=200 if ready else 503)

    async def static(req):
        return web.FileResponse(
            ROOT / "static" / (req.match_info.get("file") or "index.html")
        )

    app.router.add_get("/", static)
    app.router.add_get("/{file:style.css|ui.js}", static)
    app.router.add_get("/healthz", health)
    app.router.add_get("/api/{key}", api)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    directory = Path(os.getenv("DATA_DIR", ROOT / "data"))
    directory.mkdir(parents=True, exist_ok=True)
    password = os.getenv("DASHBOARD_PASSWORD", "")
    hosted = "PORT" in os.environ or "RENDER" in os.environ
    if hosted and len(password) < 16:
        raise SystemExit("Set DASHBOARD_PASSWORD with at least 16 characters")
    web.run_app(
        application(directory, password, os.getenv("OFFLINE") == "1"),
        host="0.0.0.0" if hosted else "127.0.0.1",
        port=int(os.getenv("PORT", 8765)),
        access_log=None,
    )
