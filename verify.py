"""Self-contained health check for an already running Atlas, via HTTPS or loopback."""

import base64, getpass, json, sys, urllib.request, urllib.parse


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8765"
p = urllib.parse.urlsplit(base)
if p.scheme != "https" and not (
    p.scheme == "http" and p.hostname in ["localhost", "127.0.0.1"]
):
    raise SystemExit("Use HTTPS for hosted checks")
password = getpass.getpass("Dashboard password (blank for local): ")
headers = (
    {
        "Authorization": "Basic "
        + base64.b64encode(("admin:" + password).encode()).decode()
    }
    if password
    else {}
)


def fetch(path):
    with urllib.request.build_opener(Direct).open(
        urllib.request.Request(base + path, headers=headers), timeout=25
    ) as res:
        return json.load(res)


d = fetch("/api/live")
j = fetch("/api/journal")
print(
    "Exchange:",
    d["system"],
    "connected:",
    d["connected"],
    "scan age:",
    round(d["now"] - d["asof"], 1),
)
print(
    "Markets:",
    len(d["rows"]),
    "books:",
    sum(bool(r["book"]) for r in d["rows"]),
    "usable histories:",
    sum(bool(r["f"]) for r in d["rows"]),
)
print(
    "Latest checks needing attention:",
    [k for k, v in j["health"].items() if not v["ok"]],
)
print("Records:", len(j["runs"]), "headlines:", len(j["news"]))
for x in j["runs"][:5]:
    print(x["stage"], x["summary"], "gap:", x["gap"])
if not d["connected"] or not any(r["book"] and r["f"] for r in d["rows"]):
    raise SystemExit("Collector not ready. Review System and retry after warmup.")
