import time
import os


def get_csv_path():
    data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'data'))
    candidates = [
        os.path.join(data_dir, 'captura.csv'),
        os.path.join(data_dir, 'captura-01.csv')
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[0]

ACTIVE_THRESHOLD = 45 


def get_clients():
    csv_path = get_csv_path()
    if not os.path.exists(csv_path):
        return {}

    try:
        header_idx = None
        with open(csv_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()

        for i, line in enumerate(lines):
            if line.strip().startswith('Station MAC'):
                header_idx = i
                break

        if header_idx is None:
            return {}

        clients = {}

        for line in lines[header_idx + 1:]:
            s = line.strip()
            if not s:
                continue

            parts = s.split(',')
            if len(parts) < 6:
                continue

            mac = parts[0].strip()
            last_seen_str = parts[2].strip()

            if not mac:
                continue

            try:
                last_seen = time.mktime(
                    time.strptime(last_seen_str, "%Y-%m-%d %H:%M:%S")
                )
            except Exception:
                continue

            clients[mac] = last_seen

        return clients

    except Exception:
        return {}

def count_clients():
    csv_path = get_csv_path()
    if not os.path.exists(csv_path):
        return 0

    try:
        # Buscar la fila que contiene la cabecera 'Station MAC'
        header_idx = None
        with open(csv_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()

        for i, line in enumerate(lines):
            if line.strip().startswith('Station MAC'):
                header_idx = i
                break

        if header_idx is None:
            return 0

        # Contar MACs unicas en el archivo
        macs = set()
        for line in lines[header_idx + 1:]:
            s = line.strip()
            if not s:
                continue
            parts = s.split(',')
            if not parts:
                continue
            mac = parts[0].strip()
            if mac:
                macs.add(mac)

        return len(macs)

    except Exception:
        return 0


def count_active_clients():
    clients = get_clients()
    now = time.time()
    active = [
        mac for mac, ts in clients.items()
        if now - ts < ACTIVE_THRESHOLD
    ]
    return len(active)


if __name__ == "__main__":
    while True:
        users = count_active_clients()
        print(f"Usuarios activos: {users}")
        time.sleep(5)