import json, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from radar import loop, outcomes as o
from tests.test_loop import FakeClient

H = 3600


def state(n=1, at=0, **kw):
    f = {"name": "A / SOL", "at": at, "score": 70, "level": "high", "price": 1.0, "liq": 1000.0, "rule": o.RULE_VERSION, "h1": {"change": 0.0, "hours": 1}}
    return {"forecasts": {f"P{i}": {**f, **kw} for i in range(n)}}


def item(addr, price="1", liq="1000", h6="900"):
    return {"attributes": {"address": addr, "base_token_price_usd": price, "reserve_in_usd": liq, "volume_usd": {"h6": h6}}}


class Judge(unittest.TestCase):
    def one(self, **kw):
        st = state()
        o.resolve(st, ["P0"], [item("P0", **kw)], 24 * H)
        return st["forecasts"]["P0"].get("outcome")

    def test_rules(self):
        self.assertFalse(self.one()["dead"])
        self.assertEqual(self.one(price="0.1")["why"], ["price"])
        self.assertEqual(self.one(liq="150")["why"], ["liquidity"])
        self.assertEqual(self.one(h6="49")["why"], ["activity"])

    def test_unknown_is_not_zero(self):
        self.assertFalse(self.one(liq=None)["dead"])
        self.assertIsNone(self.one(price=None, h6=None))


class Schedule(unittest.TestCase):
    def test_waits_for_window_and_batch(self):
        self.assertEqual(o.due(state(30), 23.9 * H), [])
        self.assertEqual(o.due(state(3), 24.5 * H), [])          # few pools: wait a little, save the call
        self.assertEqual(len(o.due(state(3), 26 * H)), 3)
        self.assertEqual(len(o.due(state(45), 24 * H)), 30)
        self.assertEqual(o.due(state(45), 31 * H), [])

    def test_missing_pool_is_retried_then_unresolved(self):
        st = state()
        o.resolve(st, ["P0"], [], 26 * H)
        self.assertNotIn("outcome", st["forecasts"]["P0"])
        o.expire(st, 31 * H)
        s = o.summary(st)
        self.assertEqual((s["unresolved"], s["pending"], s["all"]["n"]), (1, 0, 0))

    def test_summary_keeps_rule_versions_apart(self):
        st = state(2)
        st["forecasts"]["P1"]["rule"] = "old"
        o.resolve(st, ["P0", "P1"], [item("P0", h6="0"), item("P1")], 24 * H)
        s = o.summary(st)
        self.assertEqual((s["all"]["n"], s["all"]["dead"]), (1, 1))
        self.assertEqual((s["levels"]["high"]["n"], s["levels"]["mid"]["n"]), (1, 0))


class Early(unittest.TestCase):
    def test_one_hour_check(self):
        st = state(2)
        for f in st["forecasts"].values():
            del f["h1"]
        self.assertEqual(o.due(st, 0.9 * H), [])
        self.assertEqual(o.due(st, 1.1 * H), ["P0", "P1"])       # no waiting for a batch here
        o.resolve(st, ["P0", "P1"], [item("P0", price="0.5"), item("P1", price="2")], 1.1 * H)
        r = o.summary(st)["levels"]["high"]
        self.assertEqual((r["n_h1"], r["halved"], r["n"]), (2, 1, 0))
        self.assertEqual(o.due(st, 1.5 * H), [])                 # read once
        self.assertEqual(o.summary(st)["pending"], 2)            # still waiting for the day check

    def test_missed_hour_is_skipped_not_faked(self):
        st = state()
        del st["forecasts"]["P0"]["h1"]
        o.resolve(st, ["P0"], [item("P0", h6="0")], 25 * H)
        self.assertNotIn("h1", st["forecasts"]["P0"])
        self.assertTrue(st["forecasts"]["P0"]["outcome"]["dead"])


class InLoop(unittest.TestCase):
    def test_forecast_frozen_then_resolved(self):
        class C(FakeClient):
            def pools_multi(self, pools, network="solana"):
                self.multi = pools
                return {"data": [item(p, h6="0") for p in pools]}
        c, st = C(), {"pools": {}, "alerted": [], "calls": 0}
        out, _ = loop.one_pass(c, st)
        self.assertEqual({p["status"] for p in out["pools"]}, {"scored"})
        self.assertEqual(set(st["forecasts"]), {"P1", "P2"})
        self.assertTrue(st["forecasts"]["P1"]["price"])
        first = json.dumps(st["forecasts"])
        for r in st["pools"].values():
            r["checked"] = 0
        loop.one_pass(c, st)
        self.assertEqual(json.dumps(st["forecasts"]), first)      # a recheck never edits it
        for f in st["forecasts"].values():
            f["at"] -= 26.5 * H
        st = json.loads(json.dumps(st))                           # survives a restart
        out, _ = loop.one_pass(c, st)
        self.assertEqual(sorted(c.multi), ["P1", "P2"])
        self.assertEqual((out["outcomes"]["all"]["n"], out["outcomes"]["all"]["dead"]), (2, 2))

    def test_state_saved_by_the_old_version_still_loads(self):
        old = {"n_trades": 5, "n_buyers": 3, "early_k": 3, "early_wallets": ["a", "b", "c"], "early_share_of_buy_volume": 1.0,
               "bundled_blocks": 0, "bundled_share_of_early": 0.0, "early_dump_ratio": 1.0, "launch_visible": True, "confidence": 0.15}
        now = loop._now().isoformat()
        st = {"pools": {"X": {"checked": 1, "pool": "X", "name": "X / SOL", "created": now, "liq_usd": None, "metrics": old}},
              "alerted": [], "calls": 9}
        loop.MAX_AGE_H, keep = -1, loop.MAX_AGE_H                 # not due: only rescored
        try:
            out, _ = loop.one_pass(FakeClient(), st)
        finally:
            loop.MAX_AGE_H = keep
        x = next(p for p in out["pools"] if p["pool"] == "X")
        self.assertEqual((x["score"], x["status"]), (None, "thin"))
        self.assertNotIn("X", st.get("forecasts", {}))


if __name__ == "__main__":
    unittest.main()
