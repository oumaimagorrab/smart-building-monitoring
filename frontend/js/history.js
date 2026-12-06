/* =========================================
   Historique des importations — SmartBuilding
   Connexion API + rendu du nouveau style
   (icônes fichier, pastilles de statut,
   recherche, filtre et pagination)
========================================= */

const API_URL = window.location.pathname.startsWith("/frontend/")
    ? "/api/uploads"
    : `http://${window.location.hostname || "localhost"}:5000/api/uploads`;

document.addEventListener("DOMContentLoaded", function () {

    const tbody        = document.getElementById("historyTable");
    const message      = document.getElementById("historyMessage");
    const searchInput  = document.getElementById("historySearch");
    const statusFilter = document.getElementById("historyStatusFilter");
    const refreshBtn   = document.getElementById("refreshBtn");
    const totalBadge   = document.getElementById("totalBadge");
    const countLabel   = document.getElementById("historyCount");
    const prevBtn      = document.getElementById("prevPage");
    const nextBtn      = document.getElementById("nextPage");
    const pageNumber   = document.getElementById("pageNumber");

    // Nombre de lignes par page
    const LIGNES_PAR_PAGE = 5;

    // Données brutes reçues de l'API
    let importations = [];
    let pageCourante = 1;

    /* Icônes SVG réutilisables (fichier CSV / fichier JSON) */
    const ICONE_FICHIER =
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>' +
        '<path d="M14 2v6h6"/><path d="M8 13h8M8 17h5"/></svg>';

    const ICONE_JSON =
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M8 3H7a2 2 0 0 0-2 2v4a2 2 0 0 1-2 2 2 2 0 0 1 2 2v4a2 2 0 0 0 2 2h1"/>' +
        '<path d="M16 3h1a2 2 0 0 1 2 2v4a2 2 0 0 0 2 2 2 2 0 0 0-2 2v4a2 2 0 0 1-2 2h-1"/></svg>';


    /* Chargement depuis l'API backend */
    async function chargerHistorique() {
        afficherChargement();

        try {
            const response = await fetch(API_URL, { signal: AbortSignal.timeout(8000) });
            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || "Erreur de chargement.");
            }

            importations = data.uploads || [];
            pageCourante = 1;
            afficher();

        } catch (error) {
            importations = [];
            const detail = error.name === "TimeoutError"
                ? "Le serveur ne répond pas. Réessaie avec le bouton Actualiser."
                : error.message;
            afficherErreur(detail);
        }
    }

    /* Filtrage : recherche texte + statut */
    function obtenirFiltres() {
        const terme = searchInput.value.trim().toLowerCase();
        const statut = statusFilter.value;

        return importations.filter(function (item) {
            const nom = (item.filename || "").toLowerCase();
            const correspondNom = nom.includes(terme);
            const correspondStatut =
                statut === "all" || normaliserStatut(item.status) === statut;
            return correspondNom && correspondStatut;
        });
    }

    /* Rendu du tableau */
    function afficher() {
        const filtres = obtenirFiltres();
        const nbPages = Math.max(Math.ceil(filtres.length / LIGNES_PAR_PAGE), 1);

        // Clamp de la page courante
        if (pageCourante > nbPages) pageCourante = nbPages;

        const debut = (pageCourante - 1) * LIGNES_PAR_PAGE;
        const lignes = filtres.slice(debut, debut + LIGNES_PAR_PAGE);

        // Badge + compteur (basés sur le total, pas sur les filtres)
        totalBadge.textContent =
            importations.length + " importations au total";
        countLabel.textContent =
            filtres.length + " importation" + (filtres.length > 1 ? "s" : "");
        pageNumber.textContent = pageCourante;

        prevBtn.disabled = pageCourante <= 1;
        nextBtn.disabled = pageCourante >= nbPages;

        // Message si aucun résultat
        if (filtres.length === 0) {
            message.textContent = importations.length === 0
                ? "Aucune importation enregistrée."
                : "Aucune importation ne correspond à votre recherche.";
            message.classList.remove("hidden");
        } else {
            message.classList.add("hidden");
        }

        // Construction des lignes
        tbody.innerHTML = "";

        lignes.forEach(function (item) {
            tbody.appendChild(construireLigne(item));
        });
    }

    /* Construit une ligne <tr> au nouveau format visuel */
    function construireLigne(upload) {
        const estJson = (upload.filename || "").endsWith(".json");
        const icone = estJson ? ICONE_JSON : ICONE_FICHIER;
        const classeIcone = estJson ? "history-file-icon json" : "history-file-icon";

        const statut = normaliserStatut(upload.status);
        const libelleStatut = statut === "success" ? "Réussie" : "Échouée";

        const date = new Date(upload.date).toLocaleString("fr-FR", {
            day: "numeric",
            month: "short",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit"
        });

        const nbLogs = upload.logs_count ?? 0;

        const tr = document.createElement("tr");

        // Nom du fichier avec icône
        const tdNom = document.createElement("td");
        tdNom.innerHTML =
            '<span class="history-file">' +
                '<span class="' + classeIcone + '">' + icone + "</span>" +
                echapperHtml(upload.filename || "-") +
            "</span>";

        // Date et heure d'importation
        const tdDate = document.createElement("td");
        tdDate.textContent = date;

        // Nombre de logs
        const tdLogs = document.createElement("td");
        tdLogs.textContent = nbLogs + " logs";

        // Pastille de statut avec point coloré
        const tdStatut = document.createElement("td");
        tdStatut.innerHTML =
            '<span class="status-badge ' + statut + '">' +
                "<i></i>" + libelleStatut +
            "</span>";

        tr.appendChild(tdNom);
        tr.appendChild(tdDate);
        tr.appendChild(tdLogs);
        tr.appendChild(tdStatut);

        return tr;
    }

    /* Normalise le statut API -> "success" | "error" */
    function normaliserStatut(status) {
        return status === "success" ? "success" : "error";
    }

    /* Évite l'injection HTML dans les noms de fichiers */
    function echapperHtml(texte) {
        const div = document.createElement("div");
        div.textContent = texte;
        return div.innerHTML;
    }

    /* Ligne de chargement */
    function afficherChargement() {
        message.classList.add("hidden");
        tbody.innerHTML =
            '<tr><td colspan="4">Chargement...</td></tr>';
    }

    /* Affichage d'une erreur API */
    function afficherErreur(texte) {
        tbody.innerHTML =
            '<tr><td colspan="4">Impossible de charger l\'historique.</td></tr>';
        message.textContent = texte;
        message.classList.remove("hidden");

        totalBadge.textContent = "0 importations au total";
        countLabel.textContent = "0 importations";
    }


    /* Événements */
    searchInput.addEventListener("input", function () {
        pageCourante = 1;
        afficher();
    });

    statusFilter.addEventListener("change", function () {
        pageCourante = 1;
        afficher();
    });

    prevBtn.addEventListener("click", function () {
        if (pageCourante > 1) {
            pageCourante--;
            afficher();
        }
    });

    nextBtn.addEventListener("click", function () {
        pageCourante++;
        afficher();
    });

    /* Actualiser : animation puis nouvel appel API */
    refreshBtn.addEventListener("click", function () {
        refreshBtn.classList.add("spinning");
        chargerHistorique().finally(function () {
            refreshBtn.classList.remove("spinning");
        });
    });

    /* Chargement initial à l'ouverture de la page */
    chargerHistorique();
});