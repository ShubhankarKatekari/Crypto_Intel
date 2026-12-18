from evidence import IDS, markets, contracts
import aiohttp, asyncio, os, time, json, zlib, math, logging, xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from decimal import Decimal
from core import CORE, good, contiguous, describe, setup
from collections import deque


def stamp(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def parse_rest(data):
    rows = next(v for k, v in data.items() if k != "last")
    out = []
    for r in rows[:-1]:
        b = (int(r[0]), *map(float, r[1:5]), float(r[6]))
        if good(b):
            out.append(b)
    return out


def crc(parts):
    s = "".join(
        format(d, "f").replace(".", "").lstrip("0")
        for side in parts
        for level in side[:10]
        for d in level
    )
    return zlib.crc32(s.encode()) & 0xFFFFFFFF


def update_book(prev, d, snapshot, now):
    if not snapshot and not prev:
        return None
    levels = []
    for key in ["asks", "bids"]:
        side = {} if snapshot else dict(prev[key])
        for item in d.get(key, []):
            p, q = (Decimal(str(item[k])) for k in ("price", "qty"))
            if not (p.is_finite() and q.is_finite() and p > 0 and q >= 0):
                return None
            side.pop(p, None)
            if q:
                side[p] = q
        levels.append(sorted(side.items(), reverse=key == "bids")[:10])
    if (
        not all(levels)
        or crc(levels) != int(d["checksum"])
        or levels[0][0][0] <= levels[1][0][0]
    ):
        return None
    return dict(asks=levels[0], bids=levels[1], at=now)


def public_book(raw, src):
    a, b = ([[float(p), float(q)] for p, q in raw[key]] for key in ["asks", "bids"])
    if not a or not b or a[0][0] <= b[0][0]:
        raise ValueError("Crossed depth")
    return dict(asks=a, bids=b, at=raw["at"], source=src, ask=a[0][0], bid=b[0][0])


def articles(xml, source, now):
    root = ET.fromstring(xml)
    result = []
    for it in root.findall(".//item")[:20] + root.findall("{*}entry")[:20]:
        title = it.findtext("{*}title", "").strip()
        link = it.find("{*}link")
        url = (link.get("href") or link.text or "").strip() if link is not None else ""
        if not title or not url.startswith("https://"):
            continue
        t = (
            it.findtext("{*}pubDate")
            or it.findtext("{*}published")
            or it.findtext("{*}updated")
        )
        try:
            pub = (
                stamp(t)
                if "T" in t and "," not in t
                else parsedate_to_datetime(t).timestamp()
            )
        except Exception:
            pub = None
        result.append((url[:1500], source, title[:350], pub, now))
    return result


SOURCES = {
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "BLS": "https://www.bls.gov/feed/bls_latest.rss",
    "BLS CPI": "https://www.bls.gov/feed/cpi.rss",
    "BLS jobs": "https://www.bls.gov/feed/empsit.rss",
    "SEC": "https://www.sec.gov/news/pressreleases.rss",
    "Kraken status": "https://status.kraken.com/history.rss",
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/?outputType=xml",
    "Decrypt": "https://decrypt.co/feed/",
}
for name, path in {
    "Bitcoin": "bitcoin/bitcoin",
    "Ethereum": "ethereum/go-ethereum",
    "Algorand": "algorand/go-algorand",
    "Kaspa": "kaspanet/rusty-kaspa",
    "Bittensor": "opentensor/subtensor",
    "Solana": "anza-xyz/agave",
}.items():
    SOURCES[name] = "https://github.com/" + path + "/releases.atom"


class Feeds:
    def __init__(self, http, db):
        self.http = http
        self.db = db
        self.pairs = {}
        self.books = {}
        self.quotes = {}
        self.health = {}
        self.secondary = {}
        self.gecko = {}
        self.perps = {}
        self.liq = deque(maxlen=5000)
        self.online = False
        self.system = "unknown"
        self.ws_seen = 0
        self.order = CORE[:]
        self.lock = asyncio.Lock()
        self.due = 0
        self.cache = {}
        self.activity = {}
        self.ready = asyncio.Event()
        self.maintenance = []

    def report(self, key, error=None, started=None):
        prev = self.health.get(key, {})
        now = time.time()
        self.health[key] = {
            "at": now,
            "last_ok": now if error is None else prev.get("last_ok"),
            "failures": prev.get("failures", 0) + 1 if error else 0,
            "ms": (
                round(1000 * (time.monotonic() - started))
                if started is not None
                else None
            ),
            "ok": error is None,
            "info": str(error)[:140] if error else "OK",
        }

    async def get(self, url, **kw):
        async with self.http.get(
            url, timeout=aiohttp.ClientTimeout(total=12), **kw
        ) as r:
            r.raise_for_status()
            return await r.json(content_type=None)

    async def rest(self, route, **params):
        async with self.lock:
            await asyncio.sleep(max(0, self.due - time.monotonic()))
            self.due = time.monotonic() + 1.15
            try:
                data = await self.get(
                    "https://api.kraken.com/0/public/" + route, params=params
                )
                if data["error"]:
                    raise ValueError(str(data["error"])[:120])
                self.report(route)
                return data["result"]
            except Exception as ex:
                self.report(route, type(ex).__name__ + " " + str(ex)[:80])
                if "429" in str(ex) or "limit" in str(ex).lower():
                    self.due = time.monotonic() + 35
                raise

    async def universe(self):
        while True:
            try:
                raw = await self.rest("AssetPairs", country_code="US")
                now = time.time()
                pairs = {
                    p["wsname"]
                    .split("/")[0]
                    .replace("XBT", "BTC")
                    .replace("XDG", "DOGE"): {**p, "seen": now, "key": key}
                    for key, p in raw.items()
                    if p.get("wsname", "").endswith("/USD") and not key.endswith(".d")
                }
                if "BTC" not in pairs:
                    raise ValueError("Missing BTC")
                self.pairs = pairs
                if not self.ready.is_set():
                    ticker = await self.rest("Ticker")
                    extras = sorted(
                        (
                            s
                            for s, p in pairs.items()
                            if s not in CORE
                            and s
                            not in "USDT USDC USDG EUR GBP PYUSD DAI CAD CHF USDE USD1".split()
                            and p["status"] == "online"
                            and p["key"] in ticker
                        ),
                        key=lambda s: float(ticker[pairs[s]["key"]]["v"][1])
                        * float(ticker[pairs[s]["key"]]["p"][1]),
                        reverse=True,
                    )
                    self.order = (
                        CORE
                        + extras[: max(0, min(int(os.getenv("EXTRA_PAIRS", "5")), 30))]
                    )
                    self.ready.set()
                await asyncio.sleep(1800)
            except Exception as ex:
                self.report("Universe", type(ex).__name__)
                await asyncio.sleep(30)

    async def warm(self):
        await self.ready.wait()
        last = {}
        while True:
            now = time.time()
            end = int((now - 5) // 60) * 60
            # Oldest outstanding gap first. Preserve the shared REST rate limiter.
            pool = list(
                dict.fromkeys(["BTC", "ETH", "ALGO", "TAO", "KAS"] + self.order)
            )
            pool.sort(
                key=lambda s: (len(self.db.bars(s, end, 61)) >= 61, last.get(s, 0))
            )
            for s in pool:
                if s not in self.pairs or time.time() - last.get(s, 0) < 35:
                    continue
                end = int((time.time() - 6) // 60) * 60
                history = self.db.bars(s, end)
                if len(history) >= 241 and time.time() - last.get(s, 0) < 900:
                    continue
                if len(history) >= 61 and time.time() - last.get(s, 0) < 300:
                    continue
                last[s] = time.time()
                try:
                    data = await self.rest(
                        "OHLC", pair=self.pairs[s]["altname"], interval=1
                    )
                    recent = parse_rest(data)
                    self.db.put(s, recent, "rest")
                    if not recent:
                        raise ValueError("Empty OHLC")
                    self.report("History " + s)
                except Exception as ex:
                    self.report("History " + s, failure(ex))
            await asyncio.sleep(6)

    async def ticker(self):
        await self.ready.wait()
        while True:
            try:
                data = await self.rest("Ticker")
                for s in self.order:
                    item = data.get(self.pairs.get(s, {}).get("key"))
                    if item:
                        self.quotes[s] = (
                            time.time(),
                            float(item["c"][0]),
                            float(item["v"][1]) * float(item["p"][1]),
                        )
            except Exception:
                pass
            await asyncio.sleep(18)

    async def socket(self):
        await self.ready.wait()
        delay = 3
        while True:
            try:
                async with self.http.ws_connect(
                    "wss://ws.kraken.com/v2",
                    heartbeat=18,
                    receive_timeout=35,
                    max_msg_size=16000000,
                ) as ws:
                    symbols = [
                        s + "/USD"
                        for s in self.order
                        if s in self.pairs and self.pairs[s]["status"] == "online"
                    ]
                    raw = {}
                    pending = {}
                    self.online = True
                    self.ws_seen = time.time()
                    self.system = "unknown"
                    self.report("WebSocket")
                    for ch, opts in [
                        ("ohlc", {"interval": 1}),
                        ("book", {"depth": 10}),
                        ("trade", {"snapshot": False}),
                    ]:
                        for i in range(0, len(symbols), 20):
                            await ws.send_json(
                                {
                                    "method": "subscribe",
                                    "params": {
                                        "channel": ch,
                                        "symbol": symbols[i : i + 20],
                                        **opts,
                                    },
                                }
                            )
                            await asyncio.sleep(0.12)
                    retry = {}
                    flushed = 0
                    async for msg in ws:
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            break
                        d = json.loads(msg.data, parse_float=Decimal)
                        now = time.time()
                        self.ws_seen = now
                        delay = 3
                        if d.get("success") is False:
                            self.report("Subscription", d.get("error", "Rejected"))
                        if now - flushed >= 1:
                            for key in list(pending):
                                if key[1] + 63 <= now:
                                    self.db.put(key[0], [pending.pop(key)], "ws")
                            flushed = now
                        for rec in d.get("data", []):
                            ch = d.get("channel")
                            s = rec.get("symbol", "").split("/")[0]
                            if ch == "status":
                                self.system = rec["system"]
                                self.maintenance = [
                                    {
                                        k: x.get(k)
                                        for k in (
                                            "title",
                                            "expected_start_utc",
                                            "expected_end_utc",
                                            "phase",
                                            "order_submission",
                                        )
                                    }
                                    for x in rec.get(
                                        "upcoming_maintenance", self.maintenance
                                    )
                                ]
                            if s not in self.order:
                                continue
                            if ch == "ohlc":
                                b = (
                                    int(stamp(rec["interval_begin"])),
                                    *[
                                        float(rec[k])
                                        for k in [
                                            "open",
                                            "high",
                                            "low",
                                            "close",
                                            "volume",
                                        ]
                                    ],
                                )
                                if good(b) and b[0] <= now + 2:
                                    if d.get("type") == "snapshot" and b[0] + 60 <= now:
                                        continue
                                    pending[s, b[0]] = b
                            if ch == "trade":
                                ts = stamp(rec["timestamp"])
                                if abs(ts - now) < 60:
                                    self.activity.setdefault(
                                        s, deque(maxlen=3000)
                                    ).append(
                                        (
                                            ts,
                                            rec["side"],
                                            float(rec["price"]) * float(rec["qty"]),
                                        )
                                    )
                            if ch == "book":
                                raw[s] = update_book(
                                    raw.get(s), rec, d.get("type") == "snapshot", now
                                )
                                if raw[s]:
                                    exchange = (
                                        stamp(rec["timestamp"])
                                        if rec.get("timestamp")
                                        else 0
                                    )
                                    if not -2 <= now - exchange <= 25:
                                        self.books.pop(s, None)
                                    else:
                                        raw[s]["at"] = min(now, exchange)
                                        self.books[s] = public_book(
                                            raw[s], "Kraken WS · CRC32"
                                        )
                                else:
                                    self.books.pop(s, None)
                                    if now - retry.get(s, 0) > 15:
                                        retry[s] = now
                                        for method in ["unsubscribe", "subscribe"]:
                                            await ws.send_json(
                                                {
                                                    "method": method,
                                                    "params": {
                                                        "channel": "book",
                                                        "symbol": [s + "/USD"],
                                                        "depth": 10,
                                                    },
                                                }
                                            )
            except Exception as ex:
                self.report("WebSocket", type(ex).__name__ + " " + str(ex)[:100])
            finally:
                self.online = False
                self.books.clear()
                self.activity.clear()
                self.system = "unknown"
            await asyncio.sleep(delay)
            delay = min(60, delay * 2)

    async def context(self):
        await self.ready.wait()
        while True:
            try:
                try:
                    products = await self.get(
                        "https://api.exchange.coinbase.com/products"
                    )
                    eligible = {
                        x["id"]
                        for x in products
                        if x.get("status") == "online" and not x.get("trading_disabled")
                    }
                    selected = [
                        s + "-USD" for s in self.order if s + "-USD" in eligible
                    ]
                    if not selected:
                        raise ValueError()
                    self.report("Coinbase products")
                except Exception as ex:
                    self.report("Coinbase products", failure(ex))
                    selected = [
                        s + "-USD"
                        for s in "BTC ETH SOL XRP ADA DOGE LINK ALGO LTC AVAX".split()
                    ]
                async with self.http.ws_connect(
                    "wss://ws-feed.exchange.coinbase.com",
                    heartbeat=20,
                    receive_timeout=45,
                ) as ws:
                    await ws.send_json(
                        {
                            "type": "subscribe",
                            "product_ids": selected,
                            "channels": ["ticker"],
                        }
                    )
                    async for m in ws:
                        if m.type != aiohttp.WSMsgType.TEXT:
                            break
                        x = m.json()
                        if x.get("type") == "error":
                            raise ValueError("Subscription failed")
                        if x.get("type") == "ticker":
                            self.secondary[x["product_id"].split("-")[0]] = (
                                stamp(x["time"]),
                                float(x["price"]),
                            )
                            self.report("Coinbase")
            except Exception as ex:
                self.report("Coinbase", type(ex).__name__)
            await asyncio.sleep(30)

    async def news(self):
        while True:
            for name, url in SOURCES.items():
                started = time.monotonic()
                try:
                    async with self.http.get(
                        url, timeout=aiohttp.ClientTimeout(total=10)
                    ) as r:
                        r.raise_for_status()
                        body = await r.read()
                        if len(body) > 3000000:
                            raise ValueError("Feed too large")
                        items = articles(body, name, time.time())
                        if not items:
                            raise ValueError("Empty feed")
                        self.db.news(items)
                        self.report(name, started=started)
                except Exception as ex:
                    self.report(name, failure(ex), started)
                await asyncio.sleep(1)
            await asyncio.sleep(300)

    async def aggregate(self):
        key = os.getenv("COINGECKO_DEMO_KEY")
        while True:
            started = time.monotonic()
            try:
                data = await self.get(
                    "https://api.coingecko.com/api/v3/coins/markets",
                    params={
                        "vs_currency": "usd",
                        "ids": ",".join(IDS.values()),
                        "per_page": 100,
                    },
                    headers={"x-cg-demo-api-key": key} if key else {},
                )
                m = markets(data, time.time())
                if not m:
                    raise ValueError("No fresh matches")
                self.gecko = m
                self.report("CoinGecko", started=started)
            except Exception as ex:
                self.report("CoinGecko", failure(ex), started)
            await asyncio.sleep(910)

    async def futures(self):
        while True:
            started = time.monotonic()
            try:
                d = await self.get(
                    "https://futures.kraken.com/derivatives/api/v3/tickers"
                )
                m = contracts(d, time.time())
                if not m:
                    raise ValueError()
                self.perps = m
                self.report("Kraken futures", started=started)
            except Exception as ex:
                self.report("Kraken futures", failure(ex), started)
            await asyncio.sleep(45)

    async def liquidations(self):
        while True:
            ids = [self.perps[s]["contract"] for s in self.order if s in self.perps]
            if not ids:
                await asyncio.sleep(10)
                continue
            try:
                async with self.http.ws_connect(
                    "wss://futures.kraken.com/ws/v1", heartbeat=20, receive_timeout=50
                ) as ws:
                    await ws.send_json(
                        dict(event="subscribe", feed="trade", product_ids=ids)
                    )
                    async for msg in ws:
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            break
                        x = msg.json()
                        if x.get("event") in ("error", "alert"):
                            raise ValueError()
                        if x.get("feed") != "trade":
                            continue
                        self.report("Futures trades")
                        if x.get("type") == "liquidation":
                            self.liq.append(
                                dict(
                                    id=x["uid"],
                                    contract=x["product_id"],
                                    side=x["side"],
                                    at=x["time"] / 1000,
                                    price=x["price"],
                                    qty=x["qty"],
                                )
                            )
                self.report("Futures trades", "Disconnected")
            except Exception as ex:
                self.report("Futures trades", failure(ex))
            await asyncio.sleep(30)


def failure(ex):
    return (
        "HTTP " + str(ex.status)
        if isinstance(ex, aiohttp.ClientResponseError)
        else type(ex).__name__
    )
