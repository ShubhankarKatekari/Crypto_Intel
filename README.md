# Atlas • Crypto Intelligence Engine 4.0

**Start here.** Atlas collects public market data, identifies setups in Kraken USD spot markets, and records paper decisions. It has no brokerage keys, order execution, emails, chat automations or paid AI calls. This clean rebuild uses a fresh database. Keep any older engine database separate.

## Deploy on Render

1. Extract the archive. Create an empty private GitHub repository. Upload the extracted contents so that `render.yaml`, `app.py`, `static/` and `tests/` sit directly at the repository root. Do not upload the ZIP, secrets or database files.
2. Sign in to https://dashboard.render.com and select **New → Blueprint**. Connect that repository and select its default branch. Review the resource list before applying. This Blueprint creates one paid Python web service with one 10 GB persistent disk at /var/data. It does not create a second worker or database.
3. The included compute plan is 0.5c-512mb. The expected base is $7 monthly plus $2.50 for 10 GB of storage on a free workspace. Additional outbound usage, workspace fees and taxes may apply. Check the price shown at checkout. Increase to 1c-2g only if memory or processing lag justifies the $25 compute charge. Render's free web services sleep and lack a persistent disk. For a temporary free preview, use a manual Python Web Service with the build and start commands below, omit DATA_DIR and create your own strong DASHBOARD_PASSWORD. Expect to lose history on restarts.
4. The build command is `pip install -r requirements.txt`. The start command is `python app.py`. Use one instance and one Python process. The Blueprint requests Python 3.12.16. If that patch is unavailable, use another supported Python 3.12 patch. The health route is /healthz. It checks scanner progress, even when Kraken is down.
5. The dashboard password is generated during deployment. Find DASHBOARD_PASSWORD in the service's Environment settings. Open the service's HTTPS URL and use username **admin**. Never paste the password in chat or commit it to GitHub. Only the liveness route is public.
6. Check System for exchange status, feed failures, disk capacity and time since last scan. Initial history loads gradually. Some markets may have no consecutive history. Forward progress should be visible within several minutes. You can run `python verify.py https://YOUR-SERVICE.onrender.com` locally with Python 3.12. It prompts privately for the password. The checker rejects redirects.
7. Verify the first complete quarter-hour chain and hourly master, then restart the service and confirm that earlier reports remain. Compare the current Kraken ask for several pairs with Atlas. Check CPU, RAM, error logs and disk growth under real load. No production deployment or charge has been made here.
8. In Hourly reports, download a master JSON after the first :55 observation. You can share this file in the existing conversation for review. No automatic ChatGPT integration is active. There is no unauthenticated report link.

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
| Coinbase Exchange public WebSocket | Secondary check for ten selected USD markets | None | $0 |
| CoinGecko Demo | Optional aggregate context for 19 mapped symbols every ~910 seconds | COINGECKO_DEMO_KEY | $0 under free quota |
| RSS and Atom | Fed, BLS, SEC, Kraken status, CoinDesk, Decrypt and project releases | None | $0 for public feeds |
| SQLite, Python, frontend | Local storage and analysis inside the web service | None | $0 |

Use public feeds within provider terms and quotas. Feed access may vary by region or provider. A failed feed is shown in System. Headlines are unverified, with separate publication and discovery times. No automated news sentiment, institutional order flow, derivatives or on-chain subscriptions are included. Optional scikit-learn is local and offline. No model API subscription is necessary.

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
