# Referral Job Hunter

Track software openings (`0-2 YoE`) across companies where your friends & relatives work, sorted latest-first and bucketed into **Relevant**, **On the Border**, and **Out of Range**.

## 1. Edit Your Connections (`data/connections.csv`)

Add rows to `data/connections.csv` (editable in Excel / Google Sheets):

```csv
connection_name,relation,company,portal_url,notes
Rahul Sharma,College Friend,Stripe,https://boards.greenhouse.io/stripe,Backend team
```

## 2. Backend (FastAPI + Worker + Gemini)

```powershell
cd backend
cp .env.example .env   # add your GEMINI_API_KEY
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

## 3. Frontend (Next.js SSR)

```powershell
cd frontend
npm run dev
```

Open `http://localhost:3000`.
