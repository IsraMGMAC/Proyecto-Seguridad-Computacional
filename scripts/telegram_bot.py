import time
import sqlite3
from pathlib import Path
import requests
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from alerts.telegram_alert import TOKEN, CHAT_ID

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "network.db"

ALLOWED_CHAT_IDS = {str(CHAT_ID)} if CHAT_ID else set()
POLL_TIMEOUT = 20


def send_message(chat_id, text):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    requests.post(url, data={
        "chat_id": chat_id,
        "text": text
    })


def fetch_updates(offset=None):
    url = f"https://api.telegram.org/bot{TOKEN}/getUpdates"
    params = {"timeout": POLL_TIMEOUT}
    if offset is not None:
        params["offset"] = offset
    resp = requests.get(url, params=params, timeout=POLL_TIMEOUT + 5)
    data = resp.json()
    return data.get("result", []) if data.get("ok") else []


def with_db():
    return sqlite3.connect(str(DB_PATH), timeout=5)


def format_rows(rows, label):
    lines = [label]
    for ts, value in rows:
        lines.append(f"- {time.strftime('%H:%M:%S', time.localtime(ts))}: {value}")
    return "\n".join(lines)


def compute_stats(values):
    if not values:
        return {"mean": 0, "std": 0, "current": 0, "zscore": 0}
    current = values[-1]
    if len(values) < 2:
        return {"mean": current, "std": 0, "current": current, "zscore": 0}
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    std = variance ** 0.5
    zscore = (current - mean) / std if std != 0 else 0
    return {
        "mean": round(mean, 2),
        "std": round(std, 2),
        "current": current,
        "zscore": round(zscore, 2)
    }


def report_usuarios(limit=10):
    with with_db() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT timestamp, users FROM traffic ORDER BY timestamp DESC LIMIT ?",
            (limit,)
        )
        rows = c.fetchall()
    rows.reverse()
    values = [r[1] for r in rows]
    stats = compute_stats(values)
    summary = (
        "Usuarios recientes\n"
        f"Promedio: {stats['mean']}\n"
        f"Desviacion: {stats['std']}\n"
        f"Actual: {stats['current']}\n"
        f"Z-score: {stats['zscore']}\n"
    )
    return summary + "\n" + format_rows(rows, "Detalle")


def report_trafico_bytes(limit=10):
    with with_db() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT timestamp, bytes FROM traffic_bytes ORDER BY timestamp DESC LIMIT ?",
            (limit,)
        )
        rows = c.fetchall()
    rows.reverse()
    values = [r[1] for r in rows]
    stats = compute_stats(values)
    summary = (
        "Trafico (bytes/5s) reciente\n"
        f"Promedio: {stats['mean']}\n"
        f"Desviacion: {stats['std']}\n"
        f"Actual: {stats['current']}\n"
        f"Z-score: {stats['zscore']}\n"
    )
    return summary + "\n" + format_rows(rows, "Detalle")


def report_alertas(limit=10):
    with with_db() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT timestamp, type, message FROM alerts ORDER BY timestamp DESC LIMIT ?",
            (limit,)
        )
        rows = c.fetchall()
    rows.reverse()
    lines = ["Alertas recientes"]
    for ts, alert_type, msg in rows:
        ts_str = time.strftime("%H:%M:%S", time.localtime(ts))
        lines.append(f"- {ts_str} [{alert_type}] {msg}")
    return "\n".join(lines)


def report_estado():
    with with_db() as conn:
        c = conn.cursor()
        c.execute("SELECT timestamp, users FROM traffic ORDER BY timestamp DESC LIMIT 1")
        row_users = c.fetchone()
        c.execute("SELECT timestamp, bytes FROM traffic_bytes ORDER BY timestamp DESC LIMIT 1")
        row_bytes = c.fetchone()

    lines = ["Estado actual"]
    if row_users:
        lines.append(
            f"Usuarios: {row_users[1]} (ultimo: {time.strftime('%H:%M:%S', time.localtime(row_users[0]))})"
        )
    else:
        lines.append("Usuarios: sin datos")

    if row_bytes:
        lines.append(
            f"Trafico: {row_bytes[1]} bytes/5s (ultimo: {time.strftime('%H:%M:%S', time.localtime(row_bytes[0]))})"
        )
    else:
        lines.append("Trafico: sin datos")

    return "\n".join(lines)


def help_text():
    return (
        "Comandos disponibles:\n"
        "/reporte_usuarios - Historial de usuarios\n"
        "/reporte_trafico - Historial de trafico (bytes)\n"
        "/reporte_alertas - Historial de alertas\n"
        "/estado - Estado actual"
    )


def is_allowed(message):
    chat = message.get("chat", {})
    chat_id = str(chat.get("id", ""))
    chat_type = chat.get("type")

    if chat_type == "private":
        return True

    if not ALLOWED_CHAT_IDS:
        return True

    return chat_id in ALLOWED_CHAT_IDS


def handle_message(message):
    chat_id = str(message.get("chat", {}).get("id", ""))
    text = (message.get("text") or "").strip()

    if not is_allowed(message):
        return

    if text == "/reporte_usuarios":
        send_message(chat_id, report_usuarios())
    elif text == "/reporte_trafico":
        send_message(chat_id, report_trafico_bytes())
    elif text == "/reporte_alertas":
        send_message(chat_id, report_alertas())
    elif text == "/estado":
        send_message(chat_id, report_estado())
    else:
        send_message(chat_id, help_text())


def main():
    offset = None
    if ALLOWED_CHAT_IDS:
        for chat_id in ALLOWED_CHAT_IDS:
            send_message(chat_id, "Bot activo. Envia /reporte_usuarios, /reporte_trafico, /reporte_alertas o /estado.")
    while True:
        updates = fetch_updates(offset=offset)
        for update in updates:
            offset = update.get("update_id", 0) + 1
            message = update.get("message")
            if message:
                handle_message(message)
        time.sleep(1)


if __name__ == "__main__":
    main()
