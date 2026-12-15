# Superteam Earn submission text (Long Tail, Trading track)

Fill in the video link, then paste. Nothing here is sent automatically.

**Project name:** Long Tail Launch Radar

**One-liner:** Risk radar for brand-new Solana pools: finds wallets that buy first, buy together and dump, and scores every launch 0–100 with plain-English reasons.

**Description:**
New Solana pools launch every minute, and many are engineered: a few wallets buy in the first blocks, wait for retail and dump. Long Tail Launch Radar pulls every new Solana pool from the CoinGecko on-chain API every 20 minutes, reads its first trades and scores the launch on four signals: how much of the buy volume the first buyers made, same-block bundles at launch, how much the early wallets already sold, and repeat snipers seen across many launches. Results go to a live dashboard with reasons, CoinGecko OHLCV sparklines and early wallets linked to Solscan, and high scores go to Telegram as alerts.

**How CoinGecko API is used:** new_pools for the feed, pool trades for first buyers, bundles and dumps, minute OHLCV for the dashboard charts. CoinGecko is the only market data source.

**How Solana is used:** all scored activity is Solana on-chain: pools, swaps, blocks and wallet addresses on Solana DEXes.

**Track:** Trading

**Links:**
- Live demo: https://radar.dyor.guru
- GitHub: https://github.com/Pahan4ek/longtail-radar
- Demo video: https://youtu.be/bem3guMqdWQ
