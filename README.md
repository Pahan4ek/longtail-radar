# Long Tail Launch Radar

Risk radar for brand-new Solana pools. It finds wallets that buy first and in sync, then scores how engineered a launch looks, from 0 to 100, with the reasons in plain English.

Built for the CoinGecko API x Superteam "Long Tail" hackathon, Trading track, December 2026.

- **Live dashboard:** https://radar.dyor.guru
- **Repo:** https://github.com/Pahan4ek/longtail-radar
- **Demo video:** https://youtu.be/bem3guMqdWQ

## What it does
Every 20 minutes the radar pulls new Solana pools from CoinGecko, reads their first trades and flags launches where a small group of wallets bought first, bought together and dumped on everyone else. Each pool gets a risk score with reasons. Pools above the alert threshold go to Telegram once.

## Screenshots
Dashboard with reasons and a CoinGecko OHLCV sparkline. Newest launches come first by default; switch Sort to "Riskiest first" to rank by score:

![Dashboard](docs/dashboard.png)

Click a row to see the early wallets, each linked to Solscan:

![Early wallets](docs/early-wallets.png)

## How CoinGecko API is used
CoinGecko on-chain data is the only market data source (Demo key, `x-cg-demo-api-key` header).
- `GET /onchain/networks/solana/new_pools` (with `include=base_token,quote_token,dex`): the feed of fresh pools, their liquidity and token names.
- `GET /onchain/networks/solana/pools/{pool}/trades`: up to the last 300 trades of a pool. This gives the first buyers, same-block bundles and how much the early wallets already sold.
- `GET /onchain/networks/solana/pools/{pool}/ohlcv/minute`: the price sparkline for the top pools on the dashboard.

## How Solana is used
Everything it scores is Solana on-chain activity: pools on Solana DEXes, their swaps, block numbers and wallet addresses. Only SOL, USDC and USDT quoted pools are scored. Early wallets link to Solscan, pools link to GeckoTerminal.

## Risk signals
The early cohort is the first 20% of unique buyers (at least 3, at most 30).
- **Early share:** how much of all buy volume the early cohort made (up to 35 points).
- **Bundles:** blocks at launch where 3+ early wallets bought together (up to 25 points).
- **Early dump:** share of their tokens the early wallets already sold (up to 20 points).
- **Repeat snipers:** early wallets that were early on 3+ other new pools (up to 20 points).

The score is scaled down when a pool has fewer than 20 buyers ("thin data"). Pools whose launch is not visible in the last 300 trades are left unscored instead of guessed.

## Built during the hackathon (from 1 Dec 2026)
All code in this repo was written during the hackathon; the first commit is from 13 Dec 2026.
- CoinGecko on-chain client with rate limiting and retries
- Early-cohort scoring: early share, same-block bundles, early dump in token amounts, repeat snipers
- 24/7 scan loop that spreads the monthly API call budget evenly, so the dashboard keeps updating all month
- Web dashboard with filters, early-wallet drill-down and OHLCV sparklines
- Telegram alerts
- systemd installer and the live deployment at radar.dyor.guru

## Setup
Python 3, standard library only, no dependencies.

    git clone https://github.com/Pahan4ek/longtail-radar && cd longtail-radar
    cp .env.example .env      # put your own CoinGecko Demo key in .env, never commit it
    python3 -m unittest discover -s tests -t .
    python3 -m radar.scan 2   # one-off scan of 2 pages of new pools, prints the top 10

Run 24/7 on Linux with systemd (needs sudo):

    bash deploy/install.sh    # scan loop + dashboard on 127.0.0.1:8090
    journalctl -u longtail-radar -f

Put a reverse proxy (for example Caddy) in front of port 8090 for a public dashboard.

Telegram alerts: create a bot with @BotFather, put `TELEGRAM_BOT_TOKEN` in .env, send /start to the bot, run `python3 -m radar.tg` to get your chat id, put it in `TELEGRAM_CHAT_ID` and restart the service.

Settings in .env (defaults): `SCAN_INTERVAL_MIN=20`, `RECHECK_MIN=60`, `MAX_AGE_H=2`, `HISTORY_H=72`, `MIN_PASS_CALLS=3`, `ALERT_SCORE=60`, `TOP_CHARTS=3`, `MONTHLY_CALL_BUDGET=9000` (the Demo key allows 10,000 calls a month). Each new pool is checked once and rechecked at most hourly while it is under 2 hours old; scored pools stay on the dashboard for `HISTORY_H` hours. The loop divides what is left of the monthly budget by the passes left in the month, so every pass gets a few calls and the dashboard never goes dark. Price charts are refetched only when older than `RECHECK_MIN`.

## Attribution
Data provided by CoinGecko (https://www.coingecko.com). The dashboard footer says "Data provided by CoinGecko" and every Telegram alert ends with "Data: CoinGecko".

## Limits
CoinGecko Demo key: the last 300 trades per pool within 24 hours, no holder data. Scores are a heuristic, not financial advice.

## License
MIT, see [LICENSE](LICENSE).
