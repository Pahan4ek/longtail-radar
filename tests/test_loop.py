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
    def test_budget_stops_calls(self):
        old = loop.DAILY_BUDGET
        loop.DAILY_BUDGET = 2
        try:
            c, st = FakeClient(), {"pools": {}, "alerted": [], "calls": 0}
            _, calls = loop.one_pass(c, st)
            self.assertEqual(calls, 2)          # new_pools + one trades call
            self.assertEqual(len(c.calls), 1)
        finally:
            loop.DAILY_BUDGET = old


if __name__ == "__main__":
    unittest.main()
