# Government Financial Management System (GFMS)

A Flask-based app for registration/authentication, budget allocation, and expense tracking.

## Deploy on Vercel

### 1) Project setup

1. Import this repository into Vercel.
2. Framework preset: **Other**.
3. Root directory: repository root.

### 2) Build/runtime config

This repo includes `vercel.json` and `requirements.txt`, so no manual build command is required.

- Runtime entrypoint: `api/index.py`
- Python dependencies are installed from `requirements.txt`
- Routes:
  - `/api/*` -> Flask app (`api/index.py`)
  - `/*` -> Flask app (`api/index.py`)

### 3) Environment variables (required)

Set these in Vercel Project Settings -> Environment Variables:

- `SECRET_KEY`
- `MYSQL_HOST`
- `MYSQL_PORT` (default `3306`)
- `MYSQL_USER`
- `MYSQL_PASSWORD`
- `MYSQL_DB`

Use `.env.example` as the reference.

### 4) API routing notes

- Frontend pages and form submissions are served by Flask routes.
- City-loading API is available at both:
  - `/get_cities/<state_id>`
  - `/api/get_cities/<state_id>`

### 5) Local run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

The app starts on `http://127.0.0.1:5000` by default.
