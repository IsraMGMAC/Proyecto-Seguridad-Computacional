const socket = io();

const trafficCtx = document.getElementById('trafficChart').getContext('2d');
const usersCtx = document.getElementById('usersChart').getContext('2d');

const timestampFormatter = new Intl.DateTimeFormat('es-MX', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
});

function formatTimestamp(value) {
    const num = Number(value);
    const ms = num < 1e12 ? num * 1000 : num;
    return timestampFormatter.format(new Date(ms));
}

function formatAlertTime(value) {
    if (value === null || value === undefined) {
        return "";
    }
    return formatTimestamp(value);
}

const trafficChart = new Chart(trafficCtx, {
    type: 'line',
    data: {
        labels: [],
        datasets: [
            {
                label: 'Bytes',
                data: [],
                borderColor: '#f59e0b'
            }
        ]
    },
    options: {
        scales: {
            y: {
                title: {
                    display: true,
                    text: 'Bytes / 5s'
                }
            }
        }
    }
});

const usersChart = new Chart(usersCtx, {
    type: 'line',
    data: {
        labels: [],
        datasets: [
            {
                label: 'Usuarios',
                data: [],
                borderColor: '#38bdf8'
            }
        ]
    },
    options: {
        scales: {
            y: {
                title: {
                    display: true,
                    text: 'Usuarios'
                }
            }
        }
    }
});

socket.on("update", (data) => {

    // 📊 gráfica
    const labels = data.timestamps.map(formatTimestamp);

    trafficChart.data.labels = labels;
    trafficChart.data.datasets[0].data = data.bytes || [];
    trafficChart.update();

    usersChart.data.labels = labels;
    usersChart.data.datasets[0].data = data.users;
    usersChart.update();

    // 📈 stats
    document.getElementById("currentUsers").textContent = data.stat.current;
    document.getElementById("mean").textContent = data.stat.mean;
    document.getElementById("std").textContent = data.stat.std;
    document.getElementById("zscore").textContent = data.stat.zscore;

    document.getElementById("pMean").textContent = data.trafficStat.mean;
    document.getElementById("pStd").textContent = data.trafficStat.std;
    document.getElementById("pCurrent").textContent = data.trafficStat.current;
    document.getElementById("pZscore").textContent = data.packetStat.zscore;

    document.getElementById("ma").textContent = data.stat.ma;
    document.getElementById("entropy").textContent = data.stat.entropy;
    document.getElementById("derivative").textContent = data.stat.derivative;

    const trafficStatus = document.getElementById("trafficStatus");
    const bytesStatus = document.getElementById("bytesStatus");

    if (trafficStatus && bytesStatus && data.health) {
        trafficStatus.textContent = data.health.traffic_ok ? "OK" : "Sin datos";
        trafficStatus.className = data.health.traffic_ok ? "status-normal" : "status-anomaly";

        bytesStatus.textContent = data.health.bytes_ok ? "OK" : "Sin datos";
        bytesStatus.className = data.health.bytes_ok ? "status-normal" : "status-anomaly";
    }

    // 🤖 IA
    const mlBanner = document.getElementById("mlBanner");
    if (mlBanner) {
        mlBanner.textContent = data.ml.status;
        mlBanner.className = data.ml.status === "anomaly"
            ? "status-anomaly"
            : "status-normal";
    }

    // 📡 MACs
    const list = document.getElementById("macList");
    const offlineList = document.getElementById("offlineMacList");
    if (list) {
        list.innerHTML = "";
        (data.activeMacs || []).forEach(mac => {
            let li = document.createElement("li");
            li.textContent = mac;
            if ((data.recent || []).includes(mac)) {
                li.style.color = "red";
            }
            list.appendChild(li);
        });
    }

    if (offlineList) {
        offlineList.innerHTML = "";
        (data.offlineMacs || []).forEach(mac => {
            let li = document.createElement("li");
            li.textContent = mac;
            li.style.color = "#94a3b8";
            offlineList.appendChild(li);
        });
    }

    const alertBody = document.getElementById("alertHistoryBody");
    if (alertBody) {
        alertBody.innerHTML = "";
        (data.alerts || []).forEach(a => {
            const ts = a[0];
            const type = a[1];
            const message = a[2];
            const tr = document.createElement("tr");

            const tdTime = document.createElement("td");
            tdTime.style.padding = "6px";
            tdTime.textContent = formatAlertTime(ts);

            const tdType = document.createElement("td");
            tdType.style.padding = "6px";
            tdType.textContent = type;

            const tdMsg = document.createElement("td");
            tdMsg.style.padding = "6px";
            tdMsg.textContent = message;

            tr.appendChild(tdTime);
            tr.appendChild(tdType);
            tr.appendChild(tdMsg);
            alertBody.appendChild(tr);
        });
    }

    const topBody = document.getElementById("topTalkersBody");
    if (topBody) {
        topBody.innerHTML = "";
        (data.topTalkers || []).forEach(row => {
            const tr = document.createElement("tr");

            const tdMac = document.createElement("td");
            tdMac.style.padding = "6px";
            tdMac.textContent = row[0];

            const tdBytes = document.createElement("td");
            tdBytes.style.padding = "6px";
            tdBytes.textContent = row[1];

            tr.appendChild(tdMac);
            tr.appendChild(tdBytes);
            topBody.appendChild(tr);
        });
    }

    // 🔴 ALERTA VISUAL
    const alertBox = document.getElementById("alertBox");

    if ((data.recent || []).length > 0) {
        alertBox.style.display = "block";
        alertBox.textContent = "⚠️ Nueva MAC detectada: " + data.recent.join(", ");

        setTimeout(() => {
            alertBox.style.display = "none";
        }, 7000);
    }
});