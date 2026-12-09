import unittest

from delivery_receipts import validate_receipt


class DeliveryReceiptTests(unittest.TestCase):
    def test_principal_requires_all_three_assets_and_message_ids(self):
        receipt = {
            "schema_version": 2, "report": "onchain", "status": "DELIVERED",
            "expected_assets": ["BTC", "ETH", "SOL"],
            "messages": [
                {"asset": a, "status": "DELIVERED", "message_id": i}
                for i, a in enumerate(("BTC", "ETH", "SOL"), 100)
            ],
            "errors": [], "run_id": "123", "repository": "owner/repo",
        }
        self.assertTrue(validate_receipt(receipt, "onchain", "123", "owner/repo"))

    def test_principal_rejects_partial_delivery(self):
        receipt = {
            "schema_version": 2, "report": "onchain", "status": "DELIVERED",
            "expected_assets": ["BTC", "ETH", "SOL"],
            "messages": [{"asset": "BTC", "status": "DELIVERED", "message_id": 100}],
            "errors": [], "run_id": "123", "repository": "owner/repo",
        }
        self.assertFalse(validate_receipt(receipt, "onchain", "123", "owner/repo"))

    def test_btc_intelligence_requires_text_photo_and_hash(self):
        receipt = {
            "schema_version": 2, "report": "btc-intelligence", "status": "DELIVERED",
            "text_sent": True, "text_message_id": 10,
            "photo_sent": True, "photo_message_id": 11,
            "chart_bytes": 1024, "chart_sha256": "a" * 64,
            "run_id": "123", "repository": "owner/repo",
        }
        self.assertTrue(validate_receipt(receipt, "btc-intelligence", "123", "owner/repo"))
        receipt["photo_message_id"] = None
        self.assertFalse(validate_receipt(receipt, "btc-intelligence", "123", "owner/repo"))

    def test_btc_intelligence_rejects_partial_receipt(self):
        receipt = {
            "schema_version": 2, "report": "btc-intelligence", "status": "PARTIAL",
            "text_sent": False, "text_message_id": None,
            "photo_sent": True, "photo_message_id": 11,
            "chart_bytes": 1024, "chart_sha256": "a" * 64,
            "run_id": "123", "repository": "owner/repo",
        }
        self.assertFalse(validate_receipt(receipt, "btc-intelligence", "123", "owner/repo"))

    def test_rejects_wrong_run_or_repository(self):
        receipt = {
            "schema_version": 2, "report": "onchain", "status": "DELIVERED",
            "expected_assets": ["BTC", "ETH", "SOL"],
            "messages": [
                {"asset": a, "status": "DELIVERED", "message_id": i}
                for i, a in enumerate(("BTC", "ETH", "SOL"), 100)
            ],
            "errors": [], "run_id": "123", "repository": "owner/repo",
        }
        self.assertFalse(validate_receipt(receipt, "onchain", "999", "owner/repo"))


if __name__ == "__main__":
    unittest.main()
