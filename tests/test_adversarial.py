import unittest
from datetime import datetime, timedelta, timezone
from radar import cluster, compare, outcomes


class AdversarialLabTests(unittest.TestCase):
    def setUp(self):
        self.t0 = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)

    def _tr(self, w, kind, tokens, usd, block, sec, idx):
        return {
            "wallet": w, "kind": kind, "tokens": float(tokens), "usd": float(usd),
            "block": block, "ts": self.t0 + timedelta(seconds=sec), "tx": f"tx{idx}",
        }

    def test_dust_decoy_pushout_detected_by_v3(self):
        # 15 dust $1 decoy wallets enter first, then 5 snipers buy $2000 each -> v2 scores 0.0, v3 catches it!
        trades = [self._tr(f"dust{i}", "buy", 1, 1, 100 + i, i, i) for i in range(15)]
        trades += [self._tr(f"sniper{i}", "buy", 2000, 2000, 120 + i, 20 + i, 50 + i) for i in range(5)]
        trades += [self._tr(f"ret{i}", "buy", 100, 100, 130 + i, 30 + i, 100 + i) for i in range(15)]
        m = cluster.pool_metrics(trades, pool_created_at=self.t0.isoformat().replace("+00:00", "Z"))
        v2_score, _ = cluster.risk_score(m, repeat_share=0.0)
        v3_score, reasons = cluster.forward_risk_score(m, repeat_share=0.0)
        self.assertEqual(v2_score, 0.0)
        self.assertGreaterEqual(v3_score, 55.0)
        self.assertTrue(any("dust-decoy" in r for r in reasons))

    def test_v3_distinguishes_active_overhang_from_already_dumped(self):
        # Unexited snipers (overhang) must score higher for FORWARD 1h crash risk than already-dumped pool
        base = [self._tr(f"s{i}", "buy", 1000, 1000, 100, 1, i) for i in range(5)]
        base += [self._tr(f"r{i}", "buy", 100, 100, 105 + i, 5 + i, 100 + i) for i in range(20)]
        dumped = list(base) + [self._tr(f"s{i}", "sell", 1000, 1500, 130 + i, 40 + i, 200 + i) for i in range(5)]
        m_hold = cluster.pool_metrics(base, pool_created_at=self.t0.isoformat().replace("+00:00", "Z"))
        m_dump = cluster.pool_metrics(dumped, pool_created_at=self.t0.isoformat().replace("+00:00", "Z"))
        s_hold, _ = cluster.forward_risk_score(m_hold, repeat_share=0.3)
        s_dump, _ = cluster.forward_risk_score(m_dump, repeat_share=0.3)
        self.assertGreater(s_hold, s_dump + 25.0)

    def test_shadow_score_is_frozen_with_the_forecast(self):
        st, rec = {}, {"pool": "p", "name": "n", "score": 40.0, "v3": 70.0, "metrics": {}}
        outcomes.record(st, rec, 0, 60)
        outcomes.record(st, {**rec, "v3": 1.0}, 1, 60)
        self.assertEqual(st["forecasts"]["p"]["v3"], 70.0)
        self.assertNotIn("v3", outcomes.summary(st))

    def test_compare_ignores_old_forecasts_and_small_samples(self):
        f = lambda v2, v3, ch: {"score": v2, "v3": v3, "h1": {"change": ch}}
        old = {"score": 50, "h1": {"change": -0.9}}
        self.assertEqual(compare.compare({"forecasts": {"a": old, "b": f(1, 2, -0.9)}})["n"], 1)
        fc = {str(i): f(i % 7, (90 if i % 3 == 0 else 10) + i % 5, -0.9 if i % 3 == 0 else 0.1) for i in range(180)}
        r = compare.compare({"forecasts": fc}, rounds=100)
        self.assertEqual((r["v3"], r["verdict"]), (1.0, "v3 is better"))
        self.assertEqual(compare.compare({"forecasts": dict(list(fc.items())[:50])})["verdict"], "too early")


if __name__ == "__main__":
    unittest.main()
