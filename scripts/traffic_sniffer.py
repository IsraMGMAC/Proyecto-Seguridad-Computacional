from scapy.all import sniff
from scapy.layers.dot11 import Dot11
import time
import sqlite3
from pathlib import Path
import threading
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.parser import get_clients, ACTIVE_THRESHOLD

BASE_DIR = Path(__file__).resolve().parent.parent
db_path = BASE_DIR / "data" / "network.db"

packet_count = 0
byte_count = 0
bytes_by_mac = {}
clients_cache = {}
active_clients = set()
clients_cache_ts = 0
counter_lock = threading.Lock()


def process_packet(pkt):
    global packet_count, byte_count, bytes_by_mac, clients_cache, active_clients, clients_cache_ts
    with counter_lock:
        now = time.time()
        if now - clients_cache_ts > 5:
            clients_cache = get_clients()
            active_clients = {
                mac.lower()
                for mac, ts in clients_cache.items()
                if ts and now - ts < ACTIVE_THRESHOLD
            }
            clients_cache_ts = now

        packet_count += 1
        byte_count += len(pkt)
        if pkt.haslayer(Dot11):
            mac = pkt[Dot11].addr2
            if mac:
                mac = mac.lower()
                if mac in active_clients:
                    bytes_by_mac[mac] = bytes_by_mac.get(mac, 0) + len(pkt)


def save_data():
    global packet_count, byte_count, bytes_by_mac

    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    c = conn.cursor()

    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=5000")

    c.execute("""
    CREATE TABLE IF NOT EXISTS traffic_bytes (
        timestamp INTEGER,
        bytes INTEGER
    )
    """)
    c.execute("""
    CREATE TABLE IF NOT EXISTS traffic_packets (
        timestamp INTEGER,
        packets INTEGER
    )
    """)
    c.execute("""
    CREATE TABLE IF NOT EXISTS traffic_top (
        minute_ts INTEGER,
        mac TEXT,
        bytes INTEGER
    )
    """)
    conn.commit()

    next_rollover = (int(time.time()) // 60 + 1) * 60

    while True:
        time.sleep(5)
        with counter_lock:
            packets = packet_count
            bytes_total = byte_count
            packet_count = 0
            byte_count = 0

            top_rows = None
            ts = int(time.time())
            if ts >= next_rollover:
                minute_ts = next_rollover - 60
                sorted_macs = sorted(
                    bytes_by_mac.items(),
                    key=lambda item: item[1],
                    reverse=True
                )[:5]
                top_rows = [(minute_ts, mac, total) for mac, total in sorted_macs]
                bytes_by_mac = {}
                next_rollover = (ts // 60 + 1) * 60

        print(f"Packets: {packets} | Bytes: {bytes_total}")

        for _ in range(3):
            try:
                c.execute(
                    "INSERT INTO traffic_bytes VALUES (?, ?)",
                    (ts, bytes_total)
                )
                c.execute(
                    "INSERT INTO traffic_packets VALUES (?, ?)",
                    (ts, packets)
                )
                if top_rows:
                    c.executemany(
                        "INSERT INTO traffic_top VALUES (?, ?, ?)",
                        top_rows
                    )
                conn.commit()
                break
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower():
                    raise
                time.sleep(0.2)

threading.Thread(target=save_data, daemon=True).start()

sniff(iface="wlan0mon", prn=process_packet)