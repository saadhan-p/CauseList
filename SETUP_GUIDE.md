# Collaborator Setup Guide — Karnataka Judiciary Cause List

This guide walks you through everything needed to set up and run the project locally on macOS, Linux, or Windows, including Telegram API credentials and channel configuration.

---

## 1. Prerequisites

Install these before starting:

- **Python**: `3.11` or `3.12` (`python3 --version`)
- **Node.js**: `20+` and `npm` (`node --version && npm --version`)
- **PostgreSQL**: `14+` running locally or accessible via `DATABASE_URL`
- **Git**: Latest (`git --version`)
- **Telegram Account**: An active Telegram account (mobile or desktop) that has joined the target court channels.

---

## 2. Security Rules (Read First)

Never commit or share these files/credentials in Git:
- `backend/.env` (contains your `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_PHONE`, and `DATABASE_URL`)
- `backend/*.session` (contains your authenticated Telegram session)

All three are already listed in [.gitignore](file:///Users/mpavan/Documents/CauseList/.gitignore).

---

## 3. Get Telegram API Credentials

1. Open https://my.telegram.org in your browser.
2. Log in with your phone number (international format, e.g. `+919876543210`) and enter the confirmation code sent to your Telegram app.
3. Click **API development tools**.
4. Fill in **App title** (e.g. `KarnatakaCauseList`) and **Short name** (e.g. `kacauselist`), choose **Desktop** or **Other**, and submit.
5. Copy your **`App api_id`** (number) and **`App api_hash`** (32-char string).

> **Important:** Make sure your Telegram account has already joined any **private** channels you plan to configure. Public channels (like `https://t.me/bengalurusmallcausescourts`) can be read directly.

---

## 4. Backend Setup (FastAPI + Telethon)

### 4.1 Create Virtual Environment & Install Packages

**macOS / Linux:**
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell):**
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

*(Optional OCR support for scanned PDFs/images: `pip install rapidocr-onnxruntime` or install Tesseract OCR on your OS.)*

### 4.2 Configure `backend/.env`

Copy `backend/.env.example` to `backend/.env` and fill in your details:

```env
TELEGRAM_API_ID=12345678
TELEGRAM_API_HASH=your_32_character_api_hash
TELEGRAM_PHONE=+919876543210
TELEGRAM_SESSION_NAME=karnataka_causelist
FRONTEND_URL=http://localhost:5173
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/causelist

# Comma-separated channel usernames or links (use @ or https://t.me/..., NOT #)
TELEGRAM_CHANNELS=https://t.me/bengalurusmallcausescourts

# Set to false once Telegram credentials are configured
ENABLE_DEMO_DATA=false
```

Create the PostgreSQL database and apply migrations:

```bash
createdb causelist
cd backend && ./venv/bin/alembic upgrade head
```

### 4.3 One-Time Telegram Login (OTP Verification)

Run this once inside `backend/` (with `venv` activated):

```bash
python3 -m scripts.telegram_login
```

Enter the OTP sent to your Telegram app (and 2FA password if enabled). When you see:
```text
Signed in successfully as <Your Name>
```
your `karnataka_causelist.session` file is ready.

### 4.4 Start the Backend Server

```bash
cd backend
./venv/bin/uvicorn app.main:app --reload --port 8000
```
*(Windows: `.\venv\Scripts\uvicorn app.main:app --reload --port 8000`)*

Verify it's running at http://localhost:8000/docs or http://localhost:8000/health.

---

## 5. Frontend Setup (React + Vite + Ant Design)

Open a **second terminal**:

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

---

## 6. Using the Application

1. **Dashboard (`http://localhost:5173`)**:
   - Select a **Hearing Date** and click **Fetch Cause Lists**.
   - The backend sequentially checks all configured channels, clicks any inline court-hall buttons (`SCCH01`–`SCCH26`, etc.), downloads/parses PDFs/HTML/Excel/Images, deduplicates records, and saves everything to PostgreSQL.
   - Previously fetched dates appear under **Saved in Local DB** and auto-load when selected.
   - You can also add/remove channels at runtime via **+ Add Channel** or manually upload a file via **Upload PDF / Excel / Image**.
2. **Cause List (`http://localhost:5173/causelist`)**:
   - Filter by **Hearing Date**, **Lawyer / Advocate**, **Court Hall** (supports `SCCH12`, `SCCH-12`, `SCCH01`, etc.), **District**, **Court Name**, or free-text search.
   - Click any column header to sort, click any row to inspect full case details and Telegram source references, or export to **PDF** / **Excel**.
3. **Reports (`http://localhost:5173/reports`)**:
   - View **Lawyer-wise** and **Court-Hall-wise** grouped case breakdowns.

---

## 7. Verification & Diagnostics

- **Run backend tests:**
  ```bash
  cd backend
  ./venv/bin/python -m pytest -v
  ```
- **Typecheck & build frontend:**
  ```bash
  cd frontend
  npx tsc --noEmit && npm run build
  ```
- **Inspect a channel's latest Telegram posts & inline buttons:**
  ```bash
  cd backend
  ./venv/bin/python -m scripts.inspect_channel https://t.me/bengalurusmallcausescourts
  ```

---

## 8. Common Troubleshooting

| Issue | Cause & Fix |
|---|---|
| `ECONNREFUSED 127.0.0.1:8000` in frontend terminal | Backend is not running. Start `uvicorn` on port `8000` in a second terminal. |
| `No module named 'telethon'` or `Permission denied` on `pip install` | `venv` is not activated. Run `source venv/bin/activate` or use `./venv/bin/python` / `./venv/bin/pip`. |
| `PhoneNumberInvalidError` during login | `TELEGRAM_PHONE` must include `+` and country code with no spaces (e.g. `+919876543210`). |
| `EMPTY (NO LIST)` for a channel | Either no cause list was posted for that exact date, or `TELEGRAM_CHANNELS` used `#` instead of `@` / `https://t.me/...`. Run `scripts.inspect_channel` to check recent post dates. |
| `FloodWaitError` from Telegram | Telegram rate-limited the account. Wait the requested seconds before fetching again, and avoid clicking Fetch repeatedly in rapid succession. |

