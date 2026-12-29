// Shared dashboard shell. Each page supplies its own title and active destination.
const layout = {
    sidebar: `<aside class="sidebar" aria-label="Espace de gestion">

        <!-- Logo -->
        <div class="brand">
            <div class="brand-icon">
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                    <rect x="4" y="3" width="16" height="18" rx="1"/>
                    <path d="M9 21v-4h6v4"/>
                    <path d="M8 7h2M14 7h2M8 11h2M14 11h2"/>
                </svg>
            </div>
            <div>
                <h2>Smart<span>Building</span></h2>
                <small>MONITORING PLATFORM</small>
            </div>
        </div>

        <!-- Sélecteur de campus -->
        <div class="campus-selector">
            <div class="campus-icon">
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M3 21h18"/>
                    <path d="M5 21V8l7-5 7 5v13"/>
                    <path d="M9 21v-6h6v6"/>
                </svg>
            </div>
            <div>
                <strong>Campus intelligent</strong>
                <small>Espace de supervision</small>
            </div>
            <span class="campus-arrow">
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="m6 9 6 6 6-6"/>
                </svg>
            </span>
        </div>

        <p class="sidebar-label">ESPACE DE GESTION</p>

        <nav aria-label="Navigation principale">
            <a href="index.html">
                <span class="nav-icon">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <rect x="3" y="3" width="7" height="9" rx="1"/>
                        <rect x="14" y="3" width="7" height="5" rx="1"/>
                        <rect x="14" y="12" width="7" height="9" rx="1"/>
                        <rect x="3" y="16" width="7" height="5" rx="1"/>
                    </svg>
                </span>
                Accueil
            </a>

            <a href="import.html">
                <span class="nav-icon">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M12 3v12"/><path d="m7 10 5 5 5-5"/>
                        <path d="M5 21h14"/>
                    </svg>
                </span>
                Importer des logs
            </a>

            <a href="history.html">
                <span class="nav-icon">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <circle cx="12" cy="12" r="9"/>
                        <path d="M12 7v5l3 3"/>
                    </svg>
                </span>
                Historique des imports
            </a>

            <a href="logs.html">
                <span class="nav-icon">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <circle cx="11" cy="11" r="7"/>
                        <path d="m21 21-4.3-4.3"/>
                    </svg>
                </span>
                Recherche des logs
            </a>

            <a href="search-history.html">
                <span class="nav-icon">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <circle cx="11" cy="11" r="7"/>
                        <path d="M11 7v4l2 1m3 4 4 4"/>
                    </svg>
                </span>
                Historique des recherches
            </a>

            <a role="link" aria-disabled="true">
                <span class="nav-icon">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                        <path d="M3 4v16h18M7 15l4-5 4 3 5-6"/>
                    </svg>
                </span>
                Dashboard Kibana
            </a>

            <a href="settings.html">
                <span class="nav-icon">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3"/>
                        <path d="M2 14h4M10 8h4M18 16h4"/>
                    </svg>
                </span>
                Paramètres
            </a>
        </nav>

        <div class="sidebar-bottom">
            <div class="system-status">
                <span class="online-dot"></span>
                <div>
                    <strong>Système opérationnel</strong>
                    <small>Environnement de démonstration</small>
                </div>
            </div>

            <div class="sidebar-footer">
                <span class="footer-iot">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <circle cx="12" cy="12" r="2"/>
                        <path d="M7.5 7.5a6.4 6.4 0 0 0 0 9"/><path d="M16.5 7.5a6.4 6.4 0 0 1 0 9"/>
                        <path d="M4.6 4.6a10.5 10.5 0 0 0 0 14.8"/><path d="M19.4 4.6a10.5 10.5 0 0 1 0 14.8"/>
                    </svg>
                    Monitoring IoT
                </span>
                <span class="footer-expand">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M8 3H5a2 2 0 0 0-2 2v3"/><path d="M21 8V5a2 2 0 0 0-2-2h-3"/>
                        <path d="M3 16v3a2 2 0 0 0 2 2h3"/><path d="M16 21h3a2 2 0 0 0 2-2v-3"/>
                    </svg>
                </span>
            </div>
        </div>

    </aside>`,
    topbar: `<header class="topbar">

            <div class="breadcrumb">
                <span class="breadcrumb-icon">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M3 21h18"/>
                        <path d="M5 21V8l7-5 7 5v13"/>
                        <path d="M9 21v-6h6v6"/>
                    </svg>
                </span>
                <span>Espace de gestion</span>
                <span class="breadcrumb-sep">/</span>
                <strong data-page-title></strong>
            </div>

            <div class="topbar-right">
                <span class="demo-status">
                    <i></i> Démonstration
                </span>

                <span class="notification-icon">
                    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/>
                        <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>
                    </svg>
                </span>

                <div class="user-avatar">OG</div>

                <div class="user-details">
                    <strong>Oumaima Gorrab</strong>
                    <small>Administratrice</small>
                </div>
            </div>

        </header>`,
    footer: `<footer class="page-footer">
            <span>© 2026 SmartBuilding. Tous droits réservés.</span>

            <span class="footer-right">
                <i></i> Tous les services de démo sont disponibles
                &nbsp; | &nbsp; v1.0.0
            </span>
        </footer>`,
};

for (const slot of document.querySelectorAll("[data-layout]")) {
    const markup = layout[slot.dataset.layout];
    const template = document.createElement("template");
    template.innerHTML = markup;
    slot.replaceWith(template.content);
}

const pageTitle = document.querySelector(".topbar [data-page-title]");
pageTitle.textContent = document.body.dataset.pageTitle;
const currentPage = location.pathname.split("/").pop() || "index.html";
const currentLink = [...document.querySelectorAll(".sidebar nav a[href]")]
    .find(link => link.getAttribute("href") === currentPage);
if (currentLink) {
    currentLink.classList.add("active");
    currentLink.setAttribute("aria-current", "page");
}
