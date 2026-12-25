"""24/7 loop: scan new Solana pools, keep a rolling state, write web/data/scan.json, alert on high scores.

Credit budget (Demo key, 10k calls a month): MONTHLY_CALL_BUDGET is spread evenly over every pass left in
the month. Each pass = SCAN_PAGES new_pools calls + 1 trades call per due pool + OHLCV for top pools whose
chart is older than RECHECK_MIN. A pool is re-checked at most every RECHECK_MIN and dropped after
MAX_AGE_H, so steady state is far below one call per pool per pass.
"""
import json, os, time, traceback
from datetime import datetime, timezone
from .cg_client import CGClient
from .cluster import parse_trades, pool_metrics, RepeatTracker, risk_score, forward_risk_score, status, MID_SCORE, MIN_BUYERS
from .scan import QUOTES, _rel_addr
from . import outcomes, tg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "web", "data")
STATE = os.path.join(ROOT, "state.json")

INTERVAL_MIN = float(os.environ.get("SCAN_INTERVAL_MIN", "20"))
PAGES = int(os.environ.get("SCAN_PAGES", "1"))
RECHECK_MIN = float(os.environ.get("RECHECK_MIN", "60"))
MAX_AGE_H = float(os.environ.get("MAX_AGE_H", "2"))
HISTORY_H = float(os.environ.get("HISTORY_H", "72"))
MIN_PASS_CALLS = int(os.environ.get("MIN_PASS_CALLS", "3"))
ALERT_SCORE = float(os.environ.get("ALERT_SCORE", "60"))
TOP_CHARTS = int(os.environ.get("TOP_CHARTS", "3"))
# CoinGecko Demo plan: 10k call credits a month (pricing page, Dec 2026). Keep headroom for manual runs.
MONTHLY_BUDGET = int(os.environ.get("MONTHLY_CALL_BUDGET", "9000"))
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "")


def _now():
    return datetime.now(timezone.utc)


def _minutes_left_in_month():
    n = _now()
    nxt = datetime(n.year + (n.month == 12), n.month % 12 + 1, 1, tzinfo=timezone.utc)
    return max(1, int((nxt - n).total_seconds() // 60))


def _age_h(created):
    try:
        return (_now() - datetime.fromisoformat(created.replace("Z", "+00:00"))).total_seconds() / 3600
    except Exception:
        return 0.0


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"pools": {}, "alerted": [], "calls": 0}


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, default=str)
    os.replace(tmp, path)


def one_pass(c, st):
    calls = 0
    now = time.time()
    today, month = _now().strftime("%Y-%m-%d"), _now().strftime("%Y-%m")
    if st.get("day") != today:
        st["day"], st["day_calls"] = today, 0
    if st.get("month") != month:
        # first run with this field: every call so far was made this month
        st["month_calls"] = st.get("calls", 0) if "month" not in st else 0
        st["month"] = month
    # spread what is left of the monthly budget evenly over the passes left this month,
    # so the dashboard never goes dark: a few calls every pass instead of a burst and then nothing
    passes_left = max(1, -(-_minutes_left_in_month() // INTERVAL_MIN))
    remaining = max(0, MONTHLY_BUDGET - st["month_calls"])
    pass_cap = min(remaining, max(MIN_PASS_CALLS, -(-remaining // passes_left)))
    trades_cap = pass_cap - 1 if pass_cap >= 3 else pass_cap   # keep one call for a price chart

    def budget_left(limit=None):
        return calls < (pass_cap if limit is None else limit)

    for p in range(1, PAGES + 1):
        if not budget_left():
            break
        resp = c.new_pools("solana", page=p); calls += 1
        for pool in resp.get("data", []):
            a = pool["attributes"]
            if _rel_addr(pool, "quote_token") not in QUOTES:
                continue
            rec = st["pools"].setdefault(a["address"], {"checked": 0})
            rec.update({"pool": a["address"], "name": a["name"], "created": a["pool_created_at"],
                        "liq_usd": a.get("reserve_in_usd"), "fdv_usd": a.get("fdv_usd"),
                        "price_change": a.get("price_change_percentage"), "volume_usd": a.get("volume_usd"),
                        "quote": QUOTES.get(_rel_addr(pool, "quote_token"))})
    # what happened to the launches scored about 24 hours ago
    batch = outcomes.due(st, now)
    if batch and budget_left():
        calls += 1
        try:
            outcomes.resolve(st, batch, c.pools_multi(batch).get("data", []), now)
        except Exception as e:
            print(f"outcomes: {type(e).__name__}: {e}", flush=True)
    outcomes.expire(st, now)
    # keep scored pools as history
    for addr in list(st["pools"]):
        age = _age_h(st["pools"][addr].get("created", ""))
        if age > HISTORY_H or (age > MAX_AGE_H and "metrics" not in st["pools"][addr]):
            del st["pools"][addr]
    due = [a for a, r in st["pools"].items()
           if now - r["checked"] >= RECHECK_MIN * 60 and _age_h(r.get("created", "")) <= MAX_AGE_H]
    due.sort(key=lambda a: (st["pools"][a]["checked"] > 0, _age_h(st["pools"][a].get("created", ""))))
    for addr in due:
        rec = st["pools"][addr]
        if not budget_left(trades_cap):
            break
        try:
            tr = parse_trades(c.trades(addr).get("data", [])); calls += 1
        except Exception as e:
            print(f"trades {rec.get('name')}: {type(e).__name__}: {e}", flush=True)
            continue
        rec["checked"] = now
        if tr:
            rec["metrics"] = pool_metrics(tr, rec.get("created"))
    # repeat snipers across everything we hold
    rt = RepeatTracker()
    for addr, rec in st["pools"].items():
        if "metrics" in rec:
            rt.add(addr, rec["metrics"]["early_wallets"])
    rows = []
    for rec in st["pools"].values():
        if "metrics" not in rec:
            continue
        rs = rt.repeat_share(rec["metrics"]["early_wallets"])
        rec["score"], rec["reasons"] = risk_score(rec["metrics"], rs)
        rec["repeat_share"] = rs
        rec["v3"] = forward_risk_score(rec["metrics"], rs)[0]   # shadow score: frozen with the forecast, not published
        rec["status"] = status(rec["metrics"])
        if rec["checked"] == now:          # only live forecasts, never backfilled
            outcomes.record(st, rec, now, ALERT_SCORE)
        rows.append(rec)
    rows.sort(key=lambda r: -(r["score"] if r["score"] is not None else -1))
    # charts for the top live pools
    live = [r for r in rows if _age_h(r.get("created", "")) <= MAX_AGE_H]
    for rec in live[:TOP_CHARTS]:
        if now - rec.get("ohlcv_at", 0) < RECHECK_MIN * 60:
            continue                                   # chart is fresh enough, save the call
        if not budget_left():
            break
        try:
            o = c.ohlcv(rec["pool"], "minute", aggregate=5, limit=72); calls += 1
            rec["ohlcv"] = o.get("data", {}).get("attributes", {}).get("ohlcv_list", [])
            rec["ohlcv_at"] = now
        except Exception as e:
            print(f"ohlcv {rec.get('name')}: {type(e).__name__}: {e}", flush=True)
    # alerts
    if tg.enabled():
        for rec in rows:
            if rec["score"] is not None and rec["score"] >= ALERT_SCORE and rec["pool"] not in st["alerted"]:
                try:
                    tg.send(tg.format_alert(rec, DASHBOARD_URL))
                    st["alerted"].append(rec["pool"])
                except Exception as e:
                    print(f"tg: {type(e).__name__}: {e}", flush=True)
        st["alerted"] = st["alerted"][-500:]
    st["calls"] = st.get("calls", 0) + calls
    st["day_calls"] += calls
    st["month_calls"] += calls
    out = {"generated_at": _now().isoformat(), "interval_min": INTERVAL_MIN, "alert_score": ALERT_SCORE,
           "mid_score": MID_SCORE, "min_buyers": MIN_BUYERS, "outcomes": outcomes.summary(st),
           "api_calls_total": st["calls"], "api_calls_today": st["day_calls"], "api_calls_month": st["month_calls"],
           "monthly_budget": MONTHLY_BUDGET, "pools": [{k: v for k, v in r.items() if k not in ("checked", "ohlcv_at", "v3")} for r in rows]}
    return out, calls


def main():
    os.makedirs(DATA, exist_ok=True)
    c = CGClient()
    while True:
        t0 = time.time()
        st = load_state()
        try:
            out, calls = one_pass(c, st)
            save_json(os.path.join(DATA, "scan.json"), out)
            save_json(STATE, st)
            print(f"{_now():%H:%M} pass ok: {len(out['pools'])} pools scored, {calls} calls", flush=True)
        except Exception:
            traceback.print_exc()
        time.sleep(max(30, INTERVAL_MIN * 60 - (time.time() - t0)))


if __name__ == "__main__":
    main()
