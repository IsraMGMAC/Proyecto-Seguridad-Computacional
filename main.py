import sqlite3
import time
import numpy as np
from sklearn.ensemble import IsolationForest
from alerts.telegram_alert import send_alert

conn = sqlite3.connect("data/network.db")
c = conn.cursor()

# tabla de alertas
c.execute("""
    CREATE TABLE IF NOT EXISTS alerts (
        timestamp INTEGER,
        type TEXT,
        message TEXT
    )
    """)
conn.commit()


WINDOW = 10

def moving_average(data, k=WINDOW):
    return np.mean(data[-k:]) if len(data) >= k else np.mean(data)

def entropy(data):
    values, counts = np.unique(data, return_counts=True)
    probs = counts / len(data)
    return -np.sum(probs * np.log(probs))

while True:
    c.execute("SELECT users FROM traffic")
    data = [x[0] for x in c.fetchall()]

    if len(data) < 20:
        print("Recolectando datos...")
        time.sleep(10)
        continue

    current = data[-1]

    mu = np.mean(data)
    sigma = np.std(data)

    z = (current - mu) / sigma if sigma != 0 else 0

    ma = moving_average(data)
    ent = entropy(data)

    # ML
    model = IsolationForest(contamination=0.1, random_state=42)
    model.fit(np.array(data).reshape(-1, 1))
    pred = model.predict(np.array(data).reshape(-1, 1))

    anomaly = abs(z) > 2 or pred[-1] == -1

    print(f"Current: {current} | Z: {z:.2f} | MA: {ma:.2f} | Entropy: {ent:.2f}")

    if anomaly:
        msg = f"""
        ⚠️ Anomalía detectada
        Usuarios: {current}
        Z-score: {z:.2f}
        Media móvil: {ma:.2f}
        Entropía: {ent:.2f}
        """
        print(msg)
        send_alert(msg)

        c.execute(
            "INSERT INTO alerts VALUES (?, ?, ?)",
            (int(time.time()), "anomaly", msg)
        )
        conn.commit()

    time.sleep(15)