import unittest
from datetime import datetime, timedelta, timezone
from radar import cluster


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


if __name__ == "__main__":
    unittest.main()
