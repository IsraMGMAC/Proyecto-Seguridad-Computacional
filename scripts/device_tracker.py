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

conn = sqlite3.connect(str(db_path), check_same_thread=False)
c = conn.cursor()

c.execute("""
CREATE TABLE IF NOT EXISTS device_state (
    mac TEXT PRIMARY KEY,
    last_seen INTEGER
)
""")
conn.commit()

TIMEOUT = 60

while True:
    macs = get_clients()
    now = int(time.time())

    # actualizar vistos
    for mac in macs:
        c.execute("INSERT OR REPLACE INTO device_state VALUES (?, ?)", (mac, now))

    # detectar offline
    c.execute("SELECT mac, last_seen FROM device_state")
    for mac, ts in c.fetchall():
        if now - ts > TIMEOUT:
            print(f"⚠️ Dispositivo desconectado: {mac}")

    conn.commit()
    time.sleep(5)