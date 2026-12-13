# Demo video script (target 2:30, hard limit 3:00)
Record screen + voice, or screen + English subtitles if you'd rather not talk.

**0:00–0:20 — Problem**
"New Solana pools launch every minute. A lot of them are rigged: a handful of wallets buy in the first block, wait for retail, and dump. By the time you see the chart, it's over."

**0:20–0:40 — What it is**
"Long Tail Launch Radar watches every new Solana pool through the CoinGecko API and gives each launch a risk score from 0 to 100, with the reasons in plain English."

**0:40–1:30 — Live dashboard** (show the dashboard)
- Scroll the list of fresh pools, sorted by score.
- Open one high-score pool: "Six wallets bought in the same block and took 90% of early buy volume. Five of them have already sold."
- Show the price chart from CoinGecko OHLCV next to the early-wallet table.
- Open one low-score pool for contrast: "Thirty different buyers, spread over many blocks. Looks organic."

**1:30–1:55 — Alert** (show Telegram)
"When a pool crosses the threshold, it lands in Telegram with the score and the reasons, so you see it before you ape."

**1:55–2:25 — How it works**
"CoinGecko new_pools gives the feed, pool trades give the first buyers, OHLCV gives the chart. On top of that I score bundles, early dumps and repeat snipers that show up across many launches. Everything is Solana onchain data, and it runs 24/7 on a small cloud server."

**2:25–2:40 — Close**
"Repo, setup and the live dashboard are in the links. Data provided by CoinGecko."
