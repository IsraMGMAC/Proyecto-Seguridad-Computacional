import sqlite3
import time
import os
import sys
from pathlib import Path

# Asegurar que el directorio raiz del proyecto este en sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.parser import count_active_clients

# Ruta a la base de datos relativa a este script (asegura que apunte a ./data/ dentro del proyecto)
base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'data'))
os.makedirs(base_dir, exist_ok=True)
db_path = os.path.join(base_dir, 'network.db')

conn = sqlite3.connect(db_path)
c = conn.cursor()

c.execute("""
CREATE TABLE IF NOT EXISTS traffic (
    timestamp INTEGER,
    users INTEGER
)
""")

conn.commit()

while True:
    users = count_active_clients()
    ts = int(time.time())

    c.execute(
        "INSERT INTO traffic VALUES (?, ?)",
        (ts, users)
    )

    conn.commit()

    human = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ts))
    print(f"{human} -> {users}")
    time.sleep(10)