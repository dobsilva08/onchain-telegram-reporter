import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import onchain_metrics as metrics


def point(day, **values):
    return {"t": day.isoformat(), **values}


class OnchainMetricsTests(unittest.TestCase):
    def test_exchange_flows_and_seven_day_average(self):
        today = datetime.now(timezone.utc).date()
        rows = [
            point(today - timedelta(days=i), exInBtc=10.0 + i, exOutBtc=4.0, exNetBtc=6.0 + i)
            for i in range(6, -1, -1)
        ]
        reserve_rows = [
            point(today - timedelta(days=8), exReserveBtc=500.0),
            point(today - timedelta(days=1), exReserveBtc=490.0),
        ]

        def fake_chart(metric_id, **kwargs):
            return {"series": rows if metric_id == "exchange-netflow" else reserve_rows}

        with patch.object(metrics, "_kote_chart", side_effect=fake_chart):
            result = metrics.fetch_exchange_metrics()

        self.assertEqual(result["inflow_btc"], 10.0)
        self.assertEqual(result["netflow_btc"], 6.0)
        self.assertAlmostEqual(result["inflow_ma7_btc"], 13.0)
        self.assertEqual(result["reserve_btc"], 490.0)
        self.assertEqual(result["reserve_change_7d_btc"], -10.0)

    def test_whale_fields_are_mapped_to_their_real_units(self):
        today = datetime.now(timezone.utc).date()
        data = {
            "whale-tx-volume": {"series": [point(today, whaleCnt100=12, whaleVol100=340.5)]},
            "whale-to-exchange": {"series": [point(today, whaleToExBtc=90.0)]},
            "exchange-whale-ratio": {"series": [point(today, whaleRatio=0.82, exInBtc=110, exTop10InBtc=90)]},
        }
        with patch.object(metrics, "_kote_chart", side_effect=lambda metric_id, **kwargs: data[metric_id]):
            result = metrics.fetch_whale_metrics()

        self.assertEqual(result["tx_count_100_btc"], 12.0)
        self.assertEqual(result["tx_volume_100_btc"], 340.5)
        self.assertEqual(result["exchange_deposit_100_btc"], 90.0)
        self.assertEqual(result["exchange_whale_ratio"], 0.82)

    def test_miner_fields(self):
        today = datetime.now(timezone.utc).date()
        payload = {"series": [point(today, minerInBtc=20, minerOutBtc=12, minerNetBtc=8, minerReserveBtc=1800000)]}
        with patch.object(metrics, "_kote_chart", return_value=payload):
            result = metrics.fetch_miner_metrics()
        self.assertEqual(result["netflow_btc"], 8.0)
        self.assertEqual(result["reserve_btc"], 1800000.0)

    def test_mvrv_and_sopr_precision_data(self):
        today = datetime.now(timezone.utc).date()
        mvrv = {"series": [point(today - timedelta(days=1), mvrvZ=-0.12)]}
        sopr = {"series": [point(today - timedelta(days=i), sopr=0.98 + i / 1000) for i in range(6, -1, -1)]}
        with patch.object(metrics, "_kote_chart", side_effect=lambda metric_id, **kwargs: mvrv if metric_id == "mvrv-z-score" else sopr):
            result = metrics.fetch_mvrv_sopr()
        self.assertEqual(result["mvrv_zscore"], -0.12)
        self.assertIsNotNone(result["sopr"])
        self.assertIsNotNone(result["sopr_7d"])


    def test_stablecoin_series_returns_observation_date_and_30d_change(self):
        today = datetime.now(timezone.utc).date()
        series = [
            {
                "date": int(datetime.combine(today - timedelta(days=30), datetime.min.time(), tzinfo=timezone.utc).timestamp()),
                "totalCirculating": {"USDT": 100.0, "USDC": 50.0},
            },
            {
                "date": int(datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc).timestamp()),
                "totalCirculating": {"USDT": 110.0, "USDC": 55.0},
            },
        ]
        with patch.object(metrics, "_get_json", return_value=series):
            result = metrics.fetch_stablecoin_liquidity()
        self.assertTrue(result["available"])
        self.assertEqual(result["date"], today.isoformat())
        self.assertAlmostEqual(result["total_usd"], 165.0)
        self.assertAlmostEqual(result["change_30d_pct"], 10.0)

    def test_stablecoin_stale_series_is_not_published(self):
        today = datetime.now(timezone.utc).date()
        old_day = today - timedelta(days=10)
        series = [{
            "date": int(datetime.combine(old_day, datetime.min.time(), tzinfo=timezone.utc).timestamp()),
            "totalCirculating": {"USDT": 100.0},
        }, {
            "date": int(datetime.combine(old_day + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc).timestamp()),
            "totalCirculating": {"USDT": 101.0},
        }]
        with patch.object(metrics, "_get_json", return_value=series):
            result = metrics.fetch_stablecoin_liquidity()
        self.assertFalse(result["available"])
        self.assertIsNone(result["total_usd"])

    def test_stablecoin_timestamp_accepts_iso_date(self):
        self.assertEqual(metrics._timestamp_date("2026-12-07T00:00:00Z"), "2026-12-07")
        self.assertEqual(metrics._timestamp_date(1796601600), "2026-12-07")


if __name__ == "__main__":
    unittest.main()
