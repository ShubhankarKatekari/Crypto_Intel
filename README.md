# Atlas 4.0 Studio

This ZIP is a complete update from the original Atlas deployment. Skip the intermediate coverage ZIP. Use the bundled Update-Atlas.ps1 on Windows from a freshly extracted release. It targets ShubhankarKatekari/Crypto_Intel on main at 24abbba only, creates a separate temporary clone and pushes a single commit. It never force-pushes. Windows execution was not tested here. Existing configuration and database paths are unchanged.

## Start with Markets

Choose a symbol using Ctrl+K or ⌘K. Star a market and use the star above Market radar to filter. Saved stars belong to this browser. Click a sector to narrow the radar. Select a signal badge on the chart to read the decision. The dashboard polls, so check the scan timestamp. No current price means no valid quote.

1. Chart controls change the display only. Choose a bar length from one minute to one day. Drag to pan or pinch to zoom. Use Reset to restore the visible range. A chart ends at its last completed bar, while the ask changes between closes. The engine continues to use one-minute candles.
2. Select Indicators for volume, moving averages, volatility bands, rolling RSI, MACD and scanner levels. These are exploratory tools. EMA starts at the first observation or a seed mean depending on the study. Missing intervals reset calculations. Compare shows percent change since the earliest common close with BTC, or ETH when BTC is selected. Values use candle start timestamps in Eastern time. Daily candles follow UTC boundaries.
3. One-minute candles come from the local database. Higher intervals request up to 720 recent bars from Kraken on demand and share the REST rate limiter with history repair. Older history may be unavailable. Changing symbols or intervals rapidly can queue requests. Refresh retries the current chart.
4. The decision brief explains paper candidates and blockers. The active simulation has its own exit conditions. Paper exits depend on observed depth and may differ from the best bid. The exit planner estimates a separate hypothetical position using a typed entry, fees and slippage. It rounds only for display, does not persist entries or place orders, and cannot read your exchange balance.
5. System shows coverage and feed errors. A successful request does not establish historical continuity. If a service restart interrupts an hourly cycle, inspect the next full one. The four quarter-hour checks and hourly master run on the server. External messages and orders are disabled.

Charts use TradingView Lightweight Charts™ v5.4.0, Copyright (c) 2026 TradingView, Inc. https://www.tradingview.com/ . Inter, Lucide, Web3 Icons and chart assets are bundled locally. License notices are in licenses/.


**Start here.** Atlas collects public market data, identifies setups in Kraken USD spot markets, and records paper decisions. It has no brokerage keys, order execution, emails, chat automations or paid AI calls. This update reuses the original Atlas 4.0 database and existing Render disk. Keep unrelated engines separate.

## Update an existing 4.0 installation

Push the project contents to the existing main branch. Keep the same service, /var/data mount, DATA_DIR and dashboard password. There is no schema migration. Preserve any existing customizations. If automatic deployment is disabled use Manual Deploy → Deploy latest commit. Look for “Atlas 4.0 · Studio” under System, check that earlier reports are present and inspect the next complete hourly cycle. A restart can interrupt collection. Earlier records retain their original scores. Revert the update commit to roll back the code.

## First deployment only

1. Extract the archive. Create an empty private GitHub repository. Upload the extracted contents so that `render.yaml`, `app.py`, `static/` and `tests/` sit directly at the repository root. Do not upload the ZIP, secrets or database files.
2. Sign in to https://dashboard.render.com and select **New → Blueprint**. Connect that repository and select its default branch. Review the resource list before applying. This Blueprint creates one paid Python web service with one 10 GB persistent disk at /var/data. It does not create a second worker or database.
3. The included compute plan is 0.5c-512mb. The expected base is $7 monthly plus $2.50 for 10 GB of storage on a free workspace. Additional outbound usage, workspace fees and taxes may apply. Check the price shown at checkout. Increase to 1c-2g only if memory or processing lag justifies the $25 compute charge. Render's free web services sleep and lack a persistent disk. For a temporary free preview, use a manual Python Web Service with the build and start commands below, omit DATA_DIR and create your own strong DASHBOARD_PASSWORD. Expect to lose history on restarts.
4. The build command is `pip install -r requirements.txt`. The start command is `python app.py`. Use one instance and one Python process. The Blueprint requests Python 3.12.16. If that patch is unavailable, use another supported Python 3.12 patch. The health route is /healthz. It checks scanner progress, even when Kraken is down.
5. The dashboard password is generated during deployment. Find DASHBOARD_PASSWORD in the service's Environment settings. Open the service's HTTPS URL and use username **admin**. Never paste the password in chat or commit it to GitHub. The liveness route is public. Optional limited report sharing is described in WORKFLOW.md.
6. Check System for exchange status, feed failures, disk capacity and time since last scan. Initial history loads gradually. Some markets may have no consecutive history. Forward progress should be visible within several minutes. You can run `python verify.py https://YOUR-SERVICE.onrender.com` locally with Python 3.12. It prompts privately for the password. The checker rejects redirects.
7. Verify the first complete quarter-hour chain and hourly master, then restart the service and confirm that earlier reports remain. Compare the current Kraken ask for several pairs with Atlas. Check CPU, RAM, error logs and disk growth under real load. No production deployment or charge has been made here.
8. In Hourly reports, download a master JSON after the first :55 observation. You can share this file in the existing conversation for review. No automatic ChatGPT integration is active. See WORKFLOW.md for optional read-only links.

### Windows / PowerShell alternative for GitHub
Run these inside the extracted folder after creating an empty private repository. Replace YOUR-ACCOUNT and YOUR-REPO. Use a fresh folder so an existing remote isn't changed.

    git init -b main
    git add .
    git status
    git commit -m "Atlas crypto intelligence 4.0"
    git remote add origin https://github.com/YOUR-ACCOUNT/YOUR-REPO.git
    git push -u origin main

### Local preview
With Python 3.12 installed, Windows users can run Start.cmd. On macOS or Linux:

    python3.12 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    python app.py

Open http://127.0.0.1:8765. Local access defaults to loopback. The presence of PORT or RENDER enables hosting and requires a password of at least 16 characters. Do not expose the local HTTP endpoint over the internet. Use Render HTTPS. The optional Dockerfile uses /data and needs a writable volume for user atlas and a DASHBOARD_PASSWORD. Docker and the Windows launcher have not been run in this build environment.

## Inputs and recurring costs

| Input | What it supplies | Required key | Added base cost |
|---|---|---|---|
| Kraken public REST | US-filtered AssetPairs, rolling ticker, 1-minute OHLC backfill | None | $0 |
| Kraken WebSocket v2 | Trades, OHLC, exchange state and checksum-verified top ten levels | None | $0 |
| Coinbase Exchange public WebSocket | Discovers online USD markets, falls back to ten symbols on discovery failure | None | $0 |
| Kraken Futures public REST and WebSocket | Perpetual tickers and observed liquidation trades | None | $0 |
| CoinGecko | Matched IDs and symbols every ~910 seconds | Optional COINGECKO_DEMO_KEY | $0 under free quota |
| RSS and Atom | Fed, BLS, SEC, Kraken status, CoinDesk, Decrypt and project releases | None | $0 for public feeds |
| SQLite, Python, frontend | Local storage and analysis inside the web service | None | $0 |

Use public feeds within provider terms and quotas. Feed access may vary by region or provider. A failed feed is shown in System. Headlines are unverified, with separate publication and discovery times. No automated news sentiment, institutional order flow or on-chain subscriptions are included. Optional scikit-learn is local and offline. No model API subscription is necessary.

## Configuration

Set environment values in Render, then deploy. Do not change assumptions partway through an evaluation without recording when they changed. Existing paper positions retain their original fee and slippage assumptions.

| Variable | Default | Meaning |
|---|---:|---|
| TAKER_FEE | 0.004 | Assumed 0.40% each side. Verify your actual Kraken Pro tier and market before testing. 0.003 means 0.30%. |
| SLIPPAGE_BPS | 5 | Additional adverse price impact per side in basis points |
| PAPER_USD | 100 | Fixed hypothetical amount including entry costs, no real portfolio access |
| TARGET_NET_PCT | 3 | Required modeled net gain, not a prediction |
| MIN_RR | 1.5 | Minimum ratio of modeled gain to modeled stop loss |
| HORIZON_MIN | 360 | Maximum intended observation period |
| EXTRA_PAIRS | 5 | Up to 30 additional active USD pairs selected by 24h turnover at startup |
| DATA_DIR | ./data | Render overrides with /var/data |
| OFFLINE | unset | Set 1 for connectivity-failure checks, with no live collection |

## How to use the dashboard

- **Markets** ranks current setups by action, number of blockers, evidence points and symbol. Click any asset or tap a row on a phone. Change chart period and drag or point to see the corresponding closed minute price. Chart breaks represent missing bars. The large price is the visible ask or a labeled last trade. The chart and changes use closed candles.
- **Hourly reports** retain history with timestamps, previous records, missing stages and earlier candidates that have expired. The master uses the number of previous developing observations as its primary ranking criterion and breaks ties using modeled reward/risk. It cannot revive an expired setup.
- **Performance** displays the latest 200 simulated positions, short-lived candidates, missed moves and average price changes by prior action after 1, 4, 12, 24 and 48 hours. Missing endpoints and observation gaps are visible. Historical classification returns are gross market changes. Tracked paper fills include the configured costs.
- **News** provides searchable links. **System** includes per-source diagnostics. **Guide** explains the signal terms.
- Reports persist on disk. Atlas records observations internally even when the dashboard is closed. There are no external notifications.

## Backup and maintenance

Run `python backup.py` in the service shell. It uses the SQLite online backup API and checks integrity. Copy the resulting backup to secure independent storage and remove unneeded copies. For recovery, stop the collector, preserve the existing directory separately, and restore a verified backup as atlas.db in an empty data directory. Never copy just the main file of a running WAL database. One disk is a single point of failure. Monitor disk usage. Closed minute history is retained for 60 days, sampled signals 14 days, workflow reports, pulse records and headlines 90 days. Paper trades and historical rally audits persist. Deleting rows frees reusable database pages and may not shrink the file. A sustained load test on the selected Render plan is outstanding.

See VALIDATION.md for measured results, boundaries of each test, and research instructions.


## Reading the new data

These thresholds are configurable in evidence.py and are uncalibrated research defaults. The technical entry rules remain separate. The 15 fundamental points measure token size, turnover and dilution proxies only. Each contributes five at $100M cap, 1% daily turnover and 50% cap to fully diluted valuation respectively. Market context uses matched hour returns of BTC and ETH (three points per positive benchmark) and breadth (four at 55% positive), only with both benchmarks and at least half the markets available. An active Kraken linear perpetual with positive open interest earns five if absolute relative funding is at most 0.01%. Missing factors stay blank. Scores are neither probabilities nor a promise of returns. Replay does not reconstruct these external factors.

Funding and open interest expire after 120 seconds. Liquidations are observations during this process only, capped at 100 displayed in the last hour. There is no historical catch-up. CoinGecko data expires after 30 minutes. Missing or ambiguous asset matches remain blank. If public access is rate limited, set COINGECKO_DEMO_KEY in Render. Public API availability varies by region.

System lists the missing minutes and recent availability. A prior intact window within three hours is for review only. Atlas never fabricates candles. The last 100 transient episodes in the past day show close changes at the end of the 15th and 60th full minutes after the detection minute. These are gross price comparisons against the modeled entry. Missing closes produce a gap. Headline tags are keyword clues and have no trading weight. BLS CPI and jobs poll independently of the general feed.
