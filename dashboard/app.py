from flask import Flask, render_template
from flask_socketio import SocketIO
import sqlite3
import time
import os
import sys
from pathlib import Path
import statistics

# PATH ROOT
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.mac_tracker import get_all_macs, get_recent_macs, check_new_macs
from scripts.parser import get_clients, ACTIVE_THRESHOLD
from scripts.anomaly import detect_stat_anomaly
from models.ml_detector import detect_ml_anomaly
from alerts.telegram_alert import send_alert

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.abspath(os.path.join(BASE_DIR, '..', 'data', 'network.db'))

last_alert_time = 0
last_alert_signature = ""
last_cleanup_time = 0
ALERT_INTERVAL = 60
MAC_ALERT_INTERVAL = 60
DEVICE_TIMEOUT = 60
CLEANUP_INTERVAL = 300
RETENTION_SECONDS = 7 * 24 * 60 * 60

def get_db():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def init_alerts():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
    CREATE TABLE IF NOT EXISTS alerts (
        timestamp INTEGER,
        type TEXT,
        message TEXT
    )
    """)

    conn.commit()
    conn.close()

def init_device_state():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS device_state (
        mac TEXT PRIMARY KEY,
        last_seen INTEGER
    )
    """)
    conn.commit()
    conn.close()

def init_device_status_state():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS device_status (
        mac TEXT PRIMARY KEY,
        status TEXT,
        last_change INTEGER
    )
    """)
    conn.commit()
    conn.close()


def init_device_alert_state():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS device_alert_state (
        mac TEXT PRIMARY KEY,
        last_alert INTEGER
    )
    """)
    conn.commit()
    conn.close()

def init_mac_alert_state():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS mac_alert_state (
        mac TEXT PRIMARY KEY,
        last_alert INTEGER
    )
    """)
    conn.commit()
    conn.close()

def init_alert_state():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS alert_state (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        last_signature TEXT,
        last_time INTEGER
    )
    """)
    conn.commit()
    conn.close()

def update_device_state(conn, clients):
    c = conn.cursor()
    for mac, last_seen in clients.items():
        if last_seen is None:
            continue
        c.execute("INSERT OR REPLACE INTO device_state VALUES (?, ?)", (mac, int(last_seen)))


def get_device_state_rows(conn):
    c = conn.cursor()
    c.execute("SELECT mac, last_seen FROM device_state")
    return c.fetchall()

def get_device_status_map(conn):
    c = conn.cursor()
    c.execute("SELECT mac, status FROM device_status")
    return {mac: status for mac, status in c.fetchall()}

def update_device_status(conn, mac, status, timestamp):
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO device_status VALUES (?, ?, ?)",
        (mac, status, timestamp)
    )


def get_last_device_alert(conn, mac):
    c = conn.cursor()
    c.execute("SELECT last_alert FROM device_alert_state WHERE mac=?", (mac,))
    row = c.fetchone()
    return row[0] if row else 0

def update_last_device_alert(conn, mac, timestamp):
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO device_alert_state VALUES (?, ?)",
        (mac, timestamp)
    )

def get_last_mac_alert(conn, mac):
    c = conn.cursor()
    c.execute("SELECT last_alert FROM mac_alert_state WHERE mac=?", (mac,))
    row = c.fetchone()
    return row[0] if row else 0

def update_last_mac_alert(conn, mac, timestamp):
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO mac_alert_state VALUES (?, ?)",
        (mac, timestamp)
    )


def get_alert_state(conn):
    c = conn.cursor()
    c.execute("SELECT last_signature, last_time FROM alert_state WHERE id=1")
    row = c.fetchone()
    if row:
        return row[0] or "", row[1] or 0
    return "", 0

def update_alert_state(conn, signature, timestamp):
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO alert_state VALUES (1, ?, ?)",
        (signature, timestamp)
    )

def record_alert(conn, alert_type, message, timestamp):
    c = conn.cursor()
    c.execute(
        "INSERT INTO alerts (timestamp, type, message) VALUES (?, ?, ?)",
        (timestamp, alert_type, message)
    )

def cleanup_old_data(conn, now):
    cutoff = now - RETENTION_SECONDS
    c = conn.cursor()
    c.execute("DELETE FROM traffic WHERE timestamp < ?", (cutoff,))
    c.execute("DELETE FROM traffic_bytes WHERE timestamp < ?", (cutoff,))
    c.execute("DELETE FROM traffic_packets WHERE timestamp < ?", (cutoff,))
    c.execute("DELETE FROM traffic_top WHERE minute_ts < ?", (cutoff,))
    c.execute("DELETE FROM alerts WHERE timestamp < ?", (cutoff,))
    c.execute("DELETE FROM device_state WHERE last_seen < ?", (cutoff,))
    c.execute("DELETE FROM device_status WHERE last_change < ?", (cutoff,))
    c.execute("DELETE FROM device_alert_state WHERE last_alert < ?", (cutoff,))
    c.execute("DELETE FROM mac_alert_state WHERE last_alert < ?", (cutoff,))
    c.execute("DELETE FROM alert_state WHERE last_time < ?", (cutoff,))

@app.route("/")
def index():
    return render_template("index.html")

def background_thread():
    global last_alert_time, last_cleanup_time, last_alert_signature

    while True:
        try:
            conn = get_db()
            c = conn.cursor()

            # 📊 USERS
            c.execute("""
                SELECT timestamp, users 
                FROM traffic 
                ORDER BY timestamp DESC 
                LIMIT 50
            """)
            rows = c.fetchall()
            rows.reverse()

            timestamps = [r[0] for r in rows]
            users = [r[1] for r in rows]

            # 📦 BYTES (TRÁFICO REAL)
            c.execute("""
                SELECT timestamp, bytes
                FROM traffic_bytes
                ORDER BY timestamp DESC
                LIMIT 50
            """)
            b_rows = c.fetchall()
            b_rows.reverse()

            bytes_series = [r[1] for r in b_rows] if b_rows else []

            # 📦 PACKETS (PARA Z-SCORE)
            c.execute("""
                SELECT timestamp, packets
                FROM traffic_packets
                ORDER BY timestamp DESC
                LIMIT 50
            """)
            p_rows = c.fetchall()
            p_rows.reverse()

            packets_series = [r[1] for r in p_rows] if p_rows else []

            if len(bytes_series) < 5:
                traffic_stat = {
                    "mean": 0,
                    "std": 0,
                    "current": 0,
                    "status": "insufficient"
                }
            else:
                b_mean = statistics.mean(bytes_series)
                b_std = statistics.pstdev(bytes_series)
                b_current = bytes_series[-1]
                traffic_stat = {
                    "mean": round(b_mean, 2),
                    "std": round(b_std, 2),
                    "current": b_current,
                    "status": "normal"
                }

            if len(packets_series) < 5:
                packet_stat = {
                    "mean": 0,
                    "std": 0,
                    "current": 0,
                    "zscore": 0,
                    "status": "insufficient"
                }
            else:
                p_mean = statistics.mean(packets_series)
                p_std = statistics.pstdev(packets_series)
                p_current = packets_series[-1]
                zscore = (p_current - p_mean) / p_std if p_std != 0 else 0
                packet_stat = {
                    "mean": round(p_mean, 2),
                    "std": round(p_std, 2),
                    "current": p_current,
                    "zscore": round(zscore, 2),
                    "status": "anomaly" if abs(zscore) > 2 else "normal"
                }

            # 🔍 MACS NUEVAS
            new_macs = check_new_macs()

            if new_macs:
                print("🆕 Nuevas MACs:", new_macs)

            now = int(time.time())
            macs_to_alert = []
            for mac in new_macs:
                last_sent = get_last_mac_alert(conn, mac)
                if now - last_sent > MAC_ALERT_INTERVAL:
                    macs_to_alert.append(mac)
                    update_last_mac_alert(conn, mac, now)

            if macs_to_alert:
                msg = "⚠️ Nueva MAC detectada:\n" + "\n".join(macs_to_alert)
                send_alert(msg)
                record_alert(conn, "new_mac", msg, now)

            macs = get_all_macs()
            recent = get_recent_macs()

            # 📈 ESTADÍSTICA
            stat = detect_stat_anomaly()

            # 🤖 IA
            ml = detect_ml_anomaly()

            # 🧭 DISPOSITIVOS (device_tracker)
            now = int(time.time())
            clients = get_clients()
            update_device_state(conn, clients)
            active_macs = [
                mac for mac, ts in clients.items()
                if now - ts < ACTIVE_THRESHOLD
            ]

            state_rows = get_device_state_rows(conn)
            all_macs = [mac for mac, _ in state_rows]
            offline_macs = [mac for mac in all_macs if mac not in active_macs]

            status_map = get_device_status_map(conn)
            for mac in all_macs:
                new_status = "online" if mac in active_macs else "offline"
                prev_status = status_map.get(mac)
                if prev_status is None:
                    update_device_status(conn, mac, new_status, now)
                    continue
                if prev_status != new_status:
                    update_device_status(conn, mac, new_status, now)
                    if prev_status == "online" and new_status == "offline":
                        msg = f"⚠️ Dispositivo desconectado: {mac}"
                        record_alert(conn, "device_offline", msg, now)
                        update_last_device_alert(conn, mac, now)

            # 🚨 ALERTAS
            now = int(time.time())

            reasons = []
            if stat["status"] == "anomaly":
                reasons.append("Usuarios (Z-score)")
            if packet_stat["status"] == "anomaly":
                reasons.append("Trafico (Z-score)")
            if ml["status"] == "anomaly":
                reasons.append("Bytes (IA)")
            if new_macs:
                reasons.append("Nuevas MACs")

            if reasons:
                signature = "|".join(reasons)
                db_signature, db_time = get_alert_state(conn)
                if signature != db_signature or (now - db_time > ALERT_INTERVAL):
                    msg_lines = [
                        "⚠️ ALERTA DE RED",
                        "",
                        f"Motivos: {', '.join(reasons)}",
                        "",
                        f"Usuarios: {stat.get('current', 0)}",
                        f"Z-score: {stat.get('zscore', 0)}",
                        f"Trafico Z-score: {packet_stat.get('zscore', 0)}",
                        f"IA: {ml['status']}"
                    ]
                    if new_macs:
                        msg_lines.extend([
                            "",
                            "Nuevas MACs:",
                            "\n".join(new_macs)
                        ])
                    msg = "\n".join(msg_lines)
                    send_alert(msg)
                    last_alert_time = now
                    last_alert_signature = signature

                    update_alert_state(conn, signature, now)
                    record_alert(conn, "network_alert", msg.strip(), now)

            c.execute(
                "SELECT timestamp, type, message FROM alerts ORDER BY timestamp DESC LIMIT 10"
            )
            alerts = c.fetchall()

            c.execute("SELECT MAX(minute_ts) FROM traffic_top")
            row = c.fetchone()
            latest_minute = row[0] if row else None
            if latest_minute and int(time.time()) - latest_minute <= 120:
                c.execute(
                    """
                    SELECT mac, bytes
                    FROM traffic_top
                    WHERE minute_ts = ?
                    ORDER BY bytes DESC
                    LIMIT 5
                    """,
                    (latest_minute,)
                )
                top_talkers = c.fetchall()
            else:
                top_talkers = []

            if now - last_cleanup_time > CLEANUP_INTERVAL:
                cleanup_old_data(conn, int(now))
                last_cleanup_time = now

            last_traffic_ts = timestamps[-1] if timestamps else None
            last_bytes_ts = b_rows[-1][0] if b_rows else None
            health = {
                "traffic_ok": last_traffic_ts is not None and int(now) - last_traffic_ts < 30,
                "bytes_ok": last_bytes_ts is not None and int(now) - last_bytes_ts < 20,
                "last_traffic": last_traffic_ts,
                "last_bytes": last_bytes_ts
            }

            # 🚀 EMIT
            socketio.emit("update", {
                "timestamps": timestamps,
                "users": users,
                "bytes": bytes_series,
                "macs": macs,
                "activeMacs": active_macs,
                "offlineMacs": offline_macs,
                "recent": recent,
                "stat": stat,
                "trafficStat": traffic_stat,
                "packetStat": packet_stat,
                "ml": ml,
                "alerts": alerts,
                "topTalkers": top_talkers,
                "health": health
            })

            conn.commit()
            conn.close()

        except Exception as e:
            print("❌ Error:", e)

        time.sleep(3)

if __name__ == "__main__":
    init_alerts()
    init_device_state()
    init_device_status_state()
    init_device_alert_state()
    init_mac_alert_state()
    init_alert_state()
    socketio.start_background_task(background_thread)
    socketio.run(app, host="0.0.0.0", port=5000, debug=True)
