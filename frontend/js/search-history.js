const historyPath = "/api/search-history";
const searchHistoryUrl = location.pathname.startsWith("/frontend/")
    ? historyPath
    : "http://" + (location.hostname || "localhost") + ":5000" + historyPath;
const searchHistoryRows = document.getElementById("searchHistoryRows");
const searchHistoryResults = document.getElementById("searchHistoryResults");
const searchHistoryMessage = document.getElementById("historyMessage");
const searchHistoryRefresh = document.getElementById("refreshBtn");
const historyFilterLabels = {
    sensor_id: "Capteur", zone: "Zone", log_type: "Type", status: "Statut"
};
const historyStatusLabels = { normal: "Normal", warning: "Alerte" };

function renderSearchHistory(search) {
    const row = document.createElement("tr");
    const filters = Object.entries(historyFilterLabels)
        .filter(([key]) => Object.hasOwn(search.filters, key))
        .map(([key, label]) => {
            const value = search.filters[key];
            return label + " · " + (key === "status" ? historyStatusLabels[value] || value : value);
        });
    const date = new Date(search.date);
    for (const value of [search.q || "Filtres uniquement", filters.join(", ") || "—",
        date.toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" }), search.total ?? "—"]) {
        row.insertCell().textContent = value;
    }
    return row;
}

async function loadSearchHistory() {
    searchHistoryRefresh.disabled = true;
    searchHistoryMessage.textContent = "Chargement des recherches…";
    searchHistoryResults.classList.add("hidden");
    try {
        const response = await fetch(searchHistoryUrl, { cache: "no-store", signal: AbortSignal.timeout(8000) });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error);
        searchHistoryRows.replaceChildren(...data.searches.map(renderSearchHistory));
        searchHistoryResults.classList.toggle("hidden", !data.searches.length);
        searchHistoryMessage.textContent = data.searches.length ? "" : "Aucune recherche enregistrée.";
    } catch {
        searchHistoryMessage.textContent = "Impossible de charger l’historique. Réessayez avec Actualiser.";
    } finally {
        searchHistoryRefresh.disabled = false;
    }
}

searchHistoryRefresh.addEventListener("click", loadSearchHistory);
loadSearchHistory();
