import sqlite3
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "network.db"

def detect_ml_anomaly():
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()

    c.execute("SELECT bytes FROM traffic_bytes")
    data = np.array([x[0] for x in c.fetchall()]).reshape(-1, 1)

    if len(data) < 20:
        return {
            "status": "insufficient",
            "prediction": 0
        }

    model = IsolationForest(contamination=0.1, random_state=42)
    model.fit(data)

    pred = model.predict(data)
    last = int(pred[-1])

    return {
        "status": "anomaly" if last == -1 else "normal",
        "prediction": last
    }