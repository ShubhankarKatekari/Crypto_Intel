"""Optional observations. Missing or expired data earns no assessed weight."""

import math, re
from datetime import datetime
from core import WEIGHTS

IDS = dict(pair.split(":") for pair in """
BTC:bitcoin ETH:ethereum ENA:ethena SYRUP:syrup XMR:monero POPCAT:popcat PEPE:pepe AAVE:aave TRX:tron RUNE:thorchain USELESS:useless-3 FWOG:fwog ONDO:ondo-finance BCH:bitcoin-cash XLM:stellar WLFI:world-liberty-financial AVAX:avalanche-2 SOL:solana BERA:berachain-bera HYPE:hyperliquid DOGE:dogecoin CAKE:pancakeswap-token ASTER:aster-2 SHIB:shiba-inu ETHFI:ether-fi XRP:ripple CRO:crypto-com-chain BNB:binancecoin PENGU:pudgy-penguins SPX:spx6900 ADA:cardano SUI:sui MOODENG:moo-deng WLD:worldcoin-wld ZEC:zcash DOT:polkadot BONK:bonk VIRTUAL:virtual-protocol TURBO:turbo TRUMP:official-trump UNI:uniswap LINK:chainlink TAO:bittensor STX:blockstack LTC:litecoin GRT:the-graph NEAR:near MNT:mantle ETC:ethereum-classic ARB:arbitrum TON:the-open-network DASH:dash KAS:kaspa FARTCOIN:fartcoin KAITO:kaito FET:fetch-ai ALGO:algorand VVV:venice-token EURC:euro-coin SOFID:sofiusd MON:monad
""".split())


def markets(data, now):
    out = {}
    for x in data:
        s = x["symbol"].upper()
        if IDS.get(s) != x["id"]:
            continue
        try:
            at = datetime.fromisoformat(
                x["last_updated"].replace("Z", "+00:00")
            ).timestamp()
            cap, volume, fdv = [
                float(x[k])
                for k in ("market_cap", "total_volume", "fully_diluted_valuation")
            ]
            if 0 <= now - at < 1800 and all(
                math.isfinite(y) and y > 0 for y in (cap, volume, fdv)
            ):
                out[s] = dict(at=at, cap=cap, volume=volume, fdv=fdv)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out


def contracts(data, now):
    at = datetime.fromisoformat(data["serverTime"].replace("Z", "+00:00")).timestamp()
    if not 0 <= now - at < 120:
        raise ValueError("Stale futures")
    out = {}
    for x in data["tickers"]:
        key = x["symbol"]
        if not (key.startswith("PF_") and key.endswith("USD")) or x.get("suspended"):
            continue
        s = key[3:-3]
        s = {"XBT": "BTC", "XDG": "DOGE"}.get(s, s)
        try:
            rate, oi = float(x["relativeFundingRate"]), float(x["openInterest"])
            if math.isfinite(rate) and math.isfinite(oi) and oi > 0:
                out[s] = dict(at=at, contract=key, funding=rate, oi=oi)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def enrich(r, fs, perps, now):
    f = r["factors"]
    g = r.get("aggregate")
    if g and 0 <= now - g["at"] < 1800 and g.get("fdv"):
        f["Fundamentals"] = 5 * sum(
            (
                g["cap"] >= 1e8,
                g["volume"] / g["cap"] >= 0.01,
                g["cap"] / g["fdv"] >= 0.5,
            )
        )
    valid = [x for x in fs.values() if x and 0 <= now - x["end"] < 85]
    if len(valid) * 2 >= len(fs) and all(fs.get(s) in valid for s in ["BTC", "ETH"]):
        breadth = sum(x["r60"] > 0 for x in valid) / len(valid)
        r["context"] = dict(breadth=breadth, count=len(valid))
        f["Market context"] = (
            3 * (fs["BTC"]["r60"] > 0)
            + 3 * (fs["ETH"]["r60"] > 0)
            + 4 * (breadth >= 0.55)
        )
    p = perps.get(r["symbol"])
    if p and 0 <= now - p["at"] < 120:
        r["perp"] = p
        f["Derivatives"] = 5 if abs(p["funding"]) <= 0.0001 else 0
    r["points"] = round(sum(x for x in f.values() if x is not None), 1)
    r["assessed"] = sum(WEIGHTS[k] for k, x in f.items() if x is not None)


def tags(n):
    title = n["title"]
    assets = [s for s in IDS if re.search(r"(?<!\w)" + s + r"(?!\w)", title)]
    for name, s in {
        "Bitcoin": "BTC",
        "Ethereum": "ETH",
        "Algorand": "ALGO",
        "Kaspa": "KAS",
        "Bittensor": "TAO",
        "Solana": "SOL",
    }.items():
        if n["source"] == name or re.search(r"\b" + name + r"\b", title, re.I):
            assets.append(s)
    topics = [
        topic
        for topic, pattern in [
            ("Security", "hack|exploit|breach|vulnerab"),
            ("Exchange", "listing|maintenance|deposit|withdraw"),
            ("Regulation", "lawsuit|regulat|enforcement"),
            ("Network", "upgrade|migration|fork"),
        ]
        if re.search(pattern, title, re.I)
    ]
    return sorted(set(assets)) + topics
