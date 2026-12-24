# MongoDB Atlas Setup & Security Checklist

## 1. Only Step Required (Link Your MongoDB Atlas)

### Option A — Running Locally on Your Laptop
1. Open the `.env` file in this folder.
2. Paste your **MongoDB Atlas** connection string inside the quotes on line `MONGODB_URI`:
   ```dotenv
   MONGODB_URI="mongodb+srv://<username>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority"
   ```
   - Remove `< >` brackets and URL-encode special characters in your password (e.g., `@` → `%40`).
   - In **MongoDB Atlas → Network Access**, allow your IP address (or `0.0.0.0/0` during testing/cloud deployment).
3. Start the server:
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r backend/requirements.txt
   uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
   ```
4. Verify at `http://localhost:8000/health` → confirm `"database_backend": "mongodb"` and `"gridfs_enabled": true`.

### Option B — Deploying Live on Cloud (Render / Hugging Face Spaces / Railway / Cloud Run)
- Push this folder to **GitHub** (`.gitignore` automatically protects `.env` so secrets are never uploaded).
- In your hosting platform's **Environment Variables / Secrets** panel, add:
  - `MONGODB_URI` = your `mongodb+srv://...` connection string
  - `MONGODB_DB_NAME` = `docuguard_ai`
  - `MONGODB_GRIDFS_BUCKET` = `fs`
  - `SECRET_KEY` = generate with `python3 -c "import secrets; print(secrets.token_hex(32))"` (or leave unset to auto-generate per container boot)

## 2. Security Protections Included in This Package
- **Zero Hardcoded Weak JWT Secrets:** `config.py` automatically rejects placeholder/weak `SECRET_KEY` values and generates a cryptographically strong key via `secrets.token_urlsafe(48)`. Your local `.env` includes a pre-generated 256-bit key.
- **Credential Masking:** `mask_mongodb_uri()` / `redact_secrets()` prevent MongoDB passwords from leaking into logs or API 500 error messages.
- **TLS Certificate Validation:** `MongoDataStore` enforces `tlsCAFile=certifi.where()` for `mongodb+srv://` Atlas connections.
- **HTTP Security Headers Middleware:** Adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and `Cache-Control: no-store` on `/api/v1/*`.
- **Upload & Path Protection:** 15 MB upload cap, strict extension allowlist, sanitized `Content-Disposition` headers, and path-traversal guards on `/static/annotated/*` and `/static/heatmaps/*`.
- **Hardened Docker Runtime:** Runs as unprivileged `appuser`, supports dynamic `${PORT:-8000}`, and includes `.dockerignore` to prevent leaking `.env`, `.git`, `.venv`, or local SQLite DB files into images.
- **Clean Distribution:** Excludes `.git/`, `.venv/`, `.coverage`, `fraud_detection.db`, and prior local upload files.

> **Before Public Production Use:** Change or disable the seeded demo role passwords in `backend/app/db/store.py` (`DEFAULT_USERS`) and remove quick-login credentials from `frontend/index.html` (`roleUsers`).
