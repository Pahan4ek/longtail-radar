"""Track record: what happens to a launch 1 hour and 24 hours after its first score.

The forecast (score, level, price, liquidity, rule version) is frozen the first time a pool gets a score
and is never edited. The pool is read again after 1 hour and after 24 hours, up to 30 pools per API call.

1 hour: did the price fall by half or more. This is the check that can tell the levels apart.
24 hours: is the pool dead. Nearly every new pool is (51 of 54 on 22 Dec 2026, on every level), so on its
own it says little about the score.

A pool counts as dead when any of these holds:
  price      at most 10% of the price at the forecast
  liquidity  at most 15% of the liquidity at the forecast (only if both are known)
  activity   less than $50 traded in the last 6 hours
Dead is a market outcome, not a scam label.
"""
from .cluster import MID_SCORE, RULE_VERSION
import statistics

EARLY_H, EARLY_LATE_H = 1, 2     # first check: 1 h after the score, not later than 2 h
HALVED = -0.5
WINDOW_H = 24
LATE_H = 30          # read later than this = not a 24 h outcome any more
BATCH = 30           # Demo plan limit for pools/multi
BATCH_MIN = 10       # wait for this many due pools, but not longer than BATCH_WAIT_H
BATCH_WAIT_H = 2
MIN_SAMPLE = 20      # no percentages below this
DEAD_PRICE, DEAD_LIQ, DEAD_VOL_H6 = 0.10, 0.15, 50.0
LEVELS = ("high", "mid", "low")


def _f(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def level(score, alert):
    return "high" if score >= alert else "mid" if score >= MID_SCORE else "low"


def record(st, rec, now, alert):
    fc = st.setdefault("forecasts", {})
    if rec.get("score") is None or rec["pool"] in fc:
        return
    fc[rec["pool"]] = {"name": rec["name"], "at": now, "score": rec["score"], "level": level(rec["score"], alert),
                       "price": rec["metrics"].get("last_price_usd"), "liq": _f(rec.get("liq_usd")),
                       "rule": RULE_VERSION, "v3": rec.get("v3")}


def _hours(f, now):
    return (now - f["at"]) / 3600


def due(st, now):
    """Pools to read in this pass: oldest first, one batch, only when it is worth a call."""
    fc = st.get("forecasts", {}).items()
    early = sorted((f["at"], a) for a, f in fc if _early_due(f, now))
    day = sorted((f["at"], a) for a, f in fc if _day_due(f, now))
    if not early and (not day or (len(day) < BATCH_MIN and (now - day[0][0]) / 3600 < WINDOW_H + BATCH_WAIT_H)):
        return []
    return [a for _, a in (early + day)[:BATCH]]        # a call is made anyway: fill it with day checks


def _early_due(f, now):
    return "h1" not in f and bool(f["price"]) and EARLY_H <= _hours(f, now) <= EARLY_LATE_H


def _day_due(f, now):
    return "outcome" not in f and WINDOW_H <= _hours(f, now) <= LATE_H


def judge(f, a):
    """Outcome for one pool from its current attributes, or None if nothing can be said."""
    price, liq = _f(a.get("base_token_price_usd")), _f(a.get("reserve_in_usd"))
    vol = _f((a.get("volume_usd") or {}).get("h6"))
    if vol is None and (price is None or not f["price"]):
        return None
    why = []
    if price is not None and f["price"] and price <= DEAD_PRICE * f["price"]:
        why.append("price")
    if liq is not None and f["liq"] and liq <= DEAD_LIQ * f["liq"]:
        why.append("liquidity")
    if vol is not None and vol < DEAD_VOL_H6:
        why.append("activity")
    return {"dead": bool(why), "why": why, "price": price, "liq": liq, "vol_h6": vol}


def resolve(st, asked, data, now):
    got = {p["attributes"]["address"]: p["attributes"] for p in data}
    for addr in asked:
        f = st["forecasts"][addr]
        if _early_due(f, now):
            price = _f(got.get(addr, {}).get("base_token_price_usd"))
            if price is not None:
                f["h1"] = {"change": round(price / f["price"] - 1, 4), "hours": round(_hours(f, now), 1)}
            continue
        o = judge(f, got[addr]) if addr in got else None
        if o:                                   # otherwise it stays due and is retried until LATE_H
            f["outcome"] = {**o, "hours": round(_hours(f, now), 1)}


def expire(st, now):
    for f in st.get("forecasts", {}).values():
        if "outcome" not in f and _hours(f, now) > LATE_H:
            f["outcome"] = {"dead": None, "why": ["unresolved"], "hours": round(_hours(f, now), 1)}


def summary(st):
    """Current rule version only. Unresolved pools are counted, never dropped silently."""
    fs = [f for f in st.get("forecasts", {}).values() if f["rule"] == RULE_VERSION]
    res = [f for f in fs if f.get("outcome", {}).get("dead") is not None]

    def row(keep):
        g = [f for f in res if keep(f)]
        h = [f["h1"]["change"] for f in fs if keep(f) and "h1" in f]
        return {"n": len(g), "dead": sum(f["outcome"]["dead"] for f in g), "n_h1": len(h),
                "halved": sum(c <= HALVED for c in h), "median_h1": round(statistics.median(h), 4) if h else None}
    return {"rule": RULE_VERSION, "window_h": WINDOW_H, "min_sample": MIN_SAMPLE,
            "since": min((f["at"] for f in fs), default=None),
            "pending": sum("outcome" not in f for f in fs),
            "unresolved": sum(f.get("outcome", {}).get("dead", 0) is None for f in fs),
            "all": row(lambda f: True), "levels": {k: row(lambda f, k=k: f["level"] == k) for k in LEVELS}}
