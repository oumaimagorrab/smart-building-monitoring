/* =========================================
   Consultation des logs — SmartBuilding
   Connexion API (Elasticsearch) + rendu
   du nouveau style (badges de statut,
   unités, badge de résultats, pagination)
========================================= */

const API_URL = window.location.pathname.startsWith("/frontend/")
    ? "/api/logs"
    : `http://${window.location.hostname || "localhost"}:5000/api/logs`;

document.addEventListener("DOMContentLoaded", function () {

    const tbody        = document.getElementById("logsTable");
    const message      = document.getElementById("message");
    const totalBadge   = document.getElementById("totalBadge");
    const logsCount    = document.getElementById("logsCount");
    const prevBtn      = document.getElementById("prevPage");
    const nextBtn      = document.getElementById("nextPage");
    const pageNumber   = document.getElementById("pageNumber");

    const logSearch    = document.getElementById("logSearch");
    const sensorFilter = document.getElementById("sensorFilter");
    const zoneFilter   = document.getElementById("zoneFilter");
    const categoryFilter = document.getElementById("categoryFilter");
    const statusFilter = document.getElementById("statusFilter");

    const searchBtn = document.getElementById("searchBtn");
    const resetBtn  = document.getElementById("resetBtn");

    // Nombre de lignes par page
    const LIGNES_PAR_PAGE = 50;
    const exportBtn = document.getElementById("exportLogs");
    const exportMessage = document.getElementById("exportLogMessage");
    const logDetails = document.getElementById("logDetails");
    const logDetailsContent = document.getElementById("logDetailsContent");
    const sortButtons = document.querySelectorAll(".logs-sort");
    const latestImported = document.getElementById("latestImported");
    let sortColumn = "ingest";
    let searchTimer;
    let sortOrder = "desc";
    let exporting = false;

    // Logs reçus de l'API
    let logs = [];
    let pageCourante = 1;
    let total = 0;
    let totalPages = 0;
    let requeteEnCours;
    let criteresAppliques = new URLSearchParams();

    const STATUTS = {
        normal: { libelle: "Normal", classe: "success" },
        warning: { libelle: "Alerte", classe: "warning" },
        critical: { libelle: "Critique", classe: "error" }
    };

    function queryParams() {
        const params = new URLSearchParams(criteresAppliques);
        params.set("sort", sortColumn);
        params.set("order", sortOrder);
        params.set("time_zone", Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
        return params;
    }

    /* Chargement depuis l'API avec les filtres actifs */
    async function loadLogs(page = 1, recordHistory = false) {
        requeteEnCours?.abort();
        const requete = new AbortController();
        requeteEnCours = requete;
        afficherChargement();

        const params = queryParams();
        params.set("page", page);
        if (!recordHistory) params.set("record_history", "0");
        params.set("per_page", LIGNES_PAR_PAGE);

        try {
            const response = await fetch(API_URL + "?" + params.toString(), {
                signal: requete.signal
            });
            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || "Erreur lors du chargement.");
            }

            if (requete.signal.aborted) return;
            logs = data.logs;
            pageCourante = data.page;
            total = data.total;
            totalPages = data.total_pages;
            requeteEnCours = null;
            afficher();

        } catch (error) {
            if (requete.signal.aborted) return;
            logs = [];
            total = 0;
            requeteEnCours = null;
            afficherErreur(error.message);
        }
    }

    /* Rendu du tableau + badge + pagination */
    function afficher() {
        const debut = (pageCourante - 1) * LIGNES_PAR_PAGE;

        // Badge et plage "1-10 sur 35 logs"
        totalBadge.textContent = total + " résultat" + (total > 1 ? "s" : "");

        if (logs.length === 0) {
            logsCount.textContent = "0 log";
        } else {
            const fin = debut + logs.length;
            logsCount.textContent = (debut + 1) + "-" + fin + " sur " + total + " logs";
        }

        pageNumber.textContent = pageCourante;
        exportBtn.disabled = exporting || total === 0;
        prevBtn.disabled = pageCourante <= 1;
        nextBtn.disabled = pageCourante >= totalPages;

        // Message si aucun résultat
        if (logs.length === 0) {
            message.textContent = "Aucun log trouvé.";
            message.classList.remove("hidden");
        } else {
            message.classList.add("hidden");
        }

        tbody.innerHTML = "";

        logs.forEach(function (log) {
            tbody.appendChild(construireLigne(log));
        });
    }

    /* Construit une ligne <tr> au nouveau format visuel */
    function construireLigne(log) {
        const tr = document.createElement("tr");

        const date = new Date(log["@timestamp"] || log.timestamp || "");
        const dateAffichee = Number.isNaN(date.getTime()) ? "—" : date.toLocaleString("fr-FR", {
            day: "2-digit",
            month: "2-digit",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit"
        });
        tr.insertCell().textContent = dateAffichee;

        const levelCell = tr.insertCell();
        const level = log.display_level;
        const status = Object.hasOwn(STATUTS, level) ? STATUTS[level] : null;
        if (status) {
            const badge = document.createElement("span");
            badge.classList.add("status-badge", status.classe);
            badge.textContent = status.libelle;
            levelCell.appendChild(badge);
        } else {
            levelCell.textContent = level || "—";
        }
        tr.insertCell().textContent = log.display_service || "—";
        const summary = document.createElement("span");
        summary.className = "logs-message-preview";
        summary.textContent = log.display_message || "—";
        tr.insertCell().appendChild(summary);

        const button = document.createElement("button");
        button.type = "button";
        button.className = "logs-table-button";
        button.textContent = "Détails";
        button.addEventListener("click", () => {
            logDetailsContent.textContent = JSON.stringify(log, null, 2);
            logDetails.showModal();
        });
        tr.insertCell().appendChild(button);
        return tr;
    }

    sortButtons.forEach((button) => {
        button.addEventListener("click", () => {
            const next = button.dataset.sort;
            sortOrder = next === sortColumn && sortOrder === "asc" ? "desc" : "asc";
            sortColumn = next;
            latestImported.setAttribute("aria-pressed", "false");
            sortButtons.forEach((item) => item.closest("th").setAttribute("aria-sort",
                item === button ? (sortOrder === "asc" ? "ascending" : "descending") : "none"));
            loadLogs();
        });
    });

    latestImported.addEventListener("click", () => {
        sortColumn = "ingest";
        sortOrder = "desc";
        latestImported.setAttribute("aria-pressed", "true");
        sortButtons.forEach((button) => button.closest("th").setAttribute("aria-sort", "none"));
        loadLogs();
    });

    exportBtn.addEventListener("click", async () => {
        exporting = true;
        exportBtn.disabled = true;
        exportMessage.classList.remove("hidden");
        exportMessage.textContent = "Préparation de l’export CSV…";
        try {
            const response = await fetch(API_URL + "/export?" + queryParams());
            if (!response.ok) {
                const data = await response.json().catch(() => ({}));
                throw new Error(data.error || "Impossible d’exporter les logs.");
            }
            const url = URL.createObjectURL(await response.blob());
            const link = document.createElement("a");
            link.href = url;
            link.download = "logs.csv";
            link.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
            exportMessage.textContent = "Export CSV téléchargé.";
        } catch (error) {
            exportMessage.textContent = error.message;
        } finally {
            exporting = false;
            exportBtn.disabled = Boolean(requeteEnCours) || total === 0;
        }
    });

    /* Ligne de chargement */
    function afficherChargement() {
        exportBtn.disabled = true;
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        message.classList.add("hidden");
        tbody.innerHTML =
            '<tr><td colspan="5">Chargement...</td></tr>';
    }

    /* Affichage d'une erreur API */
    function afficherErreur(texte) {
        tbody.innerHTML =
            '<tr><td colspan="5">Impossible de charger les logs.</td></tr>';
        message.textContent = texte;
        message.classList.remove("hidden");

        totalBadge.textContent = "0 résultats";
        logsCount.textContent = "0 log";
    }


    /* Événements */
    function rechercher(recordHistory = true) {
        clearTimeout(searchTimer);
        criteresAppliques = new URLSearchParams();
        for (const [name, field] of Object.entries({
            q: logSearch, sensor_id: sensorFilter, zone: zoneFilter, status: statusFilter, log_type: categoryFilter
        })) {
            const value = field.value.trim();
            if (value) criteresAppliques.set(name, value);
        }
        loadLogs(1, recordHistory);
    }

    searchBtn.addEventListener("click", () => rechercher());

    statusFilter.addEventListener("change", () => rechercher());
    categoryFilter.addEventListener("change", () => rechercher());

    for (const field of [logSearch, sensorFilter, zoneFilter]) {
        field.addEventListener("input", (event) => {
            if (event.isComposing) return;
            clearTimeout(searchTimer);
            requeteEnCours?.abort();
            searchTimer = setTimeout(() => rechercher(false), 250);
        });
        field.addEventListener("keydown", function (event) {
            if (event.key === "Enter") rechercher();
        });
    }

    resetBtn.addEventListener("click", function () {
        logSearch.value = "";
        sensorFilter.value = "";
        zoneFilter.value = "";
        statusFilter.value = "";
        categoryFilter.value = "";
        rechercher();
    });

    prevBtn.addEventListener("click", function () {
        if (pageCourante > 1) {
            loadLogs(pageCourante - 1);
        }
    });

    nextBtn.addEventListener("click", function () {
        if (pageCourante < totalPages) {
            loadLogs(pageCourante + 1);
        }
    });

    /* Chargement initial à l'ouverture de la page */
    loadLogs();
});