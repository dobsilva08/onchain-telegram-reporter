# telegram_sender.py
# Envia mensagens para o Telegram Bot API e valida o retorno.
import os
import requests


def _credentials():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN não definido nos secrets do GitHub")
    if not chat_id:
        raise RuntimeError("TELEGRAM_CHAT_ID não definido nos secrets do GitHub")
    return token, chat_id


def _validated_result(response, operation):
    response.raise_for_status()
    try:
        result = response.json()
    except ValueError as exc:
        raise RuntimeError(f"Telegram retornou resposta não-JSON em {operation}.") from exc
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise RuntimeError(f"Telegram não confirmou {operation}: resposta inválida.")
    message = result.get("result")
    if not isinstance(message, dict) or not isinstance(message.get("message_id"), int):
        raise RuntimeError(f"Telegram não retornou message_id válido em {operation}.")
    return result


def send(message: str, parse_mode: str = "HTML"):
    token, chat_id = _credentials()
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    if len(message) > 4096:
        message = message[:4090] + "\n[...]"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    try:
        response = requests.post(url, json=payload, timeout=(10, 30))
    except requests.RequestException as exc:
        # A timeout/reset may happen after Telegram accepted the message.
        # Deliberately do not retry automatically: this avoids duplicate posts.
        raise RuntimeError(f"Falha de transporte Telegram com estado de entrega indeterminado: {exc}") from exc
    return _validated_result(response, "envio de texto")


def send_photo(image_path: str, caption: str = ""):
    token, chat_id = _credentials()
    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    try:
        with open(image_path, "rb") as photo:
            response = requests.post(
                url,
                data={"chat_id": chat_id, "caption": caption[:1024], "parse_mode": "HTML"},
                files={"photo": photo},
                timeout=(10, 45),
            )
    except requests.RequestException as exc:
        # Ambiguous transport failures must not trigger an automatic duplicate photo.
        raise RuntimeError(f"Falha de transporte Telegram com estado da foto indeterminado: {exc}") from exc
    return _validated_result(response, "envio de foto")
