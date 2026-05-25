import os

import requests

TELEGRAM_ENABLED = os.getenv("TELEGRAM_ENABLED", "0") == "1"
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

def send_alert(msg):
    if not TELEGRAM_ENABLED or not TOKEN or not CHAT_ID:
        return

    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    payload = {
        "chat_id": CHAT_ID,
        "text": msg,
        "parse_mode": "Markdown"
    }

    try:
        response = requests.post(url, json=payload, timeout=5)
        response.raise_for_status()
        print(f"Estado: {response.status_code}")
    except requests.RequestException as e:
        print(f"Error de conexión: {e}")

if __name__ == "__main__":
    if TELEGRAM_ENABLED:
        send_alert("Prueba desde Kali Linux\nLa antena Alfa está lista.")
    else:
        print("Telegram deshabilitado. No se enviará ninguna alerta.")