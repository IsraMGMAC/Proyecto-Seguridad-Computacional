import sqlite3
import time
import sys
from pathlib import Path

# Asegurar que el directorio raiz del proyecto este en sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.parser import get_clients

db_path = PROJECT_ROOT / "data" / "network.db"

RECENT_THRESHOLD = 60


def get_conn():
    return sqlite3.connect(str(db_path))


def init():
    conn = get_conn()
    c = conn.cursor()

    c.execute("""
    CREATE TABLE IF NOT EXISTS known_macs (
        mac TEXT PRIMARY KEY,
        first_seen INTEGER
    )
    """)

    conn.commit()
    conn.close()


def check_new_macs():
    conn = get_conn()
    c = conn.cursor()

    macs = get_clients()
    new_macs = []

    for mac in macs:
        c.execute("SELECT mac FROM known_macs WHERE mac=?", (mac,))
        if c.fetchone() is None:
            new_macs.append(mac)

            c.execute(
                "INSERT INTO known_macs (mac, first_seen) VALUES (?, ?)",
                (mac, int(time.time()))
            )

    conn.commit()
    conn.close()

    return new_macs


def get_all_macs():
    conn = get_conn()
    c = conn.cursor()

    c.execute("SELECT mac FROM known_macs")
    rows = c.fetchall()

    conn.close()
    return rows


def get_recent_macs():
    conn = get_conn()
    c = conn.cursor()

    now = int(time.time())

    c.execute("SELECT mac, first_seen FROM known_macs")

    recent = [
        mac for mac, ts in c.fetchall()
        if now - ts < RECENT_THRESHOLD
    ]

    conn.close()
    return recent


init()