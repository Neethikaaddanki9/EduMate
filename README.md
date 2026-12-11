# EduMate – AI-Powered Smart Student Support System

**Tagline:** AI-Powered Smart Student Support System  
**Slogan:** Your Campus. Your Support. One Smart Platform.  
**Track:** Track 1 – Student Triage & Routing (ServiceNow-Aligned Architecture)

---

## Core Features
- **Secure Sign In & Admin-Only Provisioning:** Bcrypt password hashing, `HttpOnly` signed session cookies (`Secure` over HTTPS), Forgot/Reset Password flow, optional Google OAuth, and strict Admin-only creation of Student, Staff, and authorized Admin accounts.
- **AI Smart Triage & Automated Routing:** Pure-Python TF-IDF + Multinomial Naive Bayes NLP classifier (plus optional Gemini API integration), sentiment & distress detection, urgency scoring, TF-IDF cosine duplicate detection, SLA deadline prediction, and ServiceNow Incident payload preview.
- **Unified Submit Complaint (Typed + Voice + Multi-Attachment):** Inline microphone speech-to-text & TTS playback (`en-IN`, `te-IN`, `hi-IN`, `ta-IN`, `kn-IN`, `ml-IN`, `mr-IN`) directly inside the Complaint Description box, plus optional multiple file attachments (PDF, JPG, JPEG, PNG, DOCX, DOC, TXT) with previews and timeline tracking.
- **7-Language Support:** Full UI localization, Knowledge Base search, and AI Student Assistant across **English, Telugu, Hindi, Tamil, Kannada, Malayalam, and Marathi** with state-preserving language switching.
- **Smart Campus Navigation:** Interactive campus map, searchable 12-category directory, Dijkstra shortest & step-free accessible routes, optional external OpenStreetMap/Google Maps links, clearly labelled sample mode, and Admin Campus Map Manager.
- **Role-Based Dashboards:** Student Dashboard, Department Staff Dashboard, Admin Command Center, AI Triage Dashboard, Escalations Monitor (auto SLA breach escalation), Feedback Portal, and CSV Report Export.

---

## Demo Login Credentials
| Role | Email | Password |
| :--- | :--- | :--- |
| **Student** | `student@edumate.edu` | `Student@123` |
| **Student (Telugu)** | `divya@edumate.edu` | `Student@123` |
| **Department Staff (Exam Cell)** | `staff.exam@edumate.edu` | `Staff@123` |
| **Department Staff (Academics)** | `staff.academics@edumate.edu` | `Staff@123` |
| **Department Staff (IT Helpdesk)** | `staff.it@edumate.edu` | `Staff@123` |
| **Admin** | `admin@edumate.edu` | `Admin@123` |

---

## Run Locally

### Option 1: Streamlit Application (Recommended for Streamlit Community Cloud)
1. Install Python 3.11+ and dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Start the Streamlit app:
   ```bash
   streamlit run streamlit_app.py
   ```
3. Open http://localhost:8501 in your browser.

### Option 2: Starlette / Uvicorn Application (Legacy Web API & Frontend)
1. Start the Starlette server:
   ```bash
   python run.py
   ```
2. Open http://127.0.0.1:8000 in your browser.

3. Run all automated tests (both Starlette & Streamlit suites):
   ```bash
   python -m pytest -v
   ```

---

## Streamlit Community Cloud Deployment Guide (PostgreSQL + Persistent Uploads)

EduMate runs cleanly on **Streamlit Community Cloud** using `streamlit_app.py` as the main file path. Because Streamlit Cloud container filesystems are ephemeral across restarts, EduMate persists **both database records AND uploaded complaint attachments / custom campus map images directly inside PostgreSQL** (`Attachment.file_data` binary column and `SystemSetting` base64 map storage).

### 1. Provision a Managed PostgreSQL Database
Create a free PostgreSQL database on **Neon** (`https://neon.tech`) or **Supabase** (`https://supabase.com`) and copy the connection string (for example: `postgresql://user:password@ep-example.us-east-2.aws.neon.tech/edumate?sslmode=require`).

### 2. Push Code to GitHub
Push this repository (including `streamlit_app.py`, `app/`, `requirements.txt`, and `.streamlit/config.toml`) to your GitHub repo. Note that `.gitignore` excludes `.streamlit/secrets.toml`, `.env`, local SQLite `.db` files, and `uploads/*`.

### 3. Deploy on Streamlit Community Cloud
1. Go to `https://share.streamlit.io` and click **Create app -> Deploy a public/private app from GitHub**.
2. Select your repository (`Neethikaaddanki9/EduMate`), branch (`main`), and set **Main file path** to:
   ```text
   streamlit_app.py
   ```
3. Open **Advanced settings -> Secrets** and paste your secrets following `.streamlit/secrets.toml.example`:
   ```toml
   EDUMATE_ENV = "production"
   EDUMATE_SECRET_KEY = "replace-with-strong-64-char-secret"
   EDUMATE_ADMIN_PROVISION_SECRET = "replace-with-strong-admin-provision-secret"
   DATABASE_URL = "postgresql://user:password@host/dbname?sslmode=require"

   # Optional external integrations
   # OPENAI_API_KEY = "sk-..."
   # GEMINI_API_KEY = "..."
   # TRANSLATE_API_KEY = "..."
   # SMTP_HOST = "smtp.gmail.com"
   # SMTP_PORT = "587"
   # SMTP_USER = "support@yourdomain.edu"
   # SMTP_PASSWORD = "app-password"
   ```
4. Click **Deploy!**. On first boot, EduMate automatically runs safe schema migrations and seeds the demo Student, Staff, and Admin accounts, departments, SLAs, multilingual Knowledge Base articles, and sample Campus Navigation map into PostgreSQL.

---

## Cloud Deployment Guide (Render or Railway — Starlette Version)

### Option A: Deploy on Render (Recommended — Blueprint Included)
This repository includes [`render.yaml`](render.yaml) configured with PostgreSQL, persistent upload disk, and `/health` check.

1. Push this project to a GitHub repository (`.gitignore` excludes local `.db`, `.env`, and `uploads/*`).
2. In the **Render Dashboard**, click **New + -> Blueprint** and select your repository.
3. Render automatically provisions:
   - **Web Service (`edumate-support`)** with:
     - Build Command: `pip install -r requirements.txt`
     - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips=*`
     - Health Check Path: `/health`
   - **PostgreSQL Database (`edumate-db`)** wired via `DATABASE_URL` (data persists across restarts and is shared by all users).
   - **Persistent Disk (`/var/data/uploads`)** wired via `EDUMATE_UPLOAD_DIR` (keeps uploaded complaint attachments and campus map images across deploys).
4. Optional: In the Render Web Service **Environment** tab, add any optional API keys (`GEMINI_API_KEY`, `TRANSLATE_API_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`).
5. Once Render finishes deploying, verify `https://<your-app>.onrender.com/health` returns `{"status": "ok", "database": "connected", ...}` and test Student, Staff, and Admin login in the browser.

*(Note: If deploying on Render's Free Web Service tier without a Persistent Disk, PostgreSQL data still persists, while local file uploads reset on container redeploy unless you attach a Render Disk or use a paid plan.)*

### Option B: Deploy on Railway
This repository includes [`railway.json`](railway.json) and [`Procfile`](Procfile).

1. Push this repository to GitHub.
2. In **Railway**, click **New Project -> Deploy from GitHub Repo** and select your repository.
3. Click **+ New -> Database -> Add PostgreSQL** in the same Railway project. Link `DATABASE_URL` to your web service (`${{Postgres.DATABASE_URL}}`).
4. Add a **Railway Volume** mounted at `/data/uploads` so complaint attachments persist across deployments.
5. Set Environment Variables on the web service:
   - `EDUMATE_ENV=production`
   - `EDUMATE_SECRET_KEY=<generate-strong-64-char-random-string>`
   - `EDUMATE_ADMIN_PROVISION_SECRET=<generate-strong-secret>`
   - `EDUMATE_UPLOAD_DIR=/data/uploads`
   - Optional API keys (`GEMINI_API_KEY`, `TRANSLATE_API_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SMTP_*`).
6. Railway uses `railway.json` (`startCommand`: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips=*`, `healthcheckPath`: `/health`).
7. Generate a public domain under **Settings -> Networking -> Generate Domain** and share the `https://...up.railway.app` URL with your teammates.

---

## Environment Variables Reference
| Variable | Required in Prod | Description |
| :--- | :---: | :--- |
| `EDUMATE_ENV` | Yes | Set to `production` in cloud deployments |
| `EDUMATE_SECRET_KEY` | Yes | Random secret key for signing session & reset tokens |
| `EDUMATE_ADMIN_PROVISION_SECRET` | Yes | Authorization secret for provisioning additional Admin accounts |
| `DATABASE_URL` or `EDUMATE_DATABASE_URL` | Yes | PostgreSQL connection string (`postgres://` auto-normalized to `postgresql://`) |
| `EDUMATE_UPLOAD_DIR` | Yes | Directory on persistent volume for attachments & custom map images |
| `GEMINI_API_KEY` | Optional | Enables Gemini AI classification & neural translation fallback |
| `TRANSLATE_API_KEY` | Optional | Google Cloud Translation v2 API key for arbitrary free-text translation |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Optional | Enables Google Sign-In OAuth (`/api/auth/google/callback`) |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` | Optional | Sends Forgot Password reset tokens via email in production |
| `SERVICENOW_INSTANCE` / `SERVICENOW_USER` / `SERVICENOW_PASSWORD` | Optional | Live ServiceNow instance credentials |
