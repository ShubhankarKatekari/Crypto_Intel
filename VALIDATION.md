# Validation record • 18 December 2026
## Studio interface

52 tests passed. BTC chart requests returned 720 completed candles at each of 1, 5, 15, 30, 60, 240 and 1440 minutes in a local live integration check. Desktop and mobile Chromium interaction checks used saved responses. They validate navigation and rendering, not forecast accuracy or exchange execution. No change was made to the hosted service.


## Coverage update

50 offline tests passed including SQLite reopen between all five scheduled stages. A 90-second local live run ended with 62 validated books, 26 continuous histories during backfill, 60 matched CoinGecko records, 54 perpetual tickers and 41 fresh secondary prices. These counts vary by minute. Futures trades were received. No liquidation event was required or confirmed. All three BLS feeds worked locally. Hosted access, full continuity, forward performance and Windows deployment remain unverified.

## Original baseline checks

- Clean Python 3.12 environment with aiohttp 3.14.5. The 41 offline tests cover reference math, continuous history, order-book integrity, positive and negative entry paths, timing, idempotency, paper exits, incomplete data, offline handling and HTTP authentication. TESTS.txt contains the run log. requirements.lock records the packages installed during this test.
- Live local integration with the public Kraken REST and WebSocket endpoints, news sources and a local password-protected HTTP server. One test saw 62 fresh order books and only eight complete consecutive histories at that instant, using a database copied from an earlier collection session. The counts vary during backfill and with actual activity. A fresh order book does not prove sufficient price history. The service also logged a previously unsupported XDG alias, corrected to DOGE for WebSocket v2. No brokerage account was connected.
- Chromium 138 headless, 1440 × 1000 and 390 × 844 CSS pixels. Verified authentication, page loading, search, ALGO selection, chart period control, expandable evidence and all six tabs, with no JS page errors or horizontal document overflow in the tested states. Original pages inspected visually. A clean database backup passed SQLite integrity checks.
- No Render deployment, paid services, external alerts or trade orders were created. Full uninterrupted hosted cycles, hosting resource capacity, actual fills, uptime and strategy profitability remain unverified.

## Replay findings

REPLAY_BROAD.json uses 40,799 closed Kraken minute bars across the 57 core symbols, ending December 18 at 05:35 UTC. Start times vary by market. The DOGE data came from a separate Kraken REST request. REPLAY_SAMPLE.json is a smaller, overlapping ten-asset check. Do not add these results together. The source market archive is not bundled. Replays on subsequent data will produce different results.

The broad run evaluated 16,267 candidate windows before exclusions. Of 408 pattern observations, 110 passed technical requirements and 46 passed modeled price checks. The simulation selected a single non-overlapping trade at a time, favoring higher modeled reward/risk when simultaneous. Both selected trades stopped out. The total was −$3.78 on two $100 simulated entries. Two quarter-hour windows passed, leading to one non-overlapping loss. No candidate passed at :55. Zero hourly trades give no hourly win-rate estimate. The ten-asset check had 14 qualifying windows and three non-overlapping losses totaling −$5.45. No qualifying holdout trades were available with the six-hour horizon. This is a short plumbing and adverse-outcome test. It does not establish a profitable strategy. Do not infer that changing the cadence improves expected returns.

The replay uses only features available at each completed minute, with a modeled next-open entry, 10 bps extra adverse impact per side, 5 bps slippage per side and 0.40% assumed fees per side. Same-bar ambiguity goes to the stop. The replay excludes noncontiguous windows. The 70/30 chronological split purges overlapping development labels. Historical order books, news timing, live ranking, exchange limitations and full account conditions are unavailable. The hourly and quarter-hour slices are time filters on the candle proxy. They do not reproduce actual live workflow execution. Returns use fixed trade notional and $2,000 simulated starting cash. Partial evidence points have no probabilistic interpretation.

## Forward research

    python replay.py data/atlas.db --horizon 360 > results.json

Alternatively, put one Kraken minute CSV per asset in a directory. Use BTCUSD_1.csv or XBTUSD_1.csv, ETHUSD_1.csv and matching ALTUSD_1.csv files. Rows contain epoch seconds, open, high, low, close, volume and optional trade count. Use aligned date ranges.

    python replay.py ./history --horizon 360 > report.json
    python -m pip install -r requirements-research.txt
    python replay.py ./history --horizon 360 --ml > research.json

Run large studies locally. The optional gradient boosting model estimates positive net outcome on eligible proxy windows and compares held-out Brier loss against a constant baseline. It abstains without enough examples. It has not been fitted to a sufficient real sample here and has no influence on current entries. Before relying on any signal, evaluate across volatile, rising, falling and sideways periods with a fresh holdout. Compare against holding cash, BTC and ETH, account for ongoing hosting costs and verify the real fee tier. A target of 3% is a filter, never an assumed result.

## Decision mechanics

- Core universe is inherited by symbol. Kraken's US filter cannot verify a specific account. Minute candles use a five-second close buffer, up to 301 continuous minutes of history and no inserted bars. REST excludes the unfinished final record. The REST repair queue is paced. Books require a valid CRC32 and a recent exchange timestamp. A broken feed or insufficient depth blocks a paper entry.
- Every eight seconds plus processing time, a fresh scan looks for range recovery, a 20-minute breakout or short-term acceleration. The rules in core.py are hypotheses. The range path requires at least two support tests separated by recovery. Benchmarks must match timestamps. An entry must clear two-sided depth, spread, fee, slippage, stop and upside checks. The source score retains all nine original weights, with unknowns left blank. The coverage build adds live context, token metrics and derivatives in evidence.py. See README.md. Price and volume factors can be correlated.
- Each UTC hour maps to the same minute offsets in Eastern time. At :00 discovery counts setups, :15 compares changes, :30 checks repeat observations and :45 summarizes execution readiness. At :55 the master rechecks current eligibility and ranks candidates using the prior observations. Missing intervals are marked. The engine never reconstructs old decisions from later prices. Master reports with missing quarters can still record a candidate and open a paper position if the present evidence qualifies. One simulated position maximum. Reports are observational records even when another position is open.
- The live ledger uses displayed ask depth and subsequent sampled bid depth. It can miss triggers between scans. Monitoring gaps above 60 seconds exclude a position from headline performance. A 3% one-hour rally review looks for early recorded signals in the first half and flags insufficient coverage. The separate pulse log records short qualifying episodes at scan cadence, including candidates that never reach a clock boundary.
- No server-side LLM, private account API, live trading, chat integration or automated retraining is present. The downloadable report is a manual handoff for this chat. The review and replay tools support further validation.

### Primary documentation
https://docs.kraken.com/api/docs/websocket-v2/book/
https://docs.kraken.com/api/docs/websocket-v2/ohlc/
https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/
https://docs.kraken.com/api/docs/rest-api/get-tradable-asset-pairs/
https://render.com/docs/blueprint-spec
https://render.com/docs/disks
https://render.com/pricing
https://www.coingecko.com/en/api/pricing
