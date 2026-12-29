const dateTime = new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "short" });
const levels = {
    normal: { label: "Normal", style: "success" },
    warning: { label: "Alerte", style: "warning" },
    critical: { label: "Critique", style: "error" }
};

export function createLogRow(log, onDetails) {
    const row = document.createElement("tr");
    const date = new Date(log["@timestamp"] || log.timestamp || "");
    row.insertCell().textContent = Number.isNaN(date.getTime()) ? "—" : dateTime.format(date);

    const level = log.display_level;
    const levelCell = row.insertCell();
    if (Object.hasOwn(levels, level)) {
        const badge = document.createElement("span");
        badge.className = "status-badge " + levels[level].style;
        badge.textContent = levels[level].label;
        levelCell.append(badge);
    } else {
        levelCell.textContent = level || "—";
    }
    row.insertCell().textContent = log.display_service || "—";
    const summary = document.createElement("span");
    summary.className = "logs-message-preview";
    summary.textContent = log.display_message || "—";
    row.insertCell().append(summary);

    const button = document.createElement("button");
    button.type = "button";
    button.className = "logs-table-button";
    button.textContent = "Détails";
    button.addEventListener("click", () => onDetails(log));
    row.insertCell().append(button);
    return row;
}
