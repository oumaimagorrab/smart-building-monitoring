
const fileInput = document.getElementById("fileInput");
const browseBtn = document.getElementById("browseBtn");
const dropZone = document.getElementById("dropZone");
const fileInfo = document.getElementById("fileInfo");
const fileName = document.getElementById("fileName");
const fileSize = document.getElementById("fileSize");
const removeFile = document.getElementById("removeFile");
const uploadBtn = document.getElementById("uploadBtn");
const resultMessage = document.getElementById("resultMessage");

const progress = document.getElementById("uploadProgress");
const progressText = document.getElementById("uploadProgressText");
const progressBlock = document.getElementById("uploadProgressBlock");
const recentBody = document.getElementById("recentUploads");
const recentMessage = document.getElementById("recentUploadsMessage");
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const apiBase = location.pathname.startsWith("/frontend/")
    ? location.origin
    : "http://" + (location.hostname || "localhost") + ":5000";
const formats = ["CSV", "JSON", "TXT"];

let selectedFile = null;
let uploading = false;

function extensionOf(name) {
    return name.includes(".") ? name.split(".").pop().toUpperCase() : "";
}

// Ouvrir le sélecteur de fichiers
browseBtn.addEventListener("click", () => {
    fileInput.click();
});

// Sélectionner un fichier
fileInput.addEventListener("change", (event) => {
    const file = event.target.files[0];

    if (file) {
        selectFile(file);
    }
});

// Vérifier et afficher le fichier
function selectFile(file) {
    if (uploading) return;
    clearSelection();
    const extension = extensionOf(file.name);
    if (!formats.includes(extension)) {
        showMessage("Format non accepté. Utilisez CSV, JSON ou TXT.", "error");
        return;
    }
    if (file.size === 0 || file.size > MAX_UPLOAD_BYTES) {
        showMessage(file.size === 0 ? "Le fichier est vide." :
            "Fichier trop volumineux. La taille maximale est de 10 Mio.", "error");
        return;
    }

    selectedFile = file;
    fileName.textContent = file.name;
    fileSize.textContent = extension + " · " + formatFileSize(file.size);
    fileInfo.classList.remove("hidden");
    uploadBtn.disabled = false;
}

function formatFileSize(bytes) {
    if (!Number.isFinite(bytes)) return "—";
    if (bytes < 1024) return bytes + " octets";
    const unit = bytes < 1024 * 1024 ? [1024, "Kio"] : [1024 * 1024, "Mio"];
    return (bytes / unit[0]).toLocaleString("fr-FR", { maximumFractionDigits: 2 }) + " " + unit[1];
}

function clearSelection() {
    selectedFile = null;
    fileInput.value = "";
    fileInfo.classList.add("hidden");
    uploadBtn.disabled = true;
    progressBlock.classList.add("hidden");
    resultMessage.classList.add("hidden");
}

removeFile.addEventListener("click", clearSelection);

// Glisser-déposer
dropZone.addEventListener("dragover", (event) => {
    event.preventDefault();
    if (!uploading) dropZone.classList.add("drag-over");
});

dropZone.addEventListener("dragleave", () => {
    dropZone.classList.remove("drag-over");
});

dropZone.addEventListener("drop", (event) => {
    event.preventDefault();
    dropZone.classList.remove("drag-over");

    if (uploading) return;
    if (event.dataTransfer.files.length > 1) {
        clearSelection();
        showMessage("Déposez un seul fichier à la fois.", "error");
        return;
    }
    const file = event.dataTransfer.files[0];

    if (file) {
        selectFile(file);
    }
});

function sendFile(file, token) {
    return new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        const form = new FormData();
        form.append("file", file);
        xhr.upload.addEventListener("progress", (event) => {
            if (!event.lengthComputable) return;
            const percent = Math.min(100, Math.floor(event.loaded * 100 / event.total));
            progress.value = percent;
            progressText.textContent = "Envoi du fichier · " + percent + " %";
        });
        xhr.upload.addEventListener("load", () => {
            progress.value = 100;
            progressText.textContent = "Envoi terminé · traitement en cours. Gardez cette page ouverte.";
        });
        xhr.open("POST", apiBase + "/api/upload");
        xhr.withCredentials = true;
        xhr.responseType = "json";
        // Large imports can still be processing after the file transfer has finished.
        xhr.timeout = 0;
        xhr.setRequestHeader("X-CSRFToken", token);
        xhr.onload = () => {
            if (xhr.status >= 200 && xhr.status < 300 && xhr.response) {
                resolve(xhr.response);
            } else {
                const fallback = xhr.status === 413 ? "La taille maximale est de 10 Mio." :
                    "Le serveur n’a pas pu importer le fichier (HTTP " + xhr.status + ").";
                reject(new Error(xhr.response?.error || fallback));
            }
        };
        xhr.onerror = () => reject(new Error("Connexion au serveur interrompue."));
        xhr.send(form);
    });
}

uploadBtn.addEventListener("click", async () => {
    if (!selectedFile || uploading) return;
    uploading = true;
    uploadBtn.disabled = browseBtn.disabled = removeFile.disabled = fileInput.disabled = true;
    resultMessage.classList.add("hidden");
    progressBlock.classList.remove("hidden");
    progress.removeAttribute("value");
    progressText.textContent = "Préparation de l’envoi…";
    let attempted = false;

    try {
        const response = await fetch(apiBase + "/api/csrf-token", {
            credentials: "include", cache: "no-store", signal: AbortSignal.timeout(8000)
        });
        const token = await response.json().catch(() => ({}));
        if (!response.ok || !token.csrf_token) {
            throw new Error(token.error || "Impossible de préparer l’importation.");
        }
        progressText.textContent = "Envoi du fichier…";
        attempted = true;
        const data = await sendFile(selectedFile, token.csrf_token);
        clearSelection();
        progress.value = 100;
        progressBlock.classList.remove("hidden");
        progressText.textContent = "Importation terminée · 100 %";
        showMessage("Importation réussie. " + data.logs_count + " log(s) importé(s).", "success");
    } catch (error) {
        progressBlock.classList.add("hidden");
        showMessage(error instanceof TypeError || error.name === "TimeoutError"
            ? "Impossible de joindre le serveur pour préparer l’importation." : error.message, "error");
    } finally {
        uploading = false;
        browseBtn.disabled = removeFile.disabled = fileInput.disabled = false;
        uploadBtn.disabled = !selectedFile;
        if (attempted) loadRecentUploads();
    }
});

const recentState = document.getElementById("recentUploadsState");
const recentColumns = document.getElementById("recentUploadsColumns");
const recentRefresh = document.getElementById("recentUploadsRefresh");
const recentRow = document.getElementById("recentUploadRow");

const recentFormats = {
    CSV: "M9 12h6v5H9zM9 14.5h6m-3-2.5v5",
    JSON: "M11 11h-1v2l-1 1 1 1v2h1m2-6h1v2l1 1-1 1v2h-1",
    TXT: "M9 12h6m-6 3h6m-6 3h4"
};

function renderRecentUpload(upload) {
    const row = recentRow.content.cloneNode(true);
    const format = extensionOf(upload.filename);
    const knownFormat = formats.includes(format);
    const date = new Date(upload.date);
    const status = upload.status === "success" ? ["success", "Succès"] :
        upload.status === "pending" ? ["warning", "En attente"] : ["error", "Échec"];

    row.querySelector(".recent-filename").textContent = upload.filename;
    row.querySelector(".recent-type").textContent = format || "Type inconnu";
    row.querySelector(".recent-file-icon").dataset.format = knownFormat ? format : "";
    row.querySelector(".recent-format-mark").setAttribute("d", knownFormat ? recentFormats[format] : recentFormats.TXT);
    const time = row.querySelector(".recent-date");
    time.textContent = "—";
    if (upload.date && !Number.isNaN(date.getTime())) {
        time.dateTime = date.toISOString();
        time.textContent = date.toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" });
    }
    row.querySelector(".recent-size").textContent = formatFileSize(upload.size_bytes);
    row.querySelector(".status-badge").classList.add(status[0]);
    row.querySelector(".recent-status").textContent = status[1];
    return row;
}

function showRecentState(state, message) {
    recentState.dataset.state = state;
    recentState.classList.toggle("hidden", state === "ready");
    recentMessage.textContent = message;
}

let recentRequest = 0;
async function loadRecentUploads() {
    const request = ++recentRequest;
    recentRefresh.disabled = true;
    recentBody.setAttribute("aria-busy", "true");
    showRecentState("loading", "Chargement des imports récents…");
    try {
        const response = await fetch(apiBase + "/api/uploads?limit=5", {
            cache: "no-store", signal: AbortSignal.timeout(8000)
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error);
        if (request !== recentRequest) return;
        const rows = data.uploads.map(renderRecentUpload);
        recentBody.replaceChildren(...rows);
        recentColumns.classList.toggle("hidden", !rows.length);
        showRecentState(rows.length ? "ready" : "empty", rows.length ? "" : "Aucun import récent");
    } catch {
        if (request === recentRequest) showRecentState("error", "Impossible de récupérer les imports récents. Réessayez avec Actualiser.");
    } finally {
        if (request === recentRequest) {
            recentRefresh.disabled = false;
            recentBody.removeAttribute("aria-busy");
        }
    }
}

recentRefresh.addEventListener("click", loadRecentUploads);
loadRecentUploads();

// Afficher un message
function showMessage(message, type) {
    resultMessage.textContent = message;
    resultMessage.className = `result-message ${type}`;
}

