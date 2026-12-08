const dashboardUrl = location.pathname.startsWith("/frontend/")
    ? "/api/dashboard"
    : `http://${location.hostname || "localhost"}:5000/api/dashboard`;
const refreshPeriod = 30_000;
const element = id => document.getElementById(id);
const refreshButton = element("dashboardRefresh");
const message = element("dashboardMessage");
const content = element("dashboardData");
const timeFormat = new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "short" });
const numberFormat = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
let chart;
let timer;
let refreshing = false;

function formatDate(value) {
    if (value == null) return "—";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : timeFormat.format(date);
}

function formatMeasure(value) {
    return value == null || value === "" || !Number.isFinite(Number(value))
        ? "—" : numberFormat.format(Number(value));
}

function renderLogs(logs) {
    const body = element("dashboardLogs");
    body.replaceChildren();
    if (!logs.length) {
        const cell = body.insertRow().insertCell();
        cell.colSpan = 7;
        cell.textContent = "Aucun log récent.";
        return;
    }
    for (const log of logs) {
        const row = body.insertRow();
        const values = [
            formatDate(log["@timestamp"]), log.sensor_id, log.zone,
            formatMeasure(log.temperature), formatMeasure(log.humidity), formatMeasure(log.co2),
            log.log_type
        ];
        for (const value of values) row.insertCell().textContent = value ?? "—";
    }
}

function renderChart(timeline) {
    const plot = element("dashboardPlot");
    const notice = element("dashboardChartMessage");
    const details = element("dashboardChartDetails");
    const values = element("dashboardChartValues");
    details.hidden = timeline.length === 0;
    values.replaceChildren(...timeline.map(({ timestamp, count }) => {
        const item = document.createElement("li");
        item.textContent = formatDate(timestamp) + " : " + count;
        return item;
    }));
    const ready = timeline.length > 0 && typeof Chart !== "undefined";
    plot.hidden = !ready;
    notice.hidden = ready;
    if (!ready) {
        notice.textContent = timeline.length ? "La bibliothèque du graphique est indisponible."
            : "Aucun log daté à afficher.";
        return;
    }

    const points = timeline.map(({ timestamp, count }) => ({ x: timestamp, y: count }));
    if (chart) {
        chart.data.datasets[0].data = points;
        chart.update("none");
        return;
    }

    chart = new Chart(element("dashboardChart"), {
        type: "line",
        data: {
            datasets: [{
                label: "Nombre de logs", data: points, borderColor: "#2853c7",
                backgroundColor: "rgba(40, 83, 199, 0.12)", fill: true,
                pointRadius: 3, borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            parsing: false,
            scales: {
                x: { type: "linear", ticks: { maxTicksLimit: 5, callback: formatDate } },
                y: { beginAtZero: true, ticks: { precision: 0 } }
            },
            plugins: {
                legend: { display: false },
                tooltip: { callbacks: { title: items => formatDate(items[0].parsed.x) } }
            }
        }
    });
}

function renderDashboard(data) {
    for (const [id, value] of Object.entries({
        totalLogs: data.total_logs, sensorCount: data.sensor_count,
        zoneCount: data.zone_count, abnormalCount: data.abnormal_log_count
    })) {
        element(id).textContent = numberFormat.format(value);
    }
    content.hidden = false;
    renderLogs(data.recent_logs);
    renderChart(data.timeline);
}

async function refreshDashboard() {
    if (refreshing) return;
    clearTimeout(timer);
    refreshing = true;
    refreshButton.disabled = true;
    try {
        const response = await fetch(dashboardUrl, {
            cache: "no-store", signal: AbortSignal.timeout(20000)
        });
        if (!response.ok) throw new Error("Dashboard indisponible");
        const data = await response.json();
        renderDashboard(data);
        element("dashboardUpdated").textContent = "Dernière mise à jour : " + formatDate(Date.now());
        message.dataset.state = "ready";
        message.textContent = data.total_logs ? "" : "Aucun log enregistré.";
    } catch {
        message.dataset.state = "error";
        message.textContent = content.hidden
            ? "Impossible de charger le Dashboard. Réessayez avec Actualiser."
            : "Connexion indisponible. Les dernières données reçues restent affichées.";
    } finally {
        refreshing = false;
        refreshButton.disabled = false;
        if (!document.hidden) timer = setTimeout(() => { void refreshDashboard(); }, refreshPeriod);
    }
}

refreshButton.addEventListener("click", () => { void refreshDashboard(); });
document.addEventListener("visibilitychange", () => {
    clearTimeout(timer);
    if (!document.hidden) void refreshDashboard();
});
await refreshDashboard();
