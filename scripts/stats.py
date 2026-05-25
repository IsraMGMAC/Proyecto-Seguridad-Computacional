import sqlite3
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "network.db"

conn = sqlite3.connect(str(DB_PATH))
c = conn.cursor()


def get_stats():
    c.execute("SELECT users FROM traffic")
    data = [x[0] for x in c.fetchall()]

    if len(data) < 5:
        return {
            "mean": 0,
            "std": 0,
            "current": 0,
            "status": "insufficient"
        }

    mean = np.mean(data)
    std = np.std(data)
    current = data[-1]

    z = 0
    if std != 0:
        z = (current - mean) / std

    status = "normal"
    if abs(z) > 2:
        status = "anomaly"

    return {
        "mean": round(mean, 2),
        "std": round(std, 2),
        "current": current,
        "status": status
    }