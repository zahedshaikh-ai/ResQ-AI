/* ==========================================================================
   ResQ AI - Chat Module (chat.js)
   Handles real-time AI conversation, multimodal image analysis,
   XSS-safe Markdown rendering, and interactive vision cards.
   ========================================================================== */

let lastVisionData = null;
let currentPreviewUrl = null;

const ALLOWED_IMAGE_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

function getElements() {
    return {
        input: document.getElementById("chat-input"),
        chatBox: document.getElementById("chat-box"),
        sendBtn: document.getElementById("send-btn"),
        clearBtn: document.getElementById("clear-chat-btn"),
        imageInput: document.getElementById("image-input"),
        preview: document.getElementById("image-preview"),
        previewImg: document.getElementById("preview-img"),
        removeImageBtn: document.getElementById("remove-image"),
    };
}

const _globalEscapeHTML = window.escapeHTML;

function _chatEscape(str) {
    if (typeof _globalEscapeHTML === "function") return _globalEscapeHTML(str);
    if (str === null || str === undefined) return "";
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function notify(msg, type = "info") {
    if (window.showToast) {
        window.showToast(msg, type);
    }
}

function getTime() {
    return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function scrollToBottom() {
    const { chatBox } = getElements();
    if (chatBox) chatBox.scrollTop = chatBox.scrollHeight;
}

function clearImagePreview() {
    const { imageInput, preview, previewImg } = getElements();
    if (imageInput) imageInput.value = "";
    if (preview) preview.style.display = "none";
    if (previewImg) previewImg.src = "";
    if (currentPreviewUrl) {
        URL.revokeObjectURL(currentPreviewUrl);
        currentPreviewUrl = null;
    }
}

function addUserMessage(message) {
    const { chatBox } = getElements();
    if (!chatBox) return;

    const messageDiv = document.createElement("div");
    messageDiv.className = "user-message fade-in";
    messageDiv.innerHTML = `${_chatEscape(message || "📷 [Image uploaded for analysis]")}<div class="time">${getTime()}</div>`;
    chatBox.appendChild(messageDiv);
    scrollToBottom();
}

function addBotMessage(reply) {
    const { chatBox } = getElements();
    if (!chatBox) return;

    const rawHtml = (typeof marked !== "undefined" && typeof marked.parse === "function")
        ? marked.parse(String(reply || ""))
        : _chatEscape(reply);
    const safeHtml = window.sanitizeHTML ? window.sanitizeHTML(rawHtml) : _chatEscape(reply);

    const messageDiv = document.createElement("div");
    messageDiv.className = "bot-message fade-in";

    const contentWrapper = document.createElement("div");
    contentWrapper.className = "bot-content";
    contentWrapper.innerHTML = safeHtml;
    messageDiv.appendChild(contentWrapper);

    const actionsDiv = document.createElement("div");
    actionsDiv.className = "message-actions";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "copy-btn";
    copyBtn.textContent = "📋 Copy";
    copyBtn.addEventListener("click", () => window.copyText && window.copyText(reply));

    const timeDiv = document.createElement("div");
    timeDiv.className = "time";
    timeDiv.textContent = getTime();

    actionsDiv.appendChild(copyBtn);
    actionsDiv.appendChild(timeDiv);
    messageDiv.appendChild(actionsDiv);

    chatBox.appendChild(messageDiv);
    scrollToBottom();
}

function addIncidentReport(report) {
    const { chatBox } = getElements();
    if (!chatBox || !report) return;

    const reportDiv = document.createElement("div");
    reportDiv.className = "incident-report fade-in";
    reportDiv.innerHTML = `<h3>📄 Incident Report</h3><pre>${_chatEscape(report)}</pre>`;

    const actionsDiv = document.createElement("div");
    actionsDiv.className = "message-actions";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "copy-btn";
    copyBtn.textContent = "📋 Copy Report";
    copyBtn.addEventListener("click", () => window.copyText && window.copyText(report));

    const timeDiv = document.createElement("div");
    timeDiv.className = "time";
    timeDiv.textContent = getTime();

    actionsDiv.appendChild(copyBtn);
    actionsDiv.appendChild(timeDiv);
    reportDiv.appendChild(actionsDiv);

    chatBox.appendChild(reportDiv);
    scrollToBottom();
}

window.renderVisionAnalysis = function (data) {
    const { chatBox } = getElements();
    if (!chatBox || !data) return;

    if (data.valid === false || !data.disaster || data.disaster === "Unknown") {
        if (data.error) {
            addError(`Image analysis notice: ${data.error}`);
        }
        return;
    }

    lastVisionData = data;

    const sev = (data.severity || "LOW").toUpperCase();
    const sevIcons = { LOW: "🟢", MEDIUM: "🟡", HIGH: "🟠", CRITICAL: "🔴" };
    const sevBadge = `<span class="va-badge va-badge-${_chatEscape(sev)}">${sevIcons[sev] || ""} ${_chatEscape(sev)}</span>`;

    const conf = Math.max(0, Math.min(100, Number(data.confidence) || 0));
    const confClass = conf >= 90 ? "conf-high" : conf >= 60 ? "conf-medium" : "conf-low";
    const confBar = `
        <div class="va-confidence-wrap">
            <span class="va-confidence-label">${conf}% (advisory estimate)</span>
            <div class="va-progress-track">
                <div class="va-progress-fill ${confClass}" style="width:${conf}%"></div>
            </div>
        </div>`;

    const hazards = Array.isArray(data.hazards) ? data.hazards.filter(Boolean) : [];
    const hazardHTML = hazards.length
        ? `<div class="va-hazards-list">${hazards.map((h) => `<span class="va-hazard-badge">${_chatEscape(h)}</span>`).join("")}</div>`
        : null;

    const actions = Array.isArray(data.actions) ? data.actions.filter(Boolean) : [];
    const actionsHTML = actions.length
        ? `<ul class="va-actions-list">${actions.map((a) => `<li>${_chatEscape(a)}</li>`).join("")}</ul>`
        : null;

    const limitations = Array.isArray(data.limitations) && data.limitations.length
        ? `<ul class="va-actions-list">${data.limitations.map((l) => `<li>${_chatEscape(l)}</li>`).join("")}</ul>`
        : null;

    function row(icon, label, valueHTML, full) {
        if (!valueHTML) return "";
        return `
            <div class="va-row${full ? " va-full" : ""}">
                <span class="va-label">${icon} ${label}</span>
                <div class="va-value">${valueHTML}</div>
            </div>`;
    }

    const card = document.createElement("div");
    card.className = "va-card fade-in";
    card.innerHTML = `
        <div class="va-header">
            <span class="va-header-icon">📷</span>
            <h3>Vision AI Analysis (Advisory)</h3>
            <small>${getTime()}</small>
        </div>

        <div class="va-grid">
            ${row("🔥", "Disaster",          _chatEscape(data.disaster))}
            ${row("📍", "Scene",             _chatEscape(data.scene))}
            ${row("🚒", "Severity",          sevBadge)}
            ${row("📊", "Confidence",        confBar)}
            ${row("👥", "Victims",           data.victims && data.victims !== "Unknown" ? _chatEscape(data.victims) : null)}
            ${row("🏚", "Damage",            data.damage && data.damage !== "Unknown" ? _chatEscape(data.damage) : null)}
            ${row("⚠️", "Hazards",           hazardHTML, true)}
            ${row("💡", "Immediate Actions", actionsHTML, true)}
            ${row("ℹ️", "Limitations",       limitations, true)}
        </div>

        <p class="va-disclaimer">${_chatEscape(data.disclaimer || "Single-image AI estimate only — confirm conditions with official authorities.")}</p>

        <div class="va-footer">
            <button type="button" class="va-btn-incident" id="va-create-incident-btn" onclick="onCreateIncident()">
                🗂 Create Incident
            </button>
            <button type="button" class="va-btn-report" id="va-download-report-btn" onclick="downloadVisionReport()">
                📥 Download Report
            </button>
        </div>
    `;

    chatBox.appendChild(card);
    scrollToBottom();
};

window.downloadVisionReport = function () {
    if (!lastVisionData) {
        notify("No vision analysis data available yet. Please analyze an image first.", "warning");
        return;
    }
    const hazards = Array.isArray(lastVisionData.hazards) ? lastVisionData.hazards.map((h) => `- ${h}`).join("\n") : "- None identified";
    const actionsList = lastVisionData.actions || lastVisionData.recommended_actions;
    const actions = Array.isArray(actionsList) ? actionsList.map((a) => `- ${a}`).join("\n") : "- Follow standard emergency protocol";
    const confValue = Number(lastVisionData.confidence) || 0;
    const reportText = [
        "# ResQ AI — Vision Situation Report (Advisory)",
        `Generated: ${new Date().toISOString()}`,
        "",
        `- **Disaster Type**: ${lastVisionData.disaster || "Unknown"}`,
        `- **Scene**: ${lastVisionData.scene || "Unknown"}`,
        `- **Severity (Advisory)**: ${lastVisionData.severity || "Unknown"}`,
        `- **Confidence**: ${confValue <= 1 && confValue > 0 ? Math.round(confValue * 100) : Math.round(confValue)}%`,
        `- **Victims Observed**: ${lastVisionData.victims || "Unknown"}`,
        `- **Damage Assessment**: ${lastVisionData.damage || "Unknown"}`,
        "",
        "## Hazards",
        hazards,
        "",
        "## Immediate Actions",
        actions,
        "",
        "## Disclaimer",
        lastVisionData.disclaimer || "Single-image AI estimate only; not an official disaster verification or structural safety guarantee.",
    ].join("\n");

    const blob = new Blob([reportText], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `resq-vision-report-${Date.now()}.md`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
};

window.onCreateIncident = function () {
    if (typeof window.createIncidentFromVision === "function" && lastVisionData) {
        window.createIncidentFromVision(lastVisionData);
    } else {
        notify("No vision analysis data available yet. Upload an image first.", "warning");
    }
};

function addError(message) {
    const { chatBox } = getElements();
    if (!chatBox) return;

    const errorDiv = document.createElement("div");
    errorDiv.className = "bot-message error fade-in";
    errorDiv.innerHTML = `${_chatEscape(message)}<div class="time">${getTime()}</div>`;
    chatBox.appendChild(errorDiv);
    scrollToBottom();
}

window.sendMessage = async function () {
    const { input, chatBox, sendBtn, imageInput } = getElements();
    if (!input || !chatBox || !sendBtn) return;

    const message = input.value.trim();
    const image = imageInput && imageInput.files ? imageInput.files[0] : null;

    if (!message && !image) return;

    input.value = "";
    addUserMessage(message);

    sendBtn.disabled = true;
    sendBtn.textContent = "Sending...";

    const typingId = "typing-" + Date.now();
    const typingDiv = document.createElement("div");
    typingDiv.className = "bot-message typing fade-in";
    typingDiv.id = typingId;
    typingDiv.textContent = "🤖 ResQ AI is analyzing...";
    chatBox.appendChild(typingDiv);
    scrollToBottom();

    try {
        let response;

        if (image) {
            const formData = new FormData();
            formData.append("message", message);
            formData.append("image", image);
            if (typeof MapEngine !== "undefined" && MapEngine.userLocation) {
                if (MapEngine.userLocation.lat != null) formData.append("latitude", MapEngine.userLocation.lat);
                if (MapEngine.userLocation.lng != null) formData.append("longitude", MapEngine.userLocation.lng);
            }
            response = await fetch("/api/chat", { method: "POST", body: formData });
        } else {
            response = await fetch("/api/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    message,
                    latitude: typeof MapEngine !== "undefined" ? MapEngine.userLocation?.lat ?? null : null,
                    longitude: typeof MapEngine !== "undefined" ? MapEngine.userLocation?.lng ?? null : null,
                }),
            });
        }

        const data = await response.json();
        document.getElementById(typingId)?.remove();

        if (!response.ok || !data.success) {
            addError(data.error || data.reply || "Something went wrong. For urgent danger, dial 112.");
            return;
        }

        if (data.vision_analysis) {
            window.renderVisionAnalysis(data.vision_analysis);
        }

        addBotMessage(data.reply);

        if (data.formatted_report) {
            addIncidentReport(data.formatted_report);
        }
    } catch (_error) {
        document.getElementById(typingId)?.remove();
        addError("Unable to reach ResQ AI. In an immediate emergency in India, call 112. Offline guides: /safety");
    } finally {
        sendBtn.disabled = false;
        sendBtn.textContent = "Send";
        clearImagePreview();
        input.focus();
        scrollToBottom();
    }
};

window.quickAsk = function (question) {
    const { input } = getElements();
    if (input) {
        input.value = question;
        window.sendMessage();
    }
};

function initChatListeners() {
    const { input, clearBtn, imageInput, preview, previewImg, removeImageBtn } = getElements();

    if (input) {
        input.addEventListener("keydown", (e) => {
            if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                window.sendMessage();
            }
        });
    }

    if (clearBtn) {
        clearBtn.addEventListener("click", async () => {
            const { chatBox } = getElements();
            if (chatBox) chatBox.innerHTML = "";
            lastVisionData = null;
            try {
                await fetch("/api/chat/reset", { method: "POST" });
                notify("Conversation context cleared.", "info");
            } catch (err) {
                console.warn("Chat session reset warning:", err);
            }
        });
    }

    if (imageInput) {
        imageInput.addEventListener("change", function () {
            const file = this.files && this.files[0];
            if (!file) return;

            if (!ALLOWED_IMAGE_TYPES.has(file.type)) {
                notify("Only JPEG, PNG, and WEBP images are supported.", "error");
                clearImagePreview();
                return;
            }
            if (file.size > MAX_UPLOAD_BYTES) {
                notify("Image exceeds the 10 MB maximum upload size.", "error");
                clearImagePreview();
                return;
            }

            if (currentPreviewUrl) URL.revokeObjectURL(currentPreviewUrl);
            currentPreviewUrl = URL.createObjectURL(file);
            if (previewImg) previewImg.src = currentPreviewUrl;
            if (preview) preview.style.display = "flex";
        });
    }

    if (removeImageBtn) {
        removeImageBtn.addEventListener("click", clearImagePreview);
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initChatListeners);
} else {
    initChatListeners();
}
