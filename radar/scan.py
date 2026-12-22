"""One scan pass: new Solana pools -> trades -> cluster metrics -> score. Writes JSON for the dashboard."""
import json, sys, time
from .cg_client import CGClient
from .cluster import parse_trades, pool_metrics, RepeatTracker, risk_score, status

# quote tokens we score: SOL (wrapped), USDC, USDT on Solana
QUOTES = {
    "So11111111111111111111111111111111111111112": "SOL",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "USDT",
}


def _rel_addr(pool, name):
    """relationships.<name>.data.id looks like '<network>_<address>'."""
    rid = (((pool.get("relationships") or {}).get(name) or {}).get("data") or {}).get("id") or ""
    return rid.split("_", 1)[1] if "_" in rid else rid


def scan(pages=2, out="scan.json", client=None):
    c = client or CGClient()
    tracker = RepeatTracker()
    rows = []
    for p in range(1, pages + 1):
        resp = c.new_pools("solana", page=p)
        print(f"page {p}: {len(resp.get('data', []))} new pools", flush=True)
        for pool in resp.get("data", []):
            a = pool["attributes"]
            quote = _rel_addr(pool, "quote_token")
            if quote and quote not in QUOTES:
                print(f"  skip {a.get('name')}: quote token is not SOL/USDC/USDT", flush=True)
                continue
            try:
                tr = parse_trades(c.trades(a["address"]).get("data", []))
            except Exception as e:  # keep scanning, show what broke
                print(f"  skip {a.get('name')}: {type(e).__name__}: {e}", flush=True)
                continue
            if not tr:
                continue
            m = pool_metrics(tr, a.get("pool_created_at"))
            tracker.add(a["address"], m["early_wallets"])
            dex = ((pool.get("relationships") or {}).get("dex") or {}).get("data") or {}
            rows.append({"pool": a["address"], "name": a["name"], "created": a["pool_created_at"],
                         "liq_usd": a.get("reserve_in_usd"), "fdv_usd": a.get("fdv_usd"),
                         "dex": dex.get("id"), "metrics": m})
    for r in rows:
        rs = tracker.repeat_share(r["metrics"]["early_wallets"])
        r["score"], r["reasons"] = risk_score(r["metrics"], rs)
        r["repeat_share"] = rs
        r["status"] = status(r["metrics"])
    rows.sort(key=lambda r: -(r["score"] if r["score"] is not None else -1))
    with open(out, "w") as f:
        json.dump({"generated_at": time.time(), "pools": rows}, f, indent=1, default=str)
    return rows


if __name__ == "__main__":
    rows = scan(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(f"scored {len(rows)} pools, top 10:")
    for r in rows[:10]:
        sc = "  n/a" if r["score"] is None else f'{r["score"]:5}'
        m = r["metrics"]
        print(f'{sc} | {r["name"][:24]:24} | {m["n_trades"]:3} tr {m["n_buyers"]:3} buyers | ' + "; ".join(r["reasons"]))
