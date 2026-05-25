import sqlite3
from pathlib import Path
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "network.db"

WINDOW = 10

def moving_average(data):
    if len(data) < WINDOW:
        return np.mean(data)
    return np.mean(data[-WINDOW:])

def entropy(data):
    window = min(len(data), WINDOW)
    subset = data[-window:]
    values, counts = np.unique(subset, return_counts=True)
    probs = counts / len(data)
    h = -np.sum(probs * np.log(probs))
    if len(values) <= 1:
        return 0
    max_h = np.log(len(values))
    return h / max_h if max_h != 0 else 0

def discrete_derivative(data):
    if len(data) < 2:
        return 0
    window = min(len(data), WINDOW)
    y = np.array(data[-window:], dtype=float)
    x = np.arange(window, dtype=float)
    slope = np.polyfit(x, y, 1)[0]
    return slope


def detect_stat_anomaly():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("SELECT users FROM traffic")
    data = [x[0] for x in c.fetchall()]

    conn.close()

    if len(data) < 5:
        return {
            "status": "normal",
            "mean": 0,
            "std": 0,
            "zscore": 0,
            "ma": 0,
            "entropy": 0,
            "derivative": 0
        }

    current = data[-1]

    # 🔹 MEDIA Y DESVIACIÓN
    mu = np.mean(data)
    sigma = np.std(data)

    z = (current - mu) / sigma if sigma != 0 else 0

    # 🔥 NUEVAS MÉTRICAS
    ma = moving_average(data)
    ent = entropy(data)
    deriv = discrete_derivative(data)

    # 🔴 LÓGICA DE ANOMALÍA
    anomaly = (
        abs(z) > 2 or
        abs(deriv) > 3 or
        ent > 2.5
    )

    return {
        "status": "anomaly" if anomaly else "normal",
        "mean": round(mu, 2),
        "std": round(sigma, 2),
        "zscore": round(z, 2),
        "ma": round(ma, 2),
        "entropy": round(ent, 2),
        "derivative": deriv,
        "current": current
    }
