import sys, os, unittest, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from radar.scan import scan
from tests.test_cluster import engineered, organic


class FakeClient:
    def new_pools(self, network="solana", page=1):
        mk = lambda addr, name: {"attributes": {"address": addr, "name": name, "pool_created_at": "2026-12-13T10:00:00Z",
                                                "reserve_in_usd": "1000", "fdv_usd": "5000"},
                                 "relationships": {"dex": {"data": {"id": "raydium"}}}}
        return {"data": [mk("P1", "RUG / SOL"), mk("P2", "OK / SOL"), {"attributes": {"address": "P3", "name": "BROKEN", "pool_created_at": "x"}}]}

    def trades(self, pool, network="solana", min_usd=0):
        if pool == "P3":
            raise RuntimeError("boom")
        return {"data": engineered() if pool == "P1" else organic()}


class T(unittest.TestCase):
    def test_scan_ranks_and_survives_errors(self):
        with tempfile.TemporaryDirectory() as d:
            rows = scan(pages=1, out=os.path.join(d, "s.json"), client=FakeClient())
        self.assertEqual([r["name"] for r in rows], ["RUG / SOL", "OK / SOL"])
        self.assertGreater(rows[0]["score"], rows[1]["score"])


if __name__ == "__main__":
    unittest.main()
