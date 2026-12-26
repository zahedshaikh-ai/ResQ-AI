"use strict";

const APP_NAME = "ResQ AI";
const APP_VERSION = "1.3.0";

// Automatic CSRF Header Injection for Same-Origin Fetch Requests
(function patchFetchWithCSRF() {
    const originalFetch = window.fetch;
    window.fetch = function (resource, init = {}) {
        const method = (init.method || "GET").toUpperCase();
        const urlStr = typeof resource === "string" ? resource : (resource && resource.url) || "";
        const isSameOrigin = urlStr.startsWith("/") || urlStr.startsWith(window.location.origin);

        if (isSameOrigin && ["POST", "PUT", "DELETE", "PATCH"].includes(method)) {
            const csrfMeta = document.querySelector('meta[name="csrf-token"]');
            const token = csrfMeta ? csrfMeta.getAttribute("content") : "";
            if (token) {
                init.headers = new Headers(init.headers || {});
                if (!init.headers.has("X-CSRFToken")) {
                    init.headers.set("X-CSRFToken", token);
                }
            }
        }
        return originalFetch.call(this, resource, init);
    };
})();

// Shared HTML escaping utility for safe DOM rendering
window.escapeHTML = function (str) {
    if (str === null || str === undefined) return "";
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
};

// Strict allowlist HTML sanitizer for Markdown output (prevents XSS)
window.sanitizeHTML = function (dirtyHtml) {
    if (!dirtyHtml) return "";
    const template = document.createElement("template");
    template.innerHTML = String(dirtyHtml);

    const ALLOWED_TAGS = new Set([
        "P", "BR", "STRONG", "B", "EM", "I", "U", "CODE", "PRE",
        "UL", "OL", "LI", "H1", "H2", "H3", "H4", "H5", "H6",
        "BLOCKQUOTE", "HR", "A", "TABLE", "THEAD", "TBODY", "TR", "TH", "TD",
    ]);
    const BLOCKED_TAGS = new Set(["SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "SVG", "MATH", "LINK", "META", "FORM", "INPUT", "BUTTON"]);

    const isSafeHref = (raw) => {
        const val = String(raw || "").trim();
        if (!val) return false;
        if (val.startsWith("/") || val.startsWith("#")) return true;
        try {
            const parsed = new URL(val, window.location.origin);
            return ["http:", "https:", "tel:", "mailto:"].includes(parsed.protocol);
        } catch (_err) {
            return false;
        }
    };

    const walk = (node) => {
        const children = Array.from(node.childNodes);
        for (const child of children) {
            if (child.nodeType === Node.COMMENT_NODE) {
                child.remove();
                continue;
            }
            if (child.nodeType === Node.ELEMENT_NODE) {
                const tag = child.tagName.toUpperCase();
                if (BLOCKED_TAGS.has(tag)) {
                    child.remove();
                    continue;
                }
                if (!ALLOWED_TAGS.has(tag)) {
                    const frag = document.createDocumentFragment();
                    walk(child);
                    while (child.firstChild) frag.appendChild(child.firstChild);
                    child.replaceWith(frag);
                    continue;
                }
                // Strip dangerous attributes & handlers
                for (const attr of Array.from(child.attributes)) {
                    const name = attr.name.toLowerCase();
                    if (tag === "A" && name === "href" && isSafeHref(attr.value)) {
                        child.setAttribute("rel", "noopener noreferrer");
                        child.setAttribute("target", "_blank");
                        continue;
                    }
                    if (tag === "A" && (name === "rel" || name === "target")) {
                        continue;
                    }
                    child.removeAttribute(attr.name);
                }
                walk(child);
            }
        }
    };

    walk(template.content);
    return template.innerHTML;
};

// Accessible non-blocking toast notification
window.showToast = function (message, type = "info") {
    if (!message) return;
    const toast = document.createElement("div");
    toast.className = `inc-toast toast-${type}`;
    toast.setAttribute("role", "status");
    toast.setAttribute("aria-live", "polite");
    toast.textContent = String(message);
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 3500);
};

// Global Copy Utility
window.copyText = function (text) {
    if (!text) return;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        navigator.clipboard.writeText(text).then(() => {
            window.showToast("Copied to clipboard", "success");
        }).catch(() => {
            window.showToast("Copy unavailable in this browser context", "warning");
        });
    } else {
        window.showToast("Clipboard API unavailable", "warning");
    }
};

// Global UI Toggle for AI Copilot
window.toggleAICopilot = function () {
    const copilot = document.getElementById("ai-copilot");
    if (!copilot) return;

    copilot.classList.toggle("collapsed");
    const btn = copilot.querySelector(".toggle-btn");

    if (copilot.classList.contains("collapsed")) {
        if (btn) btn.innerHTML = "▲";
    } else {
        if (btn) btn.innerHTML = "▼";
        const chatBox = document.getElementById("chat-box");
        if (chatBox) chatBox.scrollTop = chatBox.scrollHeight;
    }
};

document.addEventListener("DOMContentLoaded", () => {
    console.info(`%c${APP_NAME} v${APP_VERSION} initialized.`, "color:#10B981;font-weight:bold;");

    const dateEl = document.getElementById("current-date");
    if (dateEl) {
        dateEl.innerText = new Date().toLocaleDateString("en-US", {
            weekday: "long", year: "numeric", month: "long", day: "numeric"
        });
    }

    // Keyboard accessibility: Escape closes active modals & mobile drawer
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            document.querySelectorAll(".modal-backdrop.active").forEach((m) => m.classList.remove("active"));
            document.getElementById("cc-sidebar")?.classList.remove("drawer-open");
            document.getElementById("sidebar-backdrop")?.classList.remove("active");
            const toggle = document.getElementById("mobile-nav-toggle");
            if (toggle) toggle.setAttribute("aria-expanded", "false");
        }
    });
});
