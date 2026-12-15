import sys, os, unittest, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timezone, timedelta
from radar import loop
from tests.test_cluster import tr
from tests.test_scan import mk


def fresh(items, minutes_ago=5):
    """shift fixture timestamps so the pool looks a few minutes old"""
    created = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    out = []
    for it in items:
        a = dict(it["attributes"])
        ts = datetime.fromisoformat(a["block_timestamp"].replace("Z", "+00:00"))
        a["block_timestamp"] = (created + (ts - datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc))).strftime("%Y-%m-%dT%H:%M:%SZ")
        out.append({"attributes": a})
    return out, created.strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeClient:
    def __init__(self):
        from tests.test_cluster import engineered, organic
        self.t1, self.c1 = fresh(engineered())
        self.t2, self.c2 = fresh(organic())
        self.calls = []

    def new_pools(self, network="solana", page=1):
        a, b = mk("P1", "RUG / SOL"), mk("P2", "OK / SOL")
        a["attributes"]["pool_created_at"], b["attributes"]["pool_created_at"] = self.c1, self.c2
        return {"data": [a, b]}

    def trades(self, pool, network="solana", min_usd=0):
        self.calls.append(pool)
        return {"data": self.t1 if pool == "P1" else self.t2}

    def ohlcv(self, pool, timeframe="minute", aggregate=1, network="solana", limit=300):
        return {"data": {"attributes": {"ohlcv_list": [[1, 1, 1, 1, 1.0, 5], [2, 1, 1, 1, 1.2, 5]]}}}


class T(unittest.TestCase):
    def test_pass_scores_and_rechecks_lazily(self):
        c, st = FakeClient(), {"pools": {}, "alerted": [], "calls": 0}
        out, calls = loop.one_pass(c, st)
        self.assertEqual([p["name"] for p in out["pools"]], ["RUG / SOL", "OK / SOL"])
        self.assertTrue(out["pools"][0]["ohlcv"])
        json.dumps(out, default=str)
        n = len(c.calls)
        loop.one_pass(c, st)          # second pass: pools not due yet, no trades calls
        self.assertEqual(len(c.calls), n)


class Budget(unittest.TestCase):
    def setUp(self):
        self.old = loop.MONTHLY_BUDGET, loop._minutes_left_in_month

    def tearDown(self):
        loop.MONTHLY_BUDGET, loop._minutes_left_in_month = self.old

    def test_budget_stops_calls(self):
        loop.MONTHLY_BUDGET = 2
        c, st = FakeClient(), {"pools": {}, "alerted": [], "calls": 0}
        _, calls = loop.one_pass(c, st)
        self.assertEqual(calls, 2)          # new_pools + one trades call

    def test_budget_is_spread_over_the_month(self):
        loop.MONTHLY_BUDGET = 100
        loop._minutes_left_in_month = lambda: 30 * 24 * 60     # 2160 passes left -> floor of 3 calls a pass
        c, st = FakeClient(), {"pools": {}, "alerted": [], "calls": 0}
        _, calls = loop.one_pass(c, st)
        self.assertEqual(calls, 3)          # new_pools + 2 trades, no call left for a chart
        loop._minutes_left_in_month = lambda: 10                 # last pass of the month spends what is left
        st2 = {"pools": {}, "alerted": [], "calls": 50, "month": loop._now().strftime("%Y-%m"), "month_calls": 50}
        _, calls = loop.one_pass(FakeClient(), st2)
        self.assertEqual(calls, 5)          # new_pools + 2 trades + 2 charts

    def test_existing_state_counts_past_calls_once(self):
        loop.MONTHLY_BUDGET = 2600
        st = {"pools": {}, "alerted": [], "calls": 2598}
        _, calls = loop.one_pass(FakeClient(), st)
        self.assertEqual(calls, 2)
        self.assertEqual(st["month_calls"], 2600)

    def test_fresh_chart_is_not_refetched(self):
        c, st = FakeClient(), {"pools": {}, "alerted": [], "calls": 0}
        loop.one_pass(c, st)
        for r in st["pools"].values():
            r["checked"] = 0                # force trades recheck, charts are still fresh
        _, calls = loop.one_pass(c, st)
        self.assertEqual(calls, 3)          # new_pools + 2 trades
