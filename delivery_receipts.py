"""Shared strict validation for Telegram delivery receipts."""

def validate_receipt(receipt, report, run_id, repository):
    if not isinstance(receipt, dict):
        return False
    if receipt.get("report") != report or receipt.get("status") != "DELIVERED":
        return False
    if receipt.get("run_id") != str(run_id) or receipt.get("repository") != repository:
        return False

    if report == "onchain":
        expected = {"BTC", "ETH", "SOL"}
        if receipt.get("schema_version") != 2:
            return False
        if set(receipt.get("expected_assets", [])) != expected:
            return False
        if receipt.get("errors"):
            return False
        delivered = {
            item.get("asset")
            for item in receipt.get("messages", [])
            if isinstance(item, dict)
            and item.get("status") == "DELIVERED"
            and isinstance(item.get("message_id"), int)
        }
        return delivered == expected

    if report == "btc-intelligence":
        return all((
            receipt.get("schema_version") == 2,
            receipt.get("text_sent") is True,
            isinstance(receipt.get("text_message_id"), int),
            receipt.get("photo_sent") is True,
            isinstance(receipt.get("photo_message_id"), int),
            isinstance(receipt.get("chart_bytes"), int) and receipt.get("chart_bytes") > 0,
            isinstance(receipt.get("chart_sha256"), str) and len(receipt["chart_sha256"]) == 64,
        ))
    return False
