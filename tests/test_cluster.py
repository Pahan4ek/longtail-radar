import sys, os, unittest
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from radar.cluster import parse_trades, pool_metrics, RepeatTracker, risk_score, MID_SCORE

T0 = datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc)
CREATED = "2026-12-13T10:00:00Z"


def tr(wallet, kind, usd, block, anomalous=False, tokens=None):
    tokens = usd if tokens is None else tokens
    ts = (T0 + timedelta(seconds=(block - 100) * 0.4 + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"attributes": {"tx_from_address": wallet, "kind": kind, "volume_in_usd": str(usd),
                           "block_number": block, "block_timestamp": ts,
                           "tx_hash": f"tx{wallet}{block}{kind}", "is_anomalous": anomalous,
                           "to_token_amount": str(tokens) if kind == "buy" else "1",
                           "from_token_amount": str(tokens) if kind == "sell" else "1"}}


def engineered():
    t = [tr(f"S{i}", "buy", 500, 100) for i in range(6)]               # 6 wallets in the launch block
    t += [tr(f"R{i}", "buy", 20, 110 + i) for i in range(30)]          # retail after
    t += [tr(f"S{i}", "sell", 600, 150, tokens=500) for i in range(5)] # snipers dump all, at a profit
    t.append(tr("X", "buy", 99999, 105, anomalous=True))               # dropped
    return t


def organic():
    return [tr(f"W{i}", "buy", 50 + i, 100 + i) for i in range(30)] + \
           [tr(f"W{i}", "sell", 10, 140 + i) for i in range(3)]


def score(items, created=CREATED, repeat=0.0):
    return risk_score(pool_metrics(parse_trades(items), created), repeat)


class T(unittest.TestCase):
    def test_anomalous_dropped(self):
        self.assertNotIn("X", {t["wallet"] for t in parse_trades(engineered())})

    def test_early_share_not_trivially_full(self):
        m = pool_metrics(parse_trades(organic()), CREATED)
        self.assertEqual(m["early_k"], 6)
        self.assertLess(m["early_share_of_buy_volume"], 0.3)

    def test_engineered_scores_high(self):
        s, reasons = score(engineered())
        self.assertGreater(s, 70)
        self.assertTrue(any("together" in r for r in reasons))

    def test_organic_scores_low(self):
        s, _ = score(organic())
        self.assertLess(s, 20)

    def test_dump_ratio_in_tokens_and_capped(self):
        m = pool_metrics(parse_trades(engineered()), CREATED)
        self.assertLessEqual(m["early_dump_ratio"], 1.0)  # USD out > USD in, tokens equal
        self.assertGreater(m["early_dump_ratio"], 0.8)
        extra = [tr("A", "buy", 100, 100, tokens=100), tr("A", "sell", 300, 101, tokens=250)]
        self.assertEqual(pool_metrics(parse_trades(extra), CREATED)["early_dump_ratio"], 1.0)

    def test_thin_data_gets_no_score(self):
        thin = [tr("A", "buy", 500, 100), tr("B", "buy", 500, 100), tr("C", "buy", 10, 101),
                tr("A", "sell", 600, 105), tr("B", "sell", 600, 105)]
        s, reasons = score(thin)
        self.assertIsNone(s)                                   # no data is not low risk
        self.assertIn("not enough data: 3 buyers", reasons[0])
        self.assertTrue(any("already sold" in r for r in reasons))   # the facts stay visible

    def test_full_early_dump_is_never_low(self):
        # like SOLC on 22 Dec 2026: evenly spread buys, but the early wallets sold everything
        items = organic() + [tr(f"W{i}", "sell", 60, 145 + i, tokens=50 + i) for i in range(6)]
        s, _ = score(items)
        self.assertGreaterEqual(s, MID_SCORE)

    def test_last_price_ignores_one_odd_fill(self):
        t = [tr(f"W{i}", "buy", 10, 100 + i, tokens=1000) for i in range(6)] + [tr("Z", "buy", 10, 120, tokens=1)]
        self.assertAlmostEqual(pool_metrics(parse_trades(t), CREATED)["last_price_usd"], 0.01)

    def test_capped_window_not_scored(self):
        many = [tr(f"W{i}", "buy", 10, 100 + i) for i in range(300)]
        s, _ = score(many)
        self.assertIsNone(s)

    def test_launch_gap_not_scored(self):
        s, _ = score(engineered(), created="2026-12-13T08:00:00Z")
        self.assertIsNone(s)

    def test_repeat_tracker(self):
        rt = RepeatTracker()
        for p in "abc":
            rt.add(p, ["S1", "S2"])
        rt.add("a", ["N1"])
        self.assertAlmostEqual(rt.repeat_share(["S1", "S2", "N1", "N2"]), 0.5)
        self.assertEqual(rt.repeat_share(["S1", "S2"]), 0.0)  # too few wallets to judge


if __name__ == "__main__":
    unittest.main()
