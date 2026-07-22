    console.log("CHAT JS LOADED");

    // Stores the most recent vision_analysis from /api/chat so the
    // "Create Incident" button in the Vision Card can access it.
    let lastVisionData = null;

    const input = document.getElementById("chat-input");
    const chatBox = document.getElementById("chat-box");
    const sendBtn = document.getElementById("send-btn");
    const clearBtn = document.getElementById("clear-chat-btn");
    const imageInput = document.getElementById("image-input");
    const preview = document.getElementById("image-preview");
    const previewImg = document.getElementById("preview-img");
    const removeImageBtn = document.getElementById("remove-image");

    // ---------- Time ----------
    function getTime() {
        return new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit"
        });
    }

    // ---------- Auto Scroll ----------
    function scrollToBottom() {
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    // ---------- Copy ----------
    window.copyText = function (text) {

        navigator.clipboard.writeText(text);

        const toast = document.createElement("div");
        toast.className = "copy-toast";
        toast.innerHTML = "✅ Copied to clipboard";

        document.body.appendChild(toast);

        setTimeout(() => {
            toast.remove();
        }, 1500);

    };

    // ---------- Add User Message ----------
    function addUserMessage(message) {

        chatBox.innerHTML += `
            <div class="user-message fade-in">
                ${message}
                <div class="time">${getTime()}</div>
            </div>
        `;

        scrollToBottom();

    }

    // ---------- Add Bot Message ----------
    function addBotMessage(reply) {

        chatBox.innerHTML += `
            <div class="bot-message fade-in">

                ${marked.parse(reply)}

                <div class="message-actions">

                    <button
                        class="copy-btn"
                        onclick='copyText(${JSON.stringify(reply)})'>
                        📋 Copy
                    </button>

                    <div class="time">
                        ${getTime()}
                    </div>

                </div>

            </div>
        `;

        scrollToBottom();

    }

    function addIncidentReport(report) {

    if (!report)
        return;

    chatBox.innerHTML += `
        <div class="incident-report fade-in">

            <h3>📄 Incident Report</h3>

            <pre>${report}</pre>

            <div class="message-actions">

                <button
                    class="copy-btn"
                    onclick='copyText(${JSON.stringify(report)})'>
                    📋 Copy Report
                </button>

                <div class="time">
                    ${getTime()}
                </div>

            </div>

        </div>
    `;

    scrollToBottom();

}

    // -------------------------------------------------------
    // renderVisionAnalysis(data)
    //
    // Builds and inserts the Vision Analysis Card into the
    // chat box when the backend returns a vision_analysis
    // object. All fields are optional — missing / falsy
    // values are silently hidden.
    // -------------------------------------------------------
    window.renderVisionAnalysis = function (data) {

        // Guard: nothing to render if no data or all defaults
        if (!data || !data.disaster || data.disaster === 'Unknown') return;

        // Save for the Create Incident button
        lastVisionData = data;

        // ── Severity badge ──────────────────────────────────
        const sev = (data.severity || 'LOW').toUpperCase();
        const sevIcons = { LOW: '🟢', MEDIUM: '🟡', HIGH: '🟠', CRITICAL: '🔴' };
        const sevBadge = `<span class="va-badge va-badge-${sev}">${sevIcons[sev] || ''} ${sev}</span>`;

        // ── Confidence bar ──────────────────────────────────
        const conf = Number(data.confidence) || 0;
        const confClass = conf >= 90 ? 'conf-high' : conf >= 60 ? 'conf-medium' : 'conf-low';
        const confBar = `
            <div class="va-confidence-wrap">
                <span class="va-confidence-label">${conf}%</span>
                <div class="va-progress-track">
                    <div class="va-progress-fill ${confClass}" style="width:${conf}%"></div>
                </div>
            </div>`;

        // ── Hazard badges ───────────────────────────────────
        const hazards = Array.isArray(data.hazards) ? data.hazards.filter(Boolean) : [];
        const hazardHTML = hazards.length
            ? `<div class="va-hazards-list">${hazards.map(h =>
                `<span class="va-hazard-badge">${h}</span>`).join('')}</div>`
            : null;

        // ── Actions checklist ───────────────────────────────
        const actions = Array.isArray(data.actions) ? data.actions.filter(Boolean) : [];
        const actionsHTML = actions.length
            ? `<ul class="va-actions-list">${actions.map(a =>
                `<li>${a}</li>`).join('')}</ul>`
            : null;

        // ── Helper: only render a row when the value exists ─
        function row(icon, label, valueHTML, full) {
            if (!valueHTML) return '';
            return `
                <div class="va-row${full ? ' va-full' : ''}">
                    <span class="va-label">${icon} ${label}</span>
                    <div class="va-value">${valueHTML}</div>
                </div>`;
        }

        // ── Assemble the card ───────────────────────────────
        const card = `
            <div class="va-card fade-in">

                <!-- Header -->
                <div class="va-header">
                    <span class="va-header-icon">📷</span>
                    <h3>Vision AI Analysis</h3>
                    <small>${getTime()}</small>
                </div>

                <!-- Data grid -->
                <div class="va-grid">
                    ${row('🔥', 'Disaster',       data.disaster)}
                    ${row('📍', 'Scene',           data.scene)}
                    ${row('🚒', 'Severity',        sevBadge)}
                    ${row('📊', 'Confidence',      confBar)}
                    ${row('👥', 'Victims',         data.victims   && data.victims   !== 'Unknown' ? data.victims   : null)}
                    ${row('🏚', 'Damage',          data.damage    && data.damage    !== 'Unknown' ? data.damage    : null)}
                    ${row('⚠️', 'Hazards',         hazardHTML,  true)}
                    ${row('💡', 'Immediate Actions', actionsHTML, true)}
                </div>

                <!-- Footer buttons -->
                <div class="va-footer">
                    <button class="va-btn-incident" id="va-create-incident-btn" onclick="onCreateIncident()">
                        🗂 Create Incident
                    </button>
                    <button class="va-btn-report" disabled title="Available in Sprint 3">
                        📥 Download Report
                    </button>
                </div>

            </div>`;

        chatBox.innerHTML += card;
        scrollToBottom();
    };

    // -------------------------------------------------------
    // onCreateIncident()
    // Calls incident_map.js createIncidentFromVision() with the
    // most recently analysed Vision data.
    // -------------------------------------------------------
    window.onCreateIncident = function () {
        if (typeof window.createIncidentFromVision === 'function' && lastVisionData) {
            window.createIncidentFromVision(lastVisionData);
        } else {
            alert('⚠️ No vision analysis data available yet. Please upload an image first.');
        }
    };

    // ---------- Add Error ----------
    function addError(message) {

        chatBox.innerHTML += `
            <div class="bot-message error fade-in">

                ${message}

                <div class="time">
                    ${getTime()}
                </div>

            </div>
        `;

        scrollToBottom();

    }

    // ---------- Send Message ----------
    window.sendMessage = async function () {

        const message = input.value.trim();
        const image = imageInput.files[0];

        if (!message && !image)
            return;

        input.value = "";

        addUserMessage(message);

        sendBtn.disabled = true;
        sendBtn.innerHTML = "Sending...";

        const typingId = "typing-" + Date.now();

        chatBox.innerHTML += `
            <div
                class="bot-message typing fade-in"
                id="${typingId}">
                🤖 ResQ AI is typing...
            </div>
        `;

        scrollToBottom();

        try {

    let response;

    if (image) {

        const formData = new FormData();

        formData.append("message", message);
        formData.append("image", image);
        console.log(formData.get("image"));
        console.log(formData.get("message"));

        console.log("Uploading image...");
        console.log(image);

        response = await fetch("/api/chat", {
            method: "POST",
            body: formData
        });

    } else {

        response = await fetch("/api/chat", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                message: message
            })

        });

    }

            const data = await response.json();

            document.getElementById(typingId)?.remove();

            if (!response.ok || !data.success) {

                addError(data.reply || "⚠️ Something went wrong.");

                return;

            }

            // ── Render Vision Card BEFORE the bot reply ────────
            if (data.vision_analysis) {
                renderVisionAnalysis(data.vision_analysis);
            }

            addBotMessage(data.reply);

            if (data.formatted_report) {
                addIncidentReport(data.formatted_report);
            }

        }
        catch (error) {

            console.error("Chat Error:", error);

            document.getElementById(typingId)?.remove();

            addError("⚠️ Unable to connect to ResQ AI. Please try again.");

        }
        finally {

        sendBtn.disabled = false;
        sendBtn.innerHTML = "Send";

        // Clear selected image
        imageInput.value = "";
        preview.style.display = "none";
        previewImg.src = "";

        input.focus();

        scrollToBottom();

    }

    };

    // ---------- Press Enter ----------
    input.addEventListener("keydown", function (e) {

        if (e.key === "Enter" && !e.shiftKey) {

            e.preventDefault();

            sendMessage();

        }

    });

    // ---------- Quick Actions ----------
    window.quickAsk = function (question) {

        input.value = question;

        sendMessage();

    };

    // ---------- Clear Chat ----------
    if (clearBtn) {

        clearBtn.addEventListener("click", function () {

            chatBox.innerHTML = "";

        });

    }

    // ---------- Focus Input on Load ----------
    window.addEventListener("load", function () {

        input.focus();

    });

    imageInput.addEventListener("change", function () {

        const file = this.files[0];

        if (!file)
            return;

        preview.style.display = "flex";

        previewImg.src = URL.createObjectURL(file);

    });

    removeImageBtn.addEventListener("click", function () {

        imageInput.value = "";

        preview.style.display = "none";

        previewImg.src = "";

    });