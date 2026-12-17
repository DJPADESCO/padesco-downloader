const analyzeButton = document.getElementById("analyze");
const pasteButton = document.getElementById("paste");
const urlInput = document.getElementById("url");
const statusText = document.getElementById("status");
const box = document.querySelector(".download-box");

let mode = "simple";
let current = null;
let currentUrl = "";
let choice = {};
let busy = false;

function make(parent, tag, text, className) {
    const element = document.createElement(tag);
    if (text) element.textContent = text;
    if (className) element.className = className;
    if (tag === "button") element.type = "button";
    parent.appendChild(element);
    return element;
}

const tabs = document.createElement("div");
tabs.className = "tabs";
box.prepend(tabs);
const notice = document.createElement("p");
notice.className = "notice";
notice.textContent = "Espace réservé aux DJ, vidéastes et graphistes. Les fichiers en haute qualité prennent beaucoup d'espace. Si ce n'est pas ton cas, utilise le mode Simple.";
tabs.after(notice);
const result = document.createElement("div");
result.id = "result";
const panel = document.createElement("div");
panel.id = "panel";
statusText.after(result);
result.after(panel);

function setStatus(message, isError = false) {
    statusText.textContent = message;
    statusText.classList.toggle("error", isError);
}

function setBusy(value) {
    busy = value;
    analyzeButton.disabled = value;
    document.querySelectorAll(".tabs button, #result button").forEach((button) => button.disabled = value);
}

function formatDuration(seconds) {
    const total = Math.round(seconds);
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const rest = String(total % 60).padStart(2, "0");
    return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${rest}` : `${minutes}:${rest}`;
}

function formatSize(bytes) {
    if (!bytes) return "taille inconnue";
    if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} Ko`;
    return `${(bytes / 1048576).toFixed(1)} Mo`;
}

function chips(title, options, key) {
    make(result, "h3", title);
    const row = make(result, "div", "", "chips");
    options.forEach(([value, label]) => {
        const chip = make(row, "button", label, "chip");
        chip.classList.toggle("selected", choice[key] === value);
        chip.addEventListener("click", () => {
            choice[key] = value;
            if (key === "kind") choice = defaults(value);
            panel.replaceChildren();
            setStatus("");
            render();
        });
    });
}

function defaults(kind) {
    const pro = mode === "pro";
    if (kind === "video") return { kind, quality: (current.qualities || [])[0] || null, format: pro ? "original" : "mp4" };
    if (kind === "audio") return { kind, format: pro ? "original" : "mp3", bitrate: pro ? "320" : "192" };
    return { kind, format: "original" };
}

function initialChoice() {
    if (current.type === "playlist") return defaults("video");
    if (current.type === "video") {
        return defaults(current.qualities.length ? "video" : "audio");
    }
    if (current.type === "file") {
        return { kind: current.mime.startsWith("image/") ? "image" : "file", format: "original" };
    }
    return {};
}

function render() {
    result.replaceChildren();
    if (!current) return;

    if (current.type === "video" && current.thumbnail) {
        const image = make(result, "img");
        image.src = current.thumbnail;
        image.alt = "";
        image.referrerPolicy = "no-referrer";
    }

    make(result, "h2", current.title);

    if (current.type === "playlist") {
        make(result, "p", `${current.platform} · ${current.count} éléments`, "meta");
        renderPlaylist();
        
        
        return;
    }

    const imageFormats = [["original", "Original"], ["jpg", "JPG"], ["png", "PNG"]];

    if (current.type === "file") {
        make(result, "p", `${current.mime} · ${formatSize(current.size)}`, "meta");
        if (choice.kind === "image" && mode === "pro") chips("Format", imageFormats, "format");
    } else {
        const duration = current.duration ? ` · ${formatDuration(current.duration)}` : "";
        make(result, "p", `${current.platform}${duration}`, "meta");

        const kinds = [];
        if (current.qualities.length) kinds.push(["video", "Vidéo"]);
        if (current.audio.length) kinds.push(["audio", "Audio"]);
        if (mode === "pro" && current.thumbnail) kinds.push(["image", "Image"]);
        chips("Type", kinds, "kind");

        if (choice.kind === "video") {
            const details = current.details.video;
            chips("Qualité", current.qualities.map((height) => [height, `${height}p`]), "quality");
            if (mode === "pro") {
                const row = details.find((item) => item.height === choice.quality);
                if (row) {
                    const parts = [
                        row.fps && `${Math.round(row.fps)} images/s`,
                        row.codec,
                        row.bitrate && `${Math.round(row.bitrate)} kbit/s`,
                        `poids estimé : ${formatSize(row.size)}`
                    ];
                    make(result, "p", parts.filter(Boolean).join(" · "), "meta");
                }
            }
            chips("Format", [["original", "Original"], ["mp4", "MP4"], ["mkv", "MKV"], ["avi", "AVI"]], "format");
        }

        if (choice.kind === "audio") {
            if (mode === "pro") {
                const source = current.details.audio;
                const parts = [source.codec, source.bitrate && `${Math.round(source.bitrate)} kbit/s`].filter(Boolean);
                if (parts.length) make(result, "p", `Source : ${parts.join(" · ")}`, "meta");
            }
            const names = ["original", "mp3", "m4a", "aac", "opus", "vorbis", "flac", "wav"];
            chips("Format", names.map((name) => [name, name === "original" ? "Original" : name === "vorbis" ? "OGG" : name.toUpperCase()]), "format");
            if (choice.format === "mp3") {
                chips("Débit", ["128", "192", "320"].map((rate) => [rate, `${rate} kbit/s`]), "bitrate");
            }
        }

        if (choice.kind === "image") chips("Format", imageFormats, "format");

        if (mode === "pro") {
            make(result, "p", "On ne peut pas dépasser la qualité de la source. Convertir en WAV, FLAC ou PNG alourdit le fichier sans l'améliorer.", "meta");
        }
    }

    const button = make(result, "button", "Télécharger", "primary");
    button.disabled = busy;
    button.addEventListener("click", () => download(false));
}

function setMode(value) {
    mode = value;
    tabs.querySelectorAll("button").forEach((button) => button.classList.toggle("selected", button.dataset.mode === value));
    notice.hidden = value !== "pro";
    panel.replaceChildren();
    if (current) {
        choice = initialChoice();
        setStatus("");
        render();
    }
}

[["simple", "Simple"], ["pro", "Pro"]].forEach(([value, label]) => {
    const button = make(tabs, "button", label);
    button.dataset.mode = value;
    button.addEventListener("click", () => setMode(value));
});

function showConfirm(warnings) {
    panel.replaceChildren();
    const card = make(panel, "div", "", "warning");
    warnings.forEach((warning) => make(card, "p", warning));
    const row = make(card, "div", "", "actions");
    make(row, "button", "Annuler", "secondary").addEventListener("click", () => {
        panel.replaceChildren();
        setBusy(false);
    });
    make(row, "button", "Continuer", "primary").addEventListener("click", () => download(true));
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function follow() {
    panel.replaceChildren();
    const bar = make(panel, "progress");
    bar.max = 100;
    const label = make(panel, "p", "", "progress-label");
    const queueList = make(panel, "ul", "", "meta");
    bar.scrollIntoView({ behavior: "smooth", block: "nearest" });
    let failures = 0;

    while (true) {
        try {
            const state = await (await fetch("/progress")).json();
            failures = 0;
            bar.value = state.percent || 0;
            queueList.replaceChildren();
            if (Array.isArray(state.queue) && state.queue.length > 1) {
                state.queue.forEach((item) => {
                    const statusLabel = item.status === "done" ? "OK" : item.status === "error" ? "Erreur" : item.status === "queued" ? "En attente" : `${item.percent}%`;
                    make(queueList, "li", `${item.title} — ${statusLabel}`);
                });
            }
            const hasMore = (state.queued_count || 0) > 0;
            if (state.status === "done" && !hasMore) {
                label.classList.remove("error");
                label.textContent = `Terminé : ${state.message}`;
                break;
            }
            if (state.status === "error" && !hasMore) {
                label.textContent = state.message;
                label.classList.add("error");
                break;
            }
            label.classList.remove("error");
            label.textContent = `${state.message} ${state.percent} %`;
        } catch {
            failures += 1;
            if (failures >= 5) {
                label.textContent = "Connexion perdue. Vérifie que pdl est lancé.";
                label.classList.add("error");
                break;
            }
        }
        await new Promise((resolve) => setTimeout(resolve, 1000));
    }

    setBusy(false);
    if (typeof loadDestinations === "function") 
const resumeBox = document.createElement("div");
resumeBox.className = "dest-box";
resumeBox.hidden = true;
statusText.before(resumeBox);

function renderPending(state) {
    const pending = Array.isArray(state && state.pending) ? state.pending : [];
    if (!pending.length) {
        resumeBox.hidden = true;
        resumeBox.replaceChildren();
        return;
    }
    resumeBox.hidden = false;
    resumeBox.replaceChildren();
    const row = make(resumeBox, "div", "", "dest-row");
    const info = make(row, "span", `${pending.length} téléchargement(s) interrompu(s) détecté(s).`, "dest-info");
    const actions = make(row, "div", "", "dest-actions");
    const btnResume = make(actions, "button", "Reprendre", "dest-btn");
    const btnIgnore = make(actions, "button", "Ignorer", "dest-btn");

    btnResume.addEventListener("click", async () => {
        btnResume.disabled = true;
        btnIgnore.disabled = true;
        try {
            const response = await fetch("/resume", { method: "POST" });
            const data = await response.json();
            if (!response.ok) {
                setStatus(data.error || "Impossible de reprendre.", true);
                return;
            }
            resumeBox.hidden = true;
            setBusy(true);
            follow();
        } catch {
            setStatus("Impossible de joindre le serveur.", true);
        } finally {
            btnResume.disabled = false;
            btnIgnore.disabled = false;
        }
    });

    btnIgnore.addEventListener("click", async () => {
        try {
            await fetch("/resume/clear", { method: "POST" });
            resumeBox.hidden = true;
        } catch {}
    });
}

loadDestinations();
}

async function download(confirmed) {
    if (busy && !confirmed) return;
    setBusy(true);
    panel.replaceChildren();
    setStatus("Préparation...");

    try {
        const response = await fetch("/download", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ...choice, url: currentUrl, confirmed, urls: playlistUrls() })
        });
        const data = await response.json();
        setStatus("");

        if (data.confirm) {
            showConfirm(data.confirm);
        } else if (!response.ok) {
            setStatus(data.error, true);
            setBusy(false);
        } else {
            follow();
        }
    } catch {
        setStatus("Serveur injoignable. Vérifie que pdl est lancé.", true);
        setBusy(false);
    }
}

async function analyze() {
    if (busy) return;

    const url = urlInput.value.trim();
    current = null;
    result.replaceChildren();
    panel.replaceChildren();

    if (!url) {
        setStatus("Colle d'abord un lien.", true);
        return;
    }

    try {
        if (!["http:", "https:"].includes(new URL(url).protocol)) throw new Error();
    } catch {
        setStatus("Le lien n'est pas valide.", true);
        return;
    }

    setBusy(true);
    analyzeButton.classList.add("loading");
    setStatus("Analyse en cours...");

    try {
        const response = await fetch("/analyze", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url })
        });
        const data = await response.json();

        if (!response.ok) {
            setStatus(data.error, true);
            return;
        }

        setStatus("");
        current = data;
        currentUrl = url;
        choice = initialChoice();
    } catch {
        setStatus("Serveur injoignable. Vérifie que pdl est lancé.", true);
    } finally {
        analyzeButton.classList.remove("loading");
        setBusy(false);
        render();
    }
}

analyzeButton.addEventListener("click", analyze);

urlInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") analyze();
});

pasteButton.addEventListener("click", async () => {
    try {
        urlInput.value = (await navigator.clipboard.readText()).trim();
        setStatus("");
    } catch {
        setStatus("Collage refusé : fais un appui long dans le champ.", true);
    }
});

function playlistUrls() {
    if (!current || current.type !== "playlist") return null;
    return current.entries.filter((entry, index) => current.picked.has(index)).map((entry) => entry.url);
}

function renderPlaylist() {
    if (!current.picked) current.picked = new Set(current.entries.map((entry, index) => index));
    chips("Type", [["video", "Vidéo"], ["audio", "Audio"]], "kind");
    if (choice.kind === "video") {
        chips("Qualité maximale", [[null, "Maximale"], [1080, "1080p"], [720, "720p"], [480, "480p"]], "quality");
        chips("Format", [["original", "Original"], ["mp4", "MP4"], ["mkv", "MKV"]], "format");
    } else {
        chips("Format", [["original", "Original"], ["mp3", "MP3"], ["m4a", "M4A"], ["opus", "OPUS"], ["flac", "FLAC"]], "format");
        if (choice.format === "mp3") {
            chips("Débit", ["128", "192", "320"].map((rate) => [rate, `${rate} kbit/s`]), "bitrate");
        }
    }
    const bar = make(result, "div", "", "actions");
    make(bar, "button", "Tout sélectionner", "secondary").addEventListener("click", () => {
        current.picked = new Set(current.entries.map((entry, index) => index));
        render();
    });
    make(bar, "button", "Tout désélectionner", "secondary").addEventListener("click", () => {
        current.picked = new Set();
        render();
    });
    const count = make(result, "p", "", "meta");
    const refresh = () => count.textContent = `${current.picked.size} sélectionné(s) sur ${current.entries.length}`;
    refresh();
    const items = make(result, "ol");
    current.entries.forEach((entry, index) => {
        const label = make(make(items, "li"), "label");
        const box = make(label, "input");
        box.type = "checkbox";
        box.checked = current.picked.has(index);
        box.addEventListener("change", () => {
            if (box.checked) current.picked.add(index);
            else current.picked.delete(index);
            refresh();
        });
        make(label, "span", entry.title || "Sans titre");
    });
    const button = make(result, "button", "Télécharger la sélection", "primary");
    button.disabled = busy;
    button.addEventListener("click", () => {
        if (!current.picked.size) {
            setStatus("Sélectionne au moins un élément.", true);
            return;
        }
        setStatus("");
        download(false);
    });
}

setMode("simple");

fetch("/progress").then((response) => response.json()).then((state) => {
    if (["downloading", "processing"].includes(state.status)) {
        setBusy(true);
        follow();
    } else {
        renderPending(state);
    }
}).catch(() => {});

const destBox = document.createElement("div");
destBox.className = "dest-box";
const destRow = make(destBox, "div", "", "dest-row");
const destInfo = make(destRow, "span", "Destination : chargement...", "dest-info");
const destActions = make(destRow, "div", "", "dest-actions");
const destBrowse = make(destActions, "button", "Choisir un dossier…", "dest-btn");
const destToggle = make(destActions, "button", "Dossier / USB", "dest-btn");
const destRefresh = make(destActions, "button", "Rafraîchir", "dest-btn");
const destPanel = make(destBox, "div", "", "dest-panel");
destPanel.hidden = true;
statusText.before(destBox);

function formatFreeSpace(bytes) {
    if (!bytes && bytes !== 0) return "";
    if (bytes >= 1073741824) return `${(bytes / 1073741824).toFixed(1)} Go libres`;
    return `${(bytes / 1048576).toFixed(0)} Mo libres`;
}

async function selectDestination(payload) {
    if (busy) return;
    try {
        const response = await fetch("/destinations", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await response.json();
        if (!response.ok) {
            setStatus(data.error || "Impossible de changer de destination.", true);
            return;
        }
        setStatus("");
        renderDestinations(data);
    } catch {
        setStatus("Impossible de joindre le serveur.", true);
    }
}

function renderDestinations(data) {
    if (data.status && data.status.ok) {
        const space = formatFreeSpace(data.status.free_bytes);
        const tag = data.status.removable ? " [Clé USB]" : "";
        destInfo.textContent = `Dossier${tag} : ${data.current}${space ? ` · ${space}` : ""}`;
        destInfo.classList.remove("error");
    } else {
        destInfo.textContent = `Destination indisponible : ${(data.status && data.status.error) || data.current}`;
        destInfo.classList.add("error");
    }

    destPanel.replaceChildren();
    const chipsRow = make(destPanel, "div", "", "chips");
    const defChip = make(chipsRow, "button", "Dossier par défaut", "chip");
    defChip.classList.toggle("selected", Boolean(data.is_default));
    defChip.addEventListener("click", () => selectDestination({ default: true }));

    (data.removable_drives || []).forEach((drive) => {
        const space = formatFreeSpace(drive.free_bytes);
        const label = `${drive.drive} — ${drive.label}${space ? ` (${space})` : ""}`;
        const chip = make(chipsRow, "button", label, "chip");
        chip.classList.toggle("selected", data.current === drive.path);
        chip.disabled = !drive.writable;
        chip.addEventListener("click", () => selectDestination({ path: drive.path }));
    });

    const customRow = make(destPanel, "div", "", "dest-custom");
    const customInput = make(customRow, "input");
    customInput.type = "text";
    customInput.placeholder = "Autre dossier (ex. E:\\Musique)";
    customInput.value = data.is_default ? "" : data.current;
    const applyBtn = make(customRow, "button", "Appliquer");
    applyBtn.addEventListener("click", () => {
        const val = customInput.value.trim();
        if (val) selectDestination({ path: val });
    });
}

async function loadDestinations() {
    try {
        const response = await fetch("/destinations");
        if (!response.ok) return;
        const data = await response.json();
        renderDestinations(data);
    } catch {}
}

async function browseDestination() {
    if (busy) return;
    destBrowse.disabled = true;
    setStatus("Ouverture de la fenêtre de choix de dossier...");
    try {
        const response = await fetch("/destinations/browse", { method: "POST" });
        const data = await response.json();
        if (!response.ok) {
            setStatus(data.error || "Impossible d'ouvrir la fenêtre.", true);
            return;
        }
        setStatus("");
        renderDestinations(data);
    } catch {
        setStatus("Impossible de joindre le serveur.", true);
    } finally {
        destBrowse.disabled = false;
    }
}

destBrowse.addEventListener("click", browseDestination);

destToggle.addEventListener("click", () => {
    destPanel.hidden = !destPanel.hidden;
});

destRefresh.addEventListener("click", loadDestinations);

loadDestinations();
