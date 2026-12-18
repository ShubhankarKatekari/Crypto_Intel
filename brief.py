"""Revocable, allowlisted market reports. No order, account or admin endpoints."""

import hashlib
import hmac
import secrets
import time
from datetime import datetime, timezone
from aiohttp import web
from ledger import STAGES, encode


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def stage_summary(r):
    return dict(
        slot=utc(r["slot"]),
        observed=utc(r["observed"]),
        stage=r["stage"],
        summary=r["summary"],
        historical_decision=r["decision"],
        candidates=r["candidates"],
        faded=r["faded"],
        gap=r["gap"],
        missing=[utc(t) for t in r["missing"]],
    )


def report(state, db, now):
    feeds = state["feeds"]
    rows = state["rows"]
    fresh = bool(
        rows
        and 0 <= now - state["at"] < 18
        and feeds.online
        and 0 <= now - feeds.ws_seen < 25
        and feeds.system == "online"
    )
    runs = db.history(12)
    by_slot = {r["slot"]: r for r in runs}
    hour = int(now // 3600) * 3600
    # Give the worker its full 55-second capture window before marking a slot missed.
    expected = hour + 3300 if now - hour >= 3355 else hour - 300
    current = by_slot.get(hour + 3300)
    master = current or by_slot.get(expected)
    latest = next((r for r in runs if r["stage"] == "Hourly master"), None)
    base = master["slot"] - 3300 if master else expected - 3300
    slots = [base + 60 * m for m in STAGES]
    full = all(t in by_slot for t in slots) and all(
        by_slot[t]["prior"] == slots[i - 1]
        and not by_slot[t]["missing"]
        and not by_slot[t]["gap"]
        for i, t in enumerate(slots)
        if i
    )
    eligible = []
    if fresh:
        for r in rows:
            s = r["symbol"]
            f, b = r["f"], r["book"]
            active = feeds.books.get(s)
            if not (
                f
                and b
                and active
                and 0 <= now - f["end"] < 85
                and 0 <= now - b["at"] <= 25
                and 0 <= now - active["at"] <= 25
            ):
                continue
            eligible.append(r)
    result = dict(
        schema="atlas-brief-1",
        mode="paper",
        generated_utc=utc(now),
        scan_utc=utc(state["at"]) if state["at"] else None,
        market_status="fresh" if eligible else "unavailable",
        coverage={"tracked": len(rows), "fresh_candles_and_book": len(eligible)},
        last_master_utc=utc(latest["slot"]) if latest else None,
        master_status="missing" if not master else "complete" if full else "incomplete",
        master_cycle=[stage_summary(by_slot[t]) for t in slots if t in by_slot],
        current_hour=[
            stage_summary(r)
            for r in reversed(runs)
            if r["slot"] >= hour and r["slot"] not in slots
        ],
        live_setups=[],
        confirmed_master_candidates=[],
    )
    for r in eligible:
        if r["action"] not in ("WATCH", "PAPER BUY NOW"):
            continue
        s = r["symbol"]
        expires = min(
            state["at"] + 18,
            r["book"]["at"] + 25,
            r["f"]["end"] + 85,
            feeds.ws_seen + 25,
        )
        x = dict(
            symbol=s,
            action=r["action"],
            ask=r["book"]["ask"],
            pattern=r["kind"],
            points=r["points"],
            assessed=r["assessed"],
            factors=r["factors"],
            expires_utc=utc(expires),
            reasons=r["why"],
            blockers=r["blocks"],
        )
        if r["action"] == "PAPER BUY NOW" and r["plan"] and not r["blocks"]:
            x["levels"] = {k: r["plan"][k] for k in ("entry", "target", "stop", "rr")}
            if full and master and s in master["candidates"]:
                result["confirmed_master_candidates"].append(s)
        result["live_setups"].append(x)
    return result


def install(app, db, state, password):
    db.db.execute(
        "CREATE TABLE IF NOT EXISTS brief_access(id INTEGER PRIMARY KEY CHECK(id=1),digest BLOB NOT NULL)"
    )

    def digest():
        row = db.db.execute("SELECT digest FROM brief_access WHERE id=1").fetchone()
        return row[0] if row else None

    async def controls(request):
        if not password:
            raise web.HTTPForbidden()
        if request.method == "GET":
            return web.json_response({"enabled": bool(digest())})
        # Non-simple request header plus no CORS prevents cross-site form submissions.
        if (
            request.headers.get("X-Atlas-Control") != "brief"
            or request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"
        ):
            raise web.HTTPForbidden()
        with db.db:
            if request.method == "DELETE":
                db.db.execute("DELETE FROM brief_access")
                return web.json_response({"enabled": False})
            key = secrets.token_urlsafe(32)
            db.db.execute(
                "INSERT OR REPLACE INTO brief_access VALUES (1,?)",
                (hashlib.sha256(key.encode()).digest(),),
            )
        return web.json_response({"path": "/brief/" + key, "enabled": True})

    async def read(request):
        saved = digest()
        if (
            not password
            or not saved
            or not hmac.compare_digest(
                saved, hashlib.sha256(request.match_info["key"].encode()).digest()
            )
        ):
            return web.Response(status=404)
        return web.json_response(
            report(state, db, time.time()),
            dumps=encode,
            headers={
                "X-Robots-Tag": "noindex, nofollow, noarchive",
                "Cache-Control": "private, no-store",
            },
        )

    for method in ("GET", "POST", "DELETE"):
        app.router.add_route(method, "/api/brief-access", controls)
    app.router.add_get(
        "/brief/{key:[a-zA-Z0-9_-]{43}}", read, name="shared_brief", allow_head=False
    )
