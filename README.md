# Personal Finance Manager

A full-stack personal finance, independent expense tracker, trip budget, analytics, and reporting application built with **Python + Flask + SQLAlchemy + Chart.js**, styled as a modern desktop and mobile app (dark & light modes, PWA-ready).

- **Currency:** INR (`₹`) with Indian numbering (`₹1,23,456.78`) and exact integer-paise storage (no floating-point rounding drift)
- **Timezone:** `Asia/Kolkata` (IST)
- **Default Date Format:** `DD-MM-YYYY`

---

## Quick Start (Local Laptop)

### One-Click Startup
- **Windows:** Double-click `run.bat` (or run `.\run.bat` in terminal)
- **Linux / macOS:** `./run.sh`

Then open **http://127.0.0.1:5000** in your browser.

Default initial credentials (from `.env` / `.env.example` — change immediately in Settings -> Account Security):
- **Username:** `sakthi`
- **Password:** `ChangeMeNow123!`

### Manual Setup
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
flask --app run.py db upgrade
python scripts/init_db.py
python scripts/seed_demo.py   # Optional: load realistic INR demo data
python run.py
```

---

## Database Schema

Normalized SQLAlchemy schema (`migrations/`):
- `users` — Isolated user accounts (`pbkdf2:sha256:600000` password hashing)
- `user_settings` — Per-user currency, `DD-MM-YYYY`, `Asia/Kolkata`, theme (`dark`/`light`), monthly savings target
- `categories` — Income & expense categories, subcategories (`parent_id`), and trip category flags
- `payment_methods` — Cash, UPI, Bank transfer, Debit card, Credit card, Other
- `trackers` — Independent trackers (`trip`, `event`, `shopping`, `project`, `monthly`, `custom`) with budget & status
- `transactions` — Single source of truth (`amount_paise` BigInteger, nullable `tracker_id` with `ON DELETE SET NULL`, `is_demo` flag)
- `attachments` — Secure PDF & Image (`png`, `jpg`, `jpeg`, `webp`) receipt metadata & SHA-256 checksums
- `budgets` — Monthly, Category-wise, Tracker-wise, and Custom period budgets

### Anti-Double-Counting Guarantee
Every transaction lives once in `transactions` with a single optional `tracker_id`. Overall dashboard metrics count all transactions **once**, while each tracker/trip dashboard filters strictly by `tracker_id`. Deleting a tracker offers archive, unassign, or reassign — never silently deleting financial transactions.

---

## Automated Tests

```bash
.venv/Scripts/python.exe -m pytest -v
```

Covers authentication, exact paise math & Indian formatting, transaction CRUD, PDF/image receipt upload security, duplicate detection, independent trackers & trips, budget threshold alerts (75%, 90%, 100%, exceeded), all 12 reports + PDF/Excel/CSV exports, CSRF protection, cross-user isolation, backup/restore, and demo-data isolation.

---

## Backup & Restore

- **In-App:** Go to **Settings & Backup -> Full Account Backup (ZIP)** to download a complete ZIP containing `finance_backup.json` and all receipt files. Restore anytime from the same panel.
- **Automated CLI:**
  ```bash
  python scripts/backup_db.py
  ```
  Writes timestamped backups to `instance/backups/`.

---

## GitHub & Permanent Free Deployment (Render + Neon.tech PostgreSQL)

> **Why Neon.tech + Render?** Render's free PostgreSQL database expires after 30 days, whereas **Neon.tech** provides a permanent free PostgreSQL database and **Render** provides a permanent free Python Web Service.

### Step 1: Create a Free Permanent PostgreSQL Database on Neon.tech
1. Sign in to **https://neon.tech** (free GitHub/Google sign-in).
2. Click **Create a project** → name it `personal-finance` → select a region (e.g. Singapore or AWS Asia/US) → **Create project**.
3. On the project dashboard, click **Connection string** (choose **Pooled connection** or **Direct connection**) and copy the `postgresql://...` URL (it ends with `?sslmode=require`).

### Step 2: Deploy the Free Web Service on Render
1. Sign in to **https://dashboard.render.com** and click **New +** → **Blueprint** (or **Web Service** → connect `sakthi0820/PersonalFinanceTracker`).
2. Render reads `render.yaml` (`plan: free` web service only — no expiring Render database is created).
3. When prompted for environment variables:
   - **`DATABASE_URL`**: Paste your Neon.tech `postgresql://...` connection string (`postgres://` is also automatically normalized to `postgresql://`).
   - **`DEFAULT_ADMIN_PASSWORD`**: Set a strong login password for your account.
4. Click **Deploy** / **Apply**.

### Step 3: Automatic Database Initialization on First Launch
- On startup, `scripts/prestart.py` automatically runs `flask_migrate.upgrade()` against your Neon PostgreSQL database to create all tables (`users`, `transactions`, `trackers`, `budgets`, `categories`, `payment_methods`, `attachments`, `user_settings`) and seeds your initial account (`DEFAULT_ADMIN_USERNAME` / `DEFAULT_ADMIN_PASSWORD`) + default INR categories & payment methods.
- Health check endpoint: `/health` verifies both Flask and Neon PostgreSQL connectivity (`{"status": "ok", "database": "connected"}`).

### Rollback Procedure
- In Render Dashboard → **Deploys**, select the previous healthy deploy and click **Rollback to this deploy**.
- To revert a migration if needed: `flask --app wsgi.py db downgrade`.

---

## Android Mobile Application (`.apk`)

The `mobile/` folder contains a **100% offline-first** Capacitor Android application (`com.sakthi.personalfinance`) that stores all transactions, trackers, trips, budgets, and PDF/image receipts **privately on your own mobile device's local storage (IndexedDB)**—no external server or cloud database required.

- Opens straight into the app (optional 4-digit on-device PIN lock in **More -> Set / Clear App PIN**).
- Supports CSV export and full JSON Backup & Restore (compatible for transferring backups).
- Includes native Android `DownloadManager` support and custom `₹` launcher icons.

### Download the `.apk` Automatically via GitHub Actions
Once you push this repository to GitHub:
1. Open your GitHub repository -> **Actions** tab -> **Build Android APK & Run Tests**.
2. Wait for the workflow to finish (or click **Run workflow** manually).
3. Download **`FinanceManager-android-apk`** from **Artifacts**, unzip it, and install `FinanceManager-android.apk` on your Android phone.
