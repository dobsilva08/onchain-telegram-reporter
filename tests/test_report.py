import unittest

from report_unified import build_asset_report


class ReportFormattingTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {
            "date": "07/12/2026",
            "fear_greed": {"value": 6, "classification": "Extreme Fear"},
            "btc_onchain": {"hashrate_eh": 985.27, "fee_medium": 1},
            "dominance": {"BTC": 54.41, "ETH": 12.0},
            "new_metrics": {
                "exchange_flows": {
                    "inflow_btc": 1200.0, "outflow_btc": 900.0, "netflow_btc": 300.0,
                    "inflow_ma7_btc": 1000.0, "reserve_btc": 2500000.0,
                    "reserve_change_7d_btc": -1000.0,
                    "observed_at": "2026-12-07", "reserve_observed_at": "2026-12-06",
                },
                "whale_activity": {
                    "tx_count_100_btc": 15, "tx_volume_100_btc": 5400.0,
                    "exchange_deposit_100_btc": 800.0, "exchange_whale_ratio": 0.82,
                    "top10_inflow_btc": 900.0, "total_inflow_btc": 1100.0,
                    "observed_at": "2026-12-07", "ratio_observed_at": "2026-12-07",
                },
                "miner_activity": {
                    "inflow_btc": 300.0, "outflow_btc": 200.0,
                    "netflow_btc": 100.0, "reserve_btc": 1800000.0,
                    "observed_at": "2026-12-07",
                },
                "valuation_profitability": {
                    "mvrv_zscore": -0.179, "sopr": 0.981467,
                    "sopr_7d": 0.967336, "mvrv_date": "2026-12-06",
                    "sopr_date": "2026-12-07",
                },
                "stablecoin_liquidity": {
                    "total_usd": 406520000000.0, "change_30d_pct": 2.57,
                    "date": "2026-12-07",
                },
            },
        }
        self.market = {
            "price": 90000, "volume_24h": 48520000000, "change_24h": 2.41,
            "change_7d": -17.97, "market_cap": 959060000000,
            "market_cap_rank": 1,
        }

    def test_btc_report_renders_onchain_metrics_and_dates(self):
        report = build_asset_report("BTC", self.market, self.snapshot)
        self.assertIn("Exchange Netflow 24h: <code>300.00 BTC</code>", report)
        self.assertIn("Exchange Whale Ratio: <code>0.820 (82.0%)</code>", report)
        self.assertIn("SOPR diário: <code>0.9815</code>", report)
        self.assertIn("Data da série: <code>2026-12-07</code>", report)

    def test_btc_report_shows_only_btc_network_metrics(self):
        report = build_asset_report("BTC", self.market, self.snapshot)
        self.assertIn("Hashrate BTC: <code>985.27 EH/s</code>", report)
        self.assertIn("Fee média BTC: <code>1 sat/vB</code>", report)
        self.assertIn("Sentimento global (Fear & Greed): <code>6/100</code>", report)

    def test_eth_report_never_reuses_btc_network_metrics(self):
        report = build_asset_report("ETH", self.market, self.snapshot)
        self.assertNotIn("Hashrate BTC", report)
        self.assertNotIn("sat/vB", report)
        self.assertIn("Gas Price Ethereum: <code>N/D Gwei</code>", report)
        self.assertIn("Sentimento global (Fear & Greed): <code>6/100</code>", report)
        self.assertNotIn("Exchange Netflow 24h", report)
        self.assertNotIn("Miner Flow", report)

    def test_sol_report_never_reuses_btc_network_metrics(self):
        report = build_asset_report("SOL", self.market, self.snapshot)
        self.assertNotIn("Hashrate BTC", report)
        self.assertNotIn("sat/vB", report)
        self.assertIn("TPS Solana: <code>N/D</code>", report)
        self.assertIn("Fee média Solana: <code>N/D SOL</code>", report)

    def test_missing_dominance_is_rendered_as_nd_without_percent(self):
        self.snapshot["dominance"]["SOL"] = None
        report = build_asset_report("SOL", self.market, self.snapshot)
        self.assertIn("Dominância: <code>N/D</code>", report)
        self.assertNotIn("Dominância: <code>N/D%", report)


if __name__ == "__main__":
    unittest.main()
