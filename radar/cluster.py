"""Early-buyer cluster scoring from CoinGecko pool trades.

Input: trade items as returned by /pools/{pool}/trades (data[]).
Demo key gives the last 300 trades within 24h and no holders, so the signal comes
from who bought first, whether they bought in the same blocks, whether they already
dumped, and whether the same wallets show up early on many launches.
"""
import math, os, statistics
from collections import defaultdict
from datetime import datetime

TRADES_CAP = 300          # Demo key returns at most this many trades
MIN_BUYERS = int(os.environ.get("MIN_BUYERS", "20"))  # below this there is not enough data for a score
MID_SCORE = 35            # from here a launch is no longer "no clear signals"
DUMP_FLOOR = 0.9          # early wallets sold this much of their tokens -> at least MID_SCORE
RULE_VERSION = "v2"       # bump on any change to the score, outcomes are kept per version
LAUNCH_GAP_MIN = 15        # first seen trade this long after pool creation = launch not visible


def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def parse_trades(items):
    out = []
    for it in items:
        a = it["attributes"]
        if a.get("is_anomalous"):
            continue
        # base-token amount: what a buy received / what a sell gave away
        amt = a.get("to_token_amount") if a["kind"] == "buy" else a.get("from_token_amount")
        out.append({
            "wallet": a["tx_from_address"],
            "kind": a["kind"],
            "tokens": float(amt or 0),
            "usd": float(a["volume_in_usd"] or 0),
            "block": int(a["block_number"]),
            "ts": _ts(a["block_timestamp"]),
            "tx": a["tx_hash"],
        })
    out.sort(key=lambda t: (t["block"], t["ts"]))
    return out


def first_buys(trades):
    """First buy of each wallet, in order."""
    seen, res = set(), []
    for t in trades:
        if t["kind"] == "buy" and t["wallet"] not in seen:
            seen.add(t["wallet"])
            res.append(t)
    return res


def early_k(n_buyers):
    """Early cohort = first 20% of buyers, at least 3, at most 30."""
    if n_buyers <= 3:
        return n_buyers
    return max(3, min(30, math.ceil(0.2 * n_buyers)))


def pool_metrics(trades, pool_created_at=None):
    buys = [t for t in trades if t["kind"] == "buy"]
    sells = [t for t in trades if t["kind"] == "sell"]
    fb = first_buys(trades)
    n_buyers = len(fb)
    k = early_k(n_buyers)
    early = fb[:k]
    early_wallets = {t["wallet"] for t in early}

    total_buy = sum(t["usd"] for t in buys)
    early_buy = sum(t["usd"] for t in buys if t["wallet"] in early_wallets)
    # dump ratio in tokens, not USD: selling higher than you bought is not >100% dumped
    early_tok_in = sum(t["tokens"] for t in buys if t["wallet"] in early_wallets)
    early_tok_out = sum(t["tokens"] for t in sells if t["wallet"] in early_wallets)

    # bundling only inside the launch cohort: 3+ early wallets whose first buy is in one block
    by_block = defaultdict(set)
    for t in early:
        by_block[t["block"]].add(t["wallet"])
    bundles = {b: w for b, w in by_block.items() if len(w) >= 3}
    bundled = set().union(*bundles.values()) if bundles else set()

    # can we actually see the launch?
    launch_visible = len(trades) < TRADES_CAP
    if launch_visible and pool_created_at and trades:
        gap = (trades[0]["ts"] - _ts(pool_created_at)).total_seconds() / 60
        launch_visible = gap <= LAUNCH_GAP_MIN

    # Dust-decoy resistant metrics: filter buyers with meaningful volume (10% of the median buyer, at least $5)
    buy_by_wallet = defaultdict(float)
    for t in buys:
        buy_by_wallet[t["wallet"]] += t["usd"]
    buyer_vols = sorted(buy_by_wallet.values())
    med_buy = statistics.median(buyer_vols) if buyer_vols else 0.0
    dust_floor = max(5.0, 0.1 * med_buy)
    real_fb = [t for t in fb if buy_by_wallet[t["wallet"]] >= dust_floor]
    rk = early_k(len(real_fb)) if real_fb else 0
    real_early_wallets = {t["wallet"] for t in real_fb[:rk]}
    real_early_buy = sum(t["usd"] for t in buys if t["wallet"] in real_early_wallets)
    real_early_share = real_early_buy / total_buy if total_buy else 0.0
    dust_decoy_share = 1.0 - (len(real_fb) / n_buyers) if n_buyers else 0.0

    # Top-5 buyer concentration regardless of entry order (catches dust-decoy early pushout)
    top5_buy_share = sum(buyer_vols[-5:]) / total_buy if total_buy else 0.0

    return {
        "n_trades": len(trades),
        "n_buyers": n_buyers,
        "early_k": k,
        "early_wallets": sorted(early_wallets),
        "early_share_of_buy_volume": early_buy / total_buy if total_buy else 0.0,
        "real_early_share_of_buy_volume": real_early_share,
        "dust_decoy_share": dust_decoy_share,
        "top5_buy_share": top5_buy_share,
        "bundled_blocks": len(bundles),
        "bundled_share_of_early": len(bundled) / k if k else 0.0,
        # capped: tokens can also arrive by transfer, outside the buys we see
        "early_dump_ratio": min(1.0, early_tok_out / early_tok_in) if early_tok_in else 0.0,
        "buy_usd": total_buy,
        "sell_usd": sum(t["usd"] for t in sells),
        "launch_visible": launch_visible,
        "last_price_usd": last_price(trades),
    }


def last_price(trades, n=5):
    """Median price of the last few trades, so one odd fill does not set the baseline."""
    p = [t["usd"] / t["tokens"] for t in trades[-n:] if t["tokens"] > 0 and t["usd"] > 0]
    return statistics.median(p) if p else None


def status(m):
    """scored | thin (too few buyers) | hidden (launch not in the visible trades)"""
    if not m["launch_visible"]:
        return "hidden"
    return "thin" if m["n_buyers"] < MIN_BUYERS else "scored"


class RepeatTracker:
    """Wallets early on many different new pools = serial sniper / farm cluster."""

    def __init__(self):
        self.seen = defaultdict(set)

    def add(self, pool, wallets):
        for w in wallets:
            self.seen[w].add(pool)

    def repeat_share(self, wallets, min_pools=3):
        if len(wallets) < 3:
            return 0.0
        rep = [w for w in wallets if len(self.seen.get(w, ())) >= min_pools]
        return len(rep) / len(wallets)


def _ramp(x, lo, hi):
    return max(0.0, min(1.0, (x - lo) / (hi - lo)))


def risk_score(m, repeat_share=0.0):
    """0..100, higher = more coordinated launch. Returns (score, reasons).
    Score is None when we cannot judge: launch not visible, or fewer than MIN_BUYERS buyers.
    Missing data is never turned into a low score."""
    st = status(m)
    if st == "hidden":
        return None, ["launch not in the visible trade window, not scored"]
    # first 20% of buyers would hold ~20% of buy volume if buying was spread evenly
    s = 35 * _ramp(m["early_share_of_buy_volume"], 0.3, 0.8)
    s += 25 * _ramp(m["bundled_share_of_early"], 0.0, 0.5)
    s += 20 * _ramp(m["early_dump_ratio"], 0.3, 1.0)
    s += 20 * _ramp(repeat_share, 0.1, 0.4)
    if m["early_dump_ratio"] >= DUMP_FLOOR:
        s = max(s, MID_SCORE)      # the early wallets are out: never "no clear signals"
    score = round(s, 1) if st == "scored" else None

    reasons = []
    if m["early_share_of_buy_volume"] > 0.5:
        reasons.append(f"first {m['early_k']} of {m['n_buyers']} buyers made {m['early_share_of_buy_volume']:.0%} of buy volume")
    if m["bundled_blocks"]:
        n = m['bundled_blocks']
        reasons.append(f"{n} launch block{'s' if n != 1 else ''} with 3+ wallets buying together")
    if m["early_dump_ratio"] > 0.5:
        reasons.append(f"early wallets already sold {m['early_dump_ratio']:.0%} of the tokens they bought")
    if repeat_share > 0.2:
        reasons.append(f"{repeat_share:.0%} of early wallets are repeat snipers")
    if st == "thin":
        n = m["n_buyers"]
        reasons.insert(0, f"not enough data: {n} buyer{'s' if n != 1 else ''}, {MIN_BUYERS} needed for a score")
    return score, reasons


def forward_risk_score(m, repeat_share=0.0):
    """v3 candidate, 0..100: risk that the price halves within an hour. Runs in the shadow, never shown.

    The weights were tuned on the same ~85 forecasts they were measured on, so that result proves little.
    radar/compare.py judges it on forecasts recorded afterwards.

    Separates *active unexited overhang* (early wallets still holding supply -> high future dump risk)
    from *already dumped* launches (price already crashed before poll). Also defeats Dust-Decoy Early
    Pushout by using max(early_share, real_early_share, top5_buy_share).
    """
    st = status(m)
    if st == "hidden":
        return None, ["launch not in the visible trade window, not scored"]
    eff_early = max(
        m.get("early_share_of_buy_volume", 0.0),
        m.get("real_early_share_of_buy_volume", 0.0),
        m.get("top5_buy_share", 0.0) * 0.9,
    )
    dump = m.get("early_dump_ratio", 0.0)
    overhang = eff_early * (1.0 - dump)
    upb = m.get("buy_usd", 0.0) / max(1, m.get("n_buyers", 1))
    s = 35.0 * _ramp(overhang, 0.10, 0.65)
    s += 30.0 * _ramp(repeat_share, 0.05, 0.35)
    s += 20.0 * (1.0 - _ramp(dump, 0.20, 0.95))
    s += 15.0 * (1.0 - _ramp(math.log10(max(10.0, upb)), 1.5, 3.3))
    if m.get("dust_decoy_share", 0.0) >= 0.30 and eff_early >= 0.50:
        s = min(100.0, s + 15.0)
    score = round(s, 1) if st == "scored" else None
    reasons = []
    if overhang >= 0.35:
        reasons.append(f"active supply overhang: early/top buyers hold {eff_early:.0%} and have only sold {dump:.0%}")
    if m.get("dust_decoy_share", 0.0) >= 0.30 and eff_early >= 0.50:
        reasons.append(f"dust-decoy dilution detected ({m['dust_decoy_share']:.0%} micro buyers before real volume)")
    if repeat_share > 0.15:
        reasons.append(f"{repeat_share:.0%} of early wallets are repeat snipers")
    if dump >= DUMP_FLOOR:
        reasons.append(f"already dumped ({dump:.0%} sold before poll; forward crash risk lower than unexited overhang)")
    return score, reasons
