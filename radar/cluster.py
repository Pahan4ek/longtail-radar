"""Early-buyer cluster scoring from CoinGecko pool trades.

Input: list of trade items exactly as returned by /pools/{pool}/trades (data[]).
No holders endpoint on Demo, so the 'cluster' signal comes from who bought first,
how tightly they bought, and whether the same wallets keep showing up across launches.
"""
from collections import defaultdict
from datetime import datetime


def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def parse_trades(items):
    out = []
    for it in items:
        a = it["attributes"]
        if a.get("is_anomalous"):
            continue
        out.append({
            "wallet": a["tx_from_address"],
            "kind": a["kind"],
            "usd": float(a["volume_in_usd"] or 0),
            "block": int(a["block_number"]),
            "ts": _ts(a["block_timestamp"]),
            "tx": a["tx_hash"],
        })
    out.sort(key=lambda t: (t["block"], t["ts"]))
    return out


def early_buyers(trades, first_n=30):
    seen, res = set(), []
    for t in trades:
        if t["kind"] != "buy" or t["wallet"] in seen:
            continue
        seen.add(t["wallet"])
        res.append(t)
        if len(res) >= first_n:
            break
    return res


def same_block_groups(trades, min_size=3):
    """Buys from distinct wallets landing in one block -> likely bundled launch buys."""
    by_block = defaultdict(set)
    for t in trades:
        if t["kind"] == "buy":
            by_block[t["block"]].add(t["wallet"])
    return {b: w for b, w in by_block.items() if len(w) >= min_size}


def pool_metrics(trades, first_n=30):
    buys = [t for t in trades if t["kind"] == "buy"]
    sells = [t for t in trades if t["kind"] == "sell"]
    total_buy = sum(t["usd"] for t in buys) or 1e-9
    eb = early_buyers(trades, first_n)
    eb_wallets = {t["wallet"] for t in eb}
    eb_buy_usd = sum(t["usd"] for t in buys if t["wallet"] in eb_wallets)
    bundles = same_block_groups(trades)
    bundled_wallets = set().union(*bundles.values()) if bundles else set()
    eb_sell_usd = sum(t["usd"] for t in sells if t["wallet"] in eb_wallets)
    return {
        "n_trades": len(trades),
        "n_buyers": len({t["wallet"] for t in buys}),
        "early_wallets": sorted(eb_wallets),
        "early_share_of_buy_volume": eb_buy_usd / total_buy,
        "bundled_blocks": len(bundles),
        "bundled_wallets": sorted(bundled_wallets),
        "bundled_share_of_early": len(bundled_wallets & eb_wallets) / max(len(eb_wallets), 1),
        "early_dump_ratio": eb_sell_usd / max(eb_buy_usd, 1e-9),
        "buy_usd": sum(t["usd"] for t in buys),
        "sell_usd": sum(t["usd"] for t in sells),
    }


class RepeatTracker:
    """Wallets that are early buyers on many different new pools = serial sniper / farm cluster."""

    def __init__(self):
        self.seen = defaultdict(set)  # wallet -> set(pool)

    def add(self, pool, wallets):
        for w in wallets:
            self.seen[w].add(pool)

    def repeat_share(self, wallets, min_pools=3):
        if not wallets:
            return 0.0
        rep = [w for w in wallets if len(self.seen.get(w, ())) >= min_pools]
        return len(rep) / len(wallets)


def risk_score(m, repeat_share=0.0):
    """0..100, higher = more coordinated / more likely engineered launch. Weights are a first guess."""
    s = 0.0
    s += 35 * min(m["early_share_of_buy_volume"] / 0.8, 1.0)
    s += 25 * min(m["bundled_share_of_early"] / 0.5, 1.0)
    s += 20 * min(m["early_dump_ratio"] / 1.0, 1.0)
    s += 20 * min(repeat_share / 0.4, 1.0)
    reasons = []
    if m["early_share_of_buy_volume"] > 0.5:
        reasons.append(f"first buyers hold {m['early_share_of_buy_volume']:.0%} of buy volume")
    if m["bundled_blocks"]:
        reasons.append(f"{m['bundled_blocks']} blocks with 3+ wallets buying together")
    if m["early_dump_ratio"] > 0.5:
        reasons.append(f"early wallets already sold {m['early_dump_ratio']:.0%} of what they bought")
    if repeat_share > 0.2:
        reasons.append(f"{repeat_share:.0%} of early wallets are repeat snipers")
    return round(s, 1), reasons
