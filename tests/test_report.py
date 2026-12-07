import unittest

from report_unified import build_asset_report
from collector_unified import (
    fetch_dominance, fetch_eth_network_metrics, fetch_sol_network_metrics,
    validate_network_metrics,
)
from unittest.mock import patch


class NetworkCollectorTests(unittest.TestCase):
    @patch("collector_unified._rpc_post")
    def test_eth_gas_price_and_simple_transfer_fee(self, mock_rpc):
        mock_rpc.return_value = hex(20_000_000_000)
        result = fetch_eth_network_metrics(2000)
        self.assertEqual(result["gas_price_gwei"], 20.0)
        self.assertEqual(result["simple_transfer_fee_usd"], 0.84)
        self.assertIsNone(result["burn_rate_eth"])

    @patch("collector_unified._rpc_post")
    def test_sol_tps_uses_weighted_recent_performance_samples(self, mock_rpc):
        mock_rpc.side_effect = [
            [
                {"numTransactions": 600, "samplePeriodSecs": 60},
                {"numTransactions": 900, "samplePeriodSecs": 60},
            ],
            [
                {"prioritizationFee": 0},
                {"prioritizationFee": 100},
                {"prioritizationFee": 200},
            ],
        ]
        result = fetch_sol_network_metrics()
        self.assertEqual(result["tps"], 12.5)
        self.assertIsNone(result["transactions_24h"])
        self.assertIsNone(result["avg_fee_sol"])
        self.assertEqual(result["priority_fee_micro_lamports_per_cu"], 100)


class NetworkValidationTests(unittest.TestCase):
    def test_valid_network_metrics_are_reported_with_source_and_timestamp(self):
        validation = validate_network_metrics({
            "ETH": {
                "gas_price_gwei": 18.5,
                "simple_transfer_fee_usd": 0.77,
                "source": "Ethereum JSON-RPC (eth_gasPrice)",
                "observed_at": "2026-12-07T23:00:00+00:00",
                "attempted_at": "2026-12-07T23:00:00+00:00",
            },
            "SOL": {
                "tps": 3200.0,
                "priority_fee_micro_lamports_per_cu": 12.0,
                "source": "Solana JSON-RPC",
                "observed_at": "2026-12-07T23:00:00+00:00",
            },
        })
        self.assertEqual(validation["ETH"]["status"], "OK")
        self.assertEqual(validation["ETH"]["metrics"]["gas_price_gwei"]["value"], 18.5)
        self.assertEqual(validation["ETH"]["metrics"]["gas_price_gwei"]["unit"], "Gwei")
        self.assertEqual(validation["ETH"]["observed_at"], "2026-12-07T23:00:00+00:00")
        self.assertEqual(validation["SOL"]["status"], "OK")

    def test_missing_metric_is_partial_and_rpc_failure_is_error(self):
        validation = validate_network_metrics({
            "ETH": {
                "gas_price_gwei": 20.0,
                "simple_transfer_fee_usd": None,
                "source": "Ethereum JSON-RPC",
                "observed_at": "2026-12-07T23:00:00+00:00",
            },
            "SOL": {
                "tps": None,
                "priority_fee_micro_lamports_per_cu": None,
                "source": "Solana JSON-RPC",
                "observed_at": None,
                "error": "RPC timeout",
            },
        })
        self.assertEqual(validation["ETH"]["status"], "PARTIAL")
        self.assertEqual(validation["ETH"]["metrics"]["simple_transfer_fee_usd"]["status"], "MISSING")
        self.assertEqual(validation["SOL"]["status"], "ERROR")
        self.assertEqual(validation["SOL"]["metrics"]["tps"]["status"], "ERROR")
        self.assertEqual(validation["SOL"]["error"], "RPC timeout")


class DominanceCollectorTests(unittest.TestCase):
    @patch("collector_unified.fetch_json")
    def test_sol_dominance_is_calculated_from_market_caps(self, mock_fetch):
        mock_fetch.return_value = {
            "data": {
                "market_cap_percentage": {"btc": 54.44, "eth": 10.07},
                "total_market_cap": {"usd": 2_000_000_000_000},
            }
        }
        market = {"SOL": {"market_cap": 100_000_000_000}}
        result = fetch_dominance(market)
        self.assertEqual(result["BTC"], 54.44)
        self.assertEqual(result["ETH"], 10.07)
        self.assertEqual(result["SOL"], 5.0)

    @patch("collector_unified.fetch_json")
    def test_missing_dominance_stays_none_instead_of_zero(self, mock_fetch):
        mock_fetch.return_value = {"data": {"market_cap_percentage": {}}}
        result = fetch_dominance({})
        self.assertIsNone(result["BTC"])
        self.assertIsNone(result["ETH"])
        self.assertIsNone(result["SOL"])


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
        self.assertIn("Fee prioritária mediana Solana: <code>N/D µ-lamports/CU</code>", report)

    def test_eth_report_shows_rpc_validation_source_and_collection_time(self):
        self.snapshot["network_metrics"] = {
            "ETH": {
                "gas_price_gwei": 18.5,
                "simple_transfer_fee_usd": 0.77,
                "source": "Ethereum JSON-RPC (eth_gasPrice)",
                "observed_at": "2026-12-07T23:00:00+00:00",
            }
        }
        self.snapshot["network_validation"] = {
            "ETH": {
                "status": "OK",
                "source": "Ethereum JSON-RPC (eth_gasPrice)",
                "observed_at": "2026-12-07T23:00:00+00:00",
            }
        }
        report = build_asset_report("ETH", self.market, self.snapshot)
        self.assertIn("Validação da coleta RPC: <code>OK</code>", report)
        self.assertIn("Ethereum JSON-RPC (eth_gasPrice)", report)
        self.assertIn("2026-12-07T23:00:00+00:00", report)

    def test_missing_dominance_is_rendered_as_nd_without_percent(self):
        self.snapshot["dominance"]["SOL"] = None
        report = build_asset_report("SOL", self.market, self.snapshot)
        self.assertIn("Dominância: <code>N/D</code>", report)
        self.assertNotIn("Dominância: <code>N/D%", report)


if __name__ == "__main__":
    unittest.main()
