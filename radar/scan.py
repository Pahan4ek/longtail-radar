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
        for pool in resp.get("data", []):
            a = pool["attributes"]
            tr = parse_trades(c.trades(a["address"]).get("data", []))
            if not tr:
                continue
            m = pool_metrics(tr)
            tracker.add(a["address"], m["early_wallets"])
            rows.append({"pool": a["address"], "name": a["name"], "created": a["pool_created_at"],
                         "liq_usd": a.get("reserve_in_usd"), "fdv_usd": a.get("fdv_usd"),
                         "dex": pool["relationships"]["dex"]["data"]["id"], "metrics": m})
    for r in rows:
        rs = tracker.repeat_share(r["metrics"]["early_wallets"])
        r["score"], r["reasons"] = risk_score(r["metrics"], rs)
        r["repeat_share"] = rs
    rows.sort(key=lambda r: -r["score"])
    with open(out, "w") as f:
        json.dump({"generated_at": time.time(), "pools": rows}, f, indent=1, default=str)
    return rows


if __name__ == "__main__":
    for r in scan(int(sys.argv[1]) if len(sys.argv) > 1 else 2)[:10]:
        print(r["score"], r["name"], r["reasons"])
