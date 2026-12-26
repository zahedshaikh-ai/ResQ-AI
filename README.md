# ResQ AI — AI-Powered Disaster Management & Emergency Assistance Platform

ResQ AI is a full-stack emergency operations and preparedness platform built with **Python 3.11**, **Flask 3.x**, **SQLite (WAL)**, **Leaflet.js**, **Google Gemini (`google-genai`)**, **Open-Meteo (CC BY 4.0)**, **OpenWeatherMap**, **USGS Earthquake Hazards Program**, and **NASA EONET v3**.

> **Emergency Notice:** ResQ AI does **NOT** dispatch emergency responders or contact government authorities. In an immediate life-threatening emergency in India, **dial 112**.

---

## Problem Statement & Proposed Solution

During floods, fires, earthquakes, cyclones, and severe weather, citizens and local operators often face fragmented weather readings, unverified rumors, and slow access to shelter and preparedness details. ResQ AI consolidates live situational mapping, multi-source weather & global hazard feeds, structured incident tracking, emergency shelter capacity, verified offline emergency contacts, and safety-first multimodal AI triage into one accessible web platform.

---

## Key Features

- **Interactive Command Center (`/dashboard`)**: Dark glassmorphic Leaflet map with user incident markers (category-colored with severity ring), **Official External Feed** layer (`USGS` + `NASA EONET v3`), RainViewer precipitation radar, hazard risk buffers, OSM Nominatim location search, map legend, timeline scrubber, and responsive mobile drawer navigation.
- **Multi-Source Weather & Free Fallback**: OpenWeatherMap station weather & AQI when configured, with automatic free **Open-Meteo** fallback (no API key required) supplying temperature, humidity, wind, precipitation, UV index, sunrise/sunset, 5-day forecast, source attribution, and stale-cache labels.
- **Incident Reporting & Lifecycle**: Unique `RESQ-YYYYMMDD-XXXXXX` IDs, coordinate & duplicate (`409`) validation, optional validated image check, anti-spoofing (`source` & session-derived `updated_by`), RBAC status workflow (`ACTIVE`, `REPORTED`, `UNDER_REVIEW`, `VERIFIED`, `IN_PROGRESS`, `ESCALATING`, `STABLE`, `CONTAINED`, `RESOLVED`, `CLOSED`, `REJECTED`), audit timeline, and safe archive-before-delete.
- **Emergency Shelters**: Nearest open shelter Haversine routing (`distance` & `distance_km`), occupancy progress bars, capacity/status editor (`RESPONDER+`), add/delete with two-click confirmation (`DISPATCHER+`).
- **Safety-First AI Copilot & Vision Triage**: Active Gemini model chain (`gemini-3.5-flash-lite` -> `gemini-3.8-flash` -> `gemini-2.5-flash`), `HttpOptions` timeout, controlled retries, `<untrusted_user_message>` prompt-injection delimiters, Pydantic `EmergencyGuidanceResponse`, verified offline fallback guidance, and in-memory EXIF-stripped Vision AI (`JPEG`/`PNG`/`WEBP`, ≤10 MB, ≤4096×4096px).
- **Predictive ML Risk Engine**: Pure-Python Multinomial Softmax classifier (5-fold CV **90.19% ± 2.10%**, holdout **87.50%** on 1,600 disclosed synthetic benchmark scenarios); honestly returns `UNKNOWN` when weather telemetry is offline.
- **Offline Emergency Assistance**: Verified India national helplines (`112`, `100`, `101`, `108`, `1078`) at `/emergency`, disaster checklists & conservative first aid at `/safety`, plus `/about` and `/privacy`.
- **Security Hardening**: CSPRNG fallback `SECRET_KEY`, open-redirect protection, Markdown XSS allowlist sanitizer (`window.sanitizeHTML`), CSP/`Permissions-Policy`/conditional HSTS, `MAX_CONTENT_LENGTH` (12 MB) `413` handling, secret-redaction log filter, CSRF tokens, and pruned per-IP sliding-window rate limiting.

---

## Architecture & Technology Stack

- **Backend:** Python 3.11, Flask 3.1.3, Werkzeug, Pydantic 2.13, Pillow 12.3, Gunicorn 26.0
- **Frontend:** HTML5, CSS3 (responsive dark glassmorphism), ES6 JavaScript, Leaflet.js 1.9.4, Marked.js
- **Database:** SQLite 3 (WAL mode, foreign keys, indexed tables)
- **AI / Data APIs:** Google Gemini (`google-genai`), Open-Meteo (CC BY 4.0), OpenWeatherMap (optional), USGS Earthquake GeoJSON, NASA EONET v3, RainViewer, OSM Nominatim

See Mermaid diagrams in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Installation & Setup

```bash
python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Linux / macOS:
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Generate SECRET_KEY: python -c "import secrets; print(secrets.token_hex(32))"
python -m database.init_db
python app.py
```

### Environment Variables

See `.env.example` for the complete template:
- `FLASK_ENV` (`production` / `development`), `PORT` (`5000`), `LOG_LEVEL` (`INFO`)
- `SECRET_KEY` (strong random secret — **required** in production)
- `SESSION_COOKIE_SECURE` (`true` behind HTTPS)
- `GEMINI_API_KEY`, `GEMINI_MODEL` (`gemini-3.5-flash-lite`), `GEMINI_TIMEOUT_MS` (`25000`)
- `WEATHER_PROVIDER` (`auto` | `open-meteo` | `openweather`), `OPENWEATHER_API_KEY` (optional)
- `DISASTER_FEEDS_ENABLED` (`true`), `MAX_CONTENT_LENGTH` (`12582912`), `DATABASE_PATH` (`database/resq.db`)

---

## Database, API, Testing & Deployment

- **Database Schema & Safe Migrations:** [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md)
- **API Reference:** [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md)
- **User Guide:** [docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- **Deployment Guide (Render / Docker / Railway):** [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md)
- **Security & Privacy Report:** [docs/SECURITY_REPORT.md](docs/SECURITY_REPORT.md)
- **Test Report:** [docs/FINAL_TEST_REPORT.md](docs/FINAL_TEST_REPORT.md)
- **Final Development Report:** [docs/FINAL_DEVELOPMENT_REPORT.md](docs/FINAL_DEVELOPMENT_REPORT.md)

Run the isolated automated test suite (external APIs mocked, `database/resq.db` untouched):
```bash
python -m unittest discover -s tests -v
```
Latest verified result: **57 / 57 tests passed (`OK`)**.

---

## Screenshots

Verified responsive screenshots (desktop `1440px`, widescreen `1920px`, tablet `768px`, mobile `320px`/`375px`) are saved in `docs/screenshots/`.

---

## Known Limitations & Future Scope

- **Hosting Persistence:** Render free tier uses an ephemeral filesystem that wipes local SQLite files on restart/redeploy and spins down after 15 minutes of inactivity. Use a persistent disk or PostgreSQL for durable production storage.
- **No Official Dispatch:** Incident submissions do not contact police, fire, ambulance, or NDMA.
- **Live Verification Pending:** External API reachability and visual responsive browser checks require an online environment.
- **Future Scope:** Managed PostgreSQL + Redis for multi-worker scaling, Admin user-management UI panel, regional language support, GDACS/IMD/NDMA verified feeds where open APIs exist, and Playwright E2E CI pipeline.

---

## Author

**Zahed Shaikh**<br>
AI and ML Engineering Student<br>
- GitHub: https://github.com/zahedshaikh-ai
- Portfolio: https://zahedshaikh.vercel.app/
