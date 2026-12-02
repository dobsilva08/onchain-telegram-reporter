# telegram_sender.py
# Envia mensagens para o Telegram via Bot API e valida o retorno.

import os
import requests
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def _record_delivery(method, result, report_key=None):
    if not isinstance(result, dict) or not result.get('ok'):
        return
    item = {
        'method': method,
        'report_key': report_key or os.getenv('REPORT_ASSET') or 'unclassified',
        'message_id': (result.get('result') or {}).get('message_id', (result.get('result') or {}).get('file_id')),
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'date_brt': datetime.now(ZoneInfo('America/Sao_Paulo')).date().isoformat(),
        'run_id': os.getenv('GITHUB_RUN_ID'),
        'repository': os.getenv('GITHUB_REPOSITORY'),
    }
    os.makedirs('delivery', exist_ok=True)
    with open('delivery/telegram-delivery.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps(item, ensure_ascii=False) + '\\n')


def send(message: str, parse_mode: str = "HTML", report_key: str = None):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN não definido nos secrets do GitHub")
    if not chat_id:
        raise RuntimeError("TELEGRAM_CHAT_ID não definido nos secrets do GitHub")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    if len(message) > 4096:
        message = message[:4090] + "\n[...]"
    payload = {"chat_id": chat_id, "text": message, "parse_mode": parse_mode, "disable_web_page_preview": True}

    try:
        response = requests.post(url, json=payload, timeout=30)
        response.raise_for_status()
        result = response.json()
    except requests.RequestException as exc:
        raise RuntimeError(f"Falha de conexão/API Telegram: {exc}") from exc
    except ValueError as exc:
        raise RuntimeError("Telegram retornou resposta não-JSON.") from exc

    if not result.get("ok"):
        raise RuntimeError(f"Telegram não confirmou envio: {result}")
    _record_delivery('sendMessage', result, report_key)
    return result


def send_photo(image_path: str, caption: str = "", report_key: str = None):
    token=os.getenv("TELEGRAM_BOT_TOKEN"); chat_id=os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id: raise RuntimeError("Telegram secrets ausentes")
    url=f"https://api.telegram.org/bot{token}/sendPhoto"
    with open(image_path,"rb") as photo:
        response=requests.post(url,data={"chat_id":chat_id,"caption":caption[:1024],"parse_mode":"HTML"},files={"photo":photo},timeout=45)
    response.raise_for_status();result=response.json()
    if not result.get("ok"): raise RuntimeError(f"Telegram não confirmou envio da imagem: {result}")
    _record_delivery('sendPhoto', result, report_key)
    return result
