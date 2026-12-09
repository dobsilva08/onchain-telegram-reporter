# run_all.py
# Orquestrador principal - coleta + relatórios + envio Telegram com recibo por ativo.
import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta

from collector_unified import collect_all
from report_unified import generate_all_reports
from telegram_sender import send
from alerts_engine import detect_regime_change

EXPECTED_ASSETS = {"BTC", "ETH", "SOL"}


def calc_score(btc, fng):
    score = 50 + (btc.get("change_24h") or 0) * 2
    fng_value = fng.get("value")
    if fng_value is None:
        fng_value = 50
    score += (fng_value - 50) / 10
    return max(0, min(100, round(score)))


def calc_recommendation(score):
    if score >= 60:
        return "Acumular"
    if score <= 40:
        return "Reduzir"
    return "Manter"


def asset_from_report(report):
    first_line = report.splitlines()[0] if report else ""
    match = re.search(r"RELAT[ÓO]RIO\s+ON-CHAIN\s+(BTC|ETH|SOL)", first_line, re.IGNORECASE)
    return match.group(1).upper() if match else "UNKNOWN"


def write_delivery_receipt(records, errors):
    now = datetime.now(timezone.utc)
    brt = timezone(timedelta(hours=-3))
    delivered = {r["asset"] for r in records if r.get("status") == "DELIVERED" and r.get("message_id")}
    missing = sorted(EXPECTED_ASSETS - delivered)
    status = "DELIVERED" if not missing and not errors else "PARTIAL"
    receipt = {
        "schema_version": 2,
        "report": "onchain",
        "status": status,
        "expected_assets": sorted(EXPECTED_ASSETS),
        "delivered_assets": sorted(delivered),
        "missing_assets": missing,
        "messages": records,
        "errors": errors,
        "timestamp_utc": now.isoformat(),
        "date_brt": now.astimezone(brt).date().isoformat(),
        "run_id": os.getenv("GITHUB_RUN_ID"),
        "repository": os.getenv("GITHUB_REPOSITORY"),
    }
    os.makedirs("delivery", exist_ok=True)
    with open("delivery/receipt.json", "w", encoding="utf-8") as f:
        json.dump(receipt, f, ensure_ascii=False, indent=2)
    print(f"DELIVERY_RECEIPT status={status} delivered={sorted(delivered)} missing={missing}")
    return receipt


def main():
    print("[STEP 1] Coletando dados...")
    snapshot = collect_all()

    print("\n[STEP 2] Gerando relatórios com o snapshot coletado...")
    reports = generate_all_reports(snapshot)
    if not reports:
        raise RuntimeError("Nenhum relatório foi gerado; mercado vazio no snapshot.")

    print("\n[STEP 3] Enviando relatórios ao Telegram...")
    records, errors = [], []
    seen_assets = set()
    for asset_report in reports:
        asset = asset_from_report(asset_report)
        if asset not in EXPECTED_ASSETS:
            errors.append({"asset": asset, "error": "Relatório sem ativo reconhecido no cabeçalho."})
            continue
        if asset in seen_assets:
            errors.append({"asset": asset, "error": "Relatório duplicado gerado no mesmo run; segundo envio bloqueado."})
            continue
        seen_assets.add(asset)
        try:
            result = send(asset_report)
            message = (result or {}).get("result", {})
            message_id = message.get("message_id")
            if not (result or {}).get("ok") or not message_id:
                raise RuntimeError("Telegram não retornou confirmação válida/message_id.")
            records.append({
                "asset": asset,
                "status": "DELIVERED",
                "message_id": message_id,
                "chat_id": message.get("chat", {}).get("id"),
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            })
            print(f"  [OK] {asset} enviado; message_id={message_id}")
        except Exception as exc:
            # Network failures can be ambiguous: do not auto-resend because Telegram
            # may have accepted the message before the connection was reset.
            errors.append({"asset": asset, "error": str(exc), "delivery_state": "UNKNOWN"})
            records.append({
                "asset": asset,
                "status": "UNKNOWN",
                "message_id": None,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            })
            print(f"  [ERRO] {asset}: {exc}")

    receipt = write_delivery_receipt(records, errors)
    if receipt["status"] != "DELIVERED":
        raise RuntimeError(
            "Entrega principal parcial/indeterminada. Veja delivery/receipt.json; "
            "reenvio automático bloqueado para evitar duplicidade."
        )

    print("\n[STEP 4] Verificando alertas de regime...")
    market = snapshot.get("market", {})
    fng = snapshot.get("fear_greed", {})
    btc = market.get("BTC", {})
    score = calc_score(btc, fng)
    current_state = {
        "score": score,
        "recommendation": calc_recommendation(score),
        "date": snapshot["date"],
    }
    alerts = detect_regime_change(current_state)
    if alerts:
        print("\n[STEP 5] Enviando alertas de regime...")
        alert_body = "<b>ALERTA DE MUDANÇA DE REGIME</b>\n\n" + "\n".join(f"• {a}" for a in alerts)
        result = send(alert_body)
        if not (result or {}).get("ok") or not (result.get("result") or {}).get("message_id"):
            raise RuntimeError("Telegram não confirmou o alerta de regime.")
        print(f"  [OK] {len(alerts)} alerta(s) enviado(s)")

    print("\n[CONCLUÍDO] Pipeline executado com entrega integral confirmada!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        sys.exit(1)
