import sys, os, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from radar.cluster import parse_trades, pool_metrics, RepeatTracker, risk_score


def tr(wallet, kind, usd, block, sec, anomalous=False):
    return {"attributes": {"tx_from_address": wallet, "kind": kind, "volume_in_usd": str(usd),
                           "block_number": block, "block_timestamp": f"2026-12-13T10:00:{sec:02d}Z",
                           "tx_hash": f"tx{wallet}{block}{kind}", "is_anomalous": anomalous}}


def engineered():
    t = [tr(f"S{i}", "buy", 500, 100, 1) for i in range(6)]          # 6 wallets same block
    t += [tr(f"R{i}", "buy", 20, 110 + i, 10 + i) for i in range(10)]  # retail later
    t += [tr(f"S{i}", "sell", 600, 130, 40) for i in range(5)]       # snipers dump
    t.append(tr("X", "buy", 99999, 105, 5, anomalous=True))           # dropped
    return t


def organic():
    return [tr(f"W{i}", "buy", 50 + i, 100 + i, i) for i in range(30)] + \
           [tr(f"W{i}", "sell", 10, 140 + i, 50) for i in range(3)]


class T(unittest.TestCase):
    def test_anomalous_dropped(self):
        self.assertNotIn("X", {t["wallet"] for t in parse_trades(engineered())})

    def test_engineered_scores_high(self):
        m = pool_metrics(parse_trades(engineered()), first_n=10)
        self.assertEqual(m["bundled_blocks"], 1)
        self.assertGreater(m["early_share_of_buy_volume"], 0.9)
        s, reasons = risk_score(m)
        self.assertGreater(s, 70)
        self.assertTrue(reasons)

    def test_organic_scores_low(self):
        m = pool_metrics(parse_trades(organic()), first_n=10)
        s, _ = risk_score(m)
        self.assertLess(s, 35)

    def test_repeat_tracker(self):
        rt = RepeatTracker()
        for p in "abc":
            rt.add(p, ["S1", "S2"])
        rt.add("a", ["N1"])
        self.assertAlmostEqual(rt.repeat_share(["S1", "S2", "N1", "N2"]), 0.5)


if __name__ == "__main__":
    unittest.main()
