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
    const statusFilter = document.getElementById("statusFilter");

    const searchBtn = document.getElementById("searchBtn");
    const resetBtn  = document.getElementById("resetBtn");

    // Nombre de lignes par page
    const LIGNES_PAR_PAGE = 10;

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

    /* Chargement depuis l'API avec les filtres actifs */
    async function loadLogs(page = 1) {
        requeteEnCours?.abort();
        const requete = new AbortController();
        requeteEnCours = requete;
        afficherChargement();

        const params = new URLSearchParams(criteresAppliques);
        params.set("page", page);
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
            afficher();

        } catch (error) {
            if (requete.signal.aborted) return;
            logs = [];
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
        const valeurs = [
            dateAffichee,
            log.sensor_id || "—",
            log.zone || "—",
            formaterNombre(log.temperature, " °C"),
            formaterNombre(log.humidity, " %"),
            formaterNombre(log.co2, " ppm")
        ];
        for (const valeur of valeurs) {
            tr.insertCell().textContent = valeur;
        }

        const celluleStatut = tr.insertCell();
        const statut = STATUTS[log.measurement_status];
        if (statut) {
            const badge = document.createElement("span");
            badge.classList.add("status-badge", statut.classe);
            badge.title = "Statut calculé sur les mesures disponibles";
            const point = document.createElement("i");
            point.setAttribute("aria-hidden", "true");
            badge.append(point, statut.libelle);
            celluleStatut.appendChild(badge);
        } else {
            celluleStatut.textContent = "—";
        }
        return tr;
    }

    function formaterNombre(valeur, unite) {
        const valide = typeof valeur === "number" || (typeof valeur === "string" && valeur.trim());
        const nombre = valide ? Number(valeur) : NaN;
        return Number.isFinite(nombre)
            ? nombre.toLocaleString("fr-FR", { maximumFractionDigits: 1 }) + unite
            : "—";
    }

    /* Ligne de chargement */
    function afficherChargement() {
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        message.classList.add("hidden");
        tbody.innerHTML =
            '<tr><td colspan="7">Chargement...</td></tr>';
    }

    /* Affichage d'une erreur API */
    function afficherErreur(texte) {
        tbody.innerHTML =
            '<tr><td colspan="7">Impossible de charger les logs.</td></tr>';
        message.textContent = texte;
        message.classList.remove("hidden");

        totalBadge.textContent = "0 résultats";
        logsCount.textContent = "0 log";
    }


    /* Événements */
    function rechercher() {
        criteresAppliques = new URLSearchParams();
        for (const [name, field] of Object.entries({
            q: logSearch, sensor_id: sensorFilter, zone: zoneFilter, status: statusFilter
        })) {
            const value = field.value.trim();
            if (value) criteresAppliques.set(name, value);
        }
        loadLogs();
    }

    searchBtn.addEventListener("click", rechercher);

    statusFilter.addEventListener("change", rechercher);

    for (const field of [logSearch, sensorFilter, zoneFilter]) {
        field.addEventListener("keydown", function (event) {
            if (event.key === "Enter") rechercher();
        });
    }

    resetBtn.addEventListener("click", function () {
        logSearch.value = "";
        sensorFilter.value = "";
        zoneFilter.value = "";
        statusFilter.value = "";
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