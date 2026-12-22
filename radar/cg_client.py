"""Thin CoinGecko onchain client (Demo key). Endpoints checked against docs.coingecko.com 2026-12-13."""
import os, time, json, urllib.request, urllib.parse

BASE = "https://api.coingecko.com/api/v3"


class CGClient:
    def __init__(self, api_key=None, min_interval=2.5, max_retries=5):
        self.key = api_key or os.environ.get("COINGECKO_DEMO_KEY", "")
        self.min_interval = min_interval  # Demo rate limit not published in docs; stay conservative
        self.max_retries = max_retries
        self._last = 0.0

    def _get(self, path, params=None):
        url = BASE + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        for attempt in range(self.max_retries):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            req = urllib.request.Request(url, headers={"accept": "application/json", "x-cg-demo-api-key": self.key})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code == 429 or e.code >= 500:
                    time.sleep(2 ** attempt * 3)
                    continue
                raise
        raise RuntimeError(f"gave up on {path}")

    # GET /onchain/networks/{network}/new_pools  (20/page, last 48h, page<=10 on Demo)
    def new_pools(self, network="solana", page=1):
        return self._get(f"/onchain/networks/{network}/new_pools",
                         {"include": "base_token,quote_token,dex", "page": page})

    # GET /onchain/networks/{network}/pools/{pool}/trades  (last 300 trades, 24h)
    def trades(self, pool, network="solana", min_usd=0):
        return self._get(f"/onchain/networks/{network}/pools/{pool}/trades",
                         {"trade_volume_in_usd_greater_than": min_usd})

    # GET /onchain/networks/{network}/pools/multi/{addresses}  (Demo: up to 30; unknown addresses are left out)
    def pools_multi(self, pools, network="solana"):
        return self._get(f"/onchain/networks/{network}/pools/multi/{','.join(pools)}")

    # GET /onchain/networks/{network}/pools/{pool}/ohlcv/{timeframe}
    def ohlcv(self, pool, timeframe="minute", aggregate=1, network="solana", limit=300):
        return self._get(f"/onchain/networks/{network}/pools/{pool}/ohlcv/{timeframe}",
                         {"aggregate": aggregate, "limit": limit})
