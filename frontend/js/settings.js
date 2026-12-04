/* =========================================
   Paramètres — SmartBuilding
   Interrupteurs, intervalle de collecte
   et bouton Enregistrer (démonstration)
========================================= */

document.addEventListener("DOMContentLoaded", function () {

    const saveBtn       = document.getElementById("saveBtn");
    const message       = document.getElementById("settingsMessage");
    const toggleCollecte = document.getElementById("toggleCollecte");
    const toggleAlertes  = document.getElementById("toggleAlertes");
    const intervalSelect = document.getElementById("intervalSelect");

    /* Libellés lisibles pour le message de confirmation */
    const LIBELLES_INTERVALLE = {
        "10":  "10 secondes",
        "30":  "30 secondes",
        "60":  "1 minute",
        "300": "5 minutes"
    };

    /* Enregistrement : affiche un récapitulatif des préférences
       (en démonstration, rien n'est persisté) */
    saveBtn.addEventListener("click", function () {
        const collecte = toggleCollecte.checked ? "activée" : "désactivée";
        const alertes  = toggleAlertes.checked ? "activées" : "désactivées";
        const intervalle = LIBELLES_INTERVALLE[intervalSelect.value] || intervalSelect.value;

        message.textContent =
            "Préférences enregistrées : collecte " + collecte +
            ", alertes " + alertes +
            ", intervalle de collecte " + intervalle + ".";

        message.classList.remove("hidden");

        // Masque le message après 5 secondes
        setTimeout(function () {
            message.classList.add("hidden");
        }, 5000);
    });
});