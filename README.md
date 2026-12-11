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
1. Install Python 3.11+ and dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Start the server:
   ```bash
   python run.py
   ```
3. Open http://127.0.0.1:8000 in your browser.
4. Run automated tests:
   ```bash
   python -m pytest -v
   ```

---

## Cloud Deployment Guide (Render or Railway)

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
