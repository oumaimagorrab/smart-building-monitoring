const kibanaStatus = document.getElementById("kibanaStatus");
const frame = document.getElementById("kibanaFrame");
const retry = document.getElementById("kibanaRetry");
const openLink = document.getElementById("kibanaOpen");
const exportLink = document.getElementById("kibanaExport");
const host = location.hostname || "localhost";
const apiUrl = location.pathname.startsWith("/frontend/")
    ? "/api/kibana/dashboard"
    : `http://${host}:5000/api/kibana/dashboard`;
const kibanaUrl = `http://${host}:5601`;

openLink.href = kibanaUrl + "/app/dashboards";
openLink.hidden = false;

async function loadKibana() {
    frame.hidden = true;
    exportLink.hidden = true;
    retry.hidden = true;
    kibanaStatus.textContent = "Vérification de Kibana…";
    try {
        const response = await fetch(apiUrl, { cache: "no-store", signal: AbortSignal.timeout(12000) });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error);
        const dashboard = `${kibanaUrl}/app/dashboards#/view/${encodeURIComponent(data.dashboard_id)}`;
        openLink.href = dashboard;
        frame.src = dashboard + "?embed=true&show-time-filter=true&show-query-input=true&show-filter-bar=true";
        frame.hidden = false;
        exportLink.href = apiUrl + "/export";
        exportLink.hidden = false;
        kibanaStatus.textContent = "";
    } catch (error) {
        kibanaStatus.textContent = error.name === "TimeoutError" || error instanceof TypeError
            ? "Le service de vérification est indisponible. Vérifiez Flask et Kibana."
            : error.message || "Le Dashboard Kibana est indisponible.";
        retry.hidden = false;
    }
}

retry.addEventListener("click", () => { void loadKibana(); });
void loadKibana();
