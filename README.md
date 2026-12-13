# Long Tail Launch Radar (working name)

Risk radar for brand-new Solana pools: finds wallets that buy first and in sync, scores how engineered a launch looks.
Built for the CoinGecko API x Superteam "Long Tail" hackathon (Trading track), Dec 2026.

## How CoinGecko API is used
- `GET /onchain/networks/solana/new_pools` — feed of pools created in the last 48h (Demo key).
- `GET /onchain/networks/solana/pools/{pool}/trades` — last 300 trades per pool; first buyers, same-block bundles, early dumps.
- `GET /onchain/networks/solana/pools/{pool}/ohlcv/minute` — price chart on the dashboard.

## How Solana is used
Solana onchain data: pools, swaps and wallet addresses on Solana DEXes; optional funding-source trace of early wallets via Helius RPC.

## What it does
Every few minutes it pulls new Solana pools from CoinGecko, reads their first trades and flags launches where a small group of wallets bought first, bought together and dumped on everyone else. Each pool gets a 0–100 risk score with plain-English reasons; high scores go to a Telegram alert.

## Risk signals
- Early buyers' share of buy volume (first 30 unique buyers)
- Same-block bundles: 3+ wallets buying in one block
- Early dump ratio: how much the first buyers already sold
- Repeat snipers: wallets that are early on many new pools

## Built during the hackathon (from 1 Dec 2026)
TODO: list what is new vs. the older ClusterPulse scanner.

## Screenshots
TODO: 2–4 screenshots or GIFs of the dashboard and an alert.

## Live demo
TODO: dashboard link · demo video link

## Setup
    cp .env.example .env   # put your own keys in .env, never commit it
    python3 -m unittest discover -s tests -t .
    python3 -m radar.scan 2          # one-off scan, prints the top 10

Run 24/7 (systemd, needs sudo):

    bash deploy/install.sh           # scan loop + dashboard on 127.0.0.1:8090
    journalctl -u longtail-radar -f

Telegram alerts: create a bot with @BotFather, put TELEGRAM_BOT_TOKEN in .env, send /start to the bot,
run `python3 -m radar.tg` to get your chat id, put it in TELEGRAM_CHAT_ID, restart the service.

API budget: the loop checks each new pool once, rechecks hourly while it is under 2h old, and stops at
DAILY_CALL_BUDGET calls per day (default 1000). Pure Python standard library, no dependencies.

## Attribution
Data provided by CoinGecko (https://www.coingecko.com), shown on every screen that uses it, per the CoinGecko attribution guide.

## Limits
CoinGecko Demo key: last 300 trades per pool within 24h, no holders data. Scores are a heuristic, not financial advice.
