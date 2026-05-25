from flask_socketio import SocketIO
import time
from scripts.stats import get_stats
from scripts.mac_tracker import get_all_macs, get_recent_macs

socketio = SocketIO(cors_allowed_origins="*")


def start_background_thread():
    def send_data():
        while True:
            stats = get_stats()
            macs = get_all_macs()
            recent = get_recent_macs()

            socketio.emit("update", {
                "stats": stats,
                "macs": macs,
                "recent": recent
            })

            time.sleep(3)

    socketio.start_background_task(send_data)