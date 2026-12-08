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

## GitHub & Render Production Deployment Guide

> **Note:** Do not deploy publicly without explicit authorization. Always keep `.env` and `instance/` out of Git.

1. **Push to GitHub:**
   ```bash
   git init
   git add .
   git commit -m "Initial Personal Finance Manager release"
   git branch -M main
   git remote add origin <your-github-repo-url>
   git push -u origin main
   ```
2. **Deploy on Render (using `render.yaml` Blueprint):**
   - Connect your GitHub repository in Render -> **New Blueprint Instance**.
   - Render provisions the PostgreSQL database (`personal-finance-db`) and web service (`personal-finance-manager`) using `Procfile` / `render.yaml`.
   - Set `DEFAULT_ADMIN_USERNAME` and a strong `DEFAULT_ADMIN_PASSWORD` in Render's Environment Variables dashboard before first boot.
   - Health check endpoint: `/health` (verifies app + PostgreSQL connectivity).
3. **Rollback Procedure:**
   - In Render Dashboard -> **Deploys**, select the previous healthy deploy and click **Rollback to this deploy**.
   - If a schema migration needs reverting: `flask --app wsgi.py db downgrade`.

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
