"""One scan pass: new Solana pools -> trades -> cluster metrics -> score. Writes JSON for the dashboard."""
import json, sys, time
from .cg_client import CGClient
from .cluster import parse_trades, pool_metrics, RepeatTracker, risk_score


def scan(pages=2, out="scan.json", client=None):
    c = client or CGClient()
    tracker = RepeatTracker()
    rows = []
    for p in range(1, pages + 1):
        resp = c.new_pools("solana", page=p)
        print(f"page {p}: {len(resp.get('data', []))} new pools", flush=True)
        for pool in resp.get("data", []):
            a = pool["attributes"]
            try:
                tr = parse_trades(c.trades(a["address"]).get("data", []))
            except Exception as e:  # keep scanning, show what broke
                print(f"  skip {a.get('name')}: {type(e).__name__}: {e}", flush=True)
                continue
            if not tr:
                continue
            m = pool_metrics(tr)
            tracker.add(a["address"], m["early_wallets"])
            dex = ((pool.get("relationships") or {}).get("dex") or {}).get("data") or {}
            rows.append({"pool": a["address"], "name": a["name"], "created": a["pool_created_at"],
                         "liq_usd": a.get("reserve_in_usd"), "fdv_usd": a.get("fdv_usd"),
                         "dex": dex.get("id"), "metrics": m})
    for r in rows:
        rs = tracker.repeat_share(r["metrics"]["early_wallets"])
        r["score"], r["reasons"] = risk_score(r["metrics"], rs)
        r["repeat_share"] = rs
    rows.sort(key=lambda r: -r["score"])
    with open(out, "w") as f:
        json.dump({"generated_at": time.time(), "pools": rows}, f, indent=1, default=str)
    return rows


if __name__ == "__main__":
    rows = scan(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(f"scored {len(rows)} pools, top 10:")
    for r in rows[:10]:
        print(f'{r["score"]:5} | {r["name"][:28]:28} | {r["metrics"]["n_trades"]:3} trades | ' + "; ".join(r["reasons"]))
