# Workforce Management Application

## Overview

The workspace is consolidated into one frontend and one backend:

```text
attendance-meeting/
├── backend/
│   ├── app/                         # Attendance, ODC, hierarchy, analytics, chatbot/RAG
│   ├── meeting-backend/             # Meeting upload, auth, summaries, tasks
│   ├── attendance.db
│   └── organization_hierarchy.db
├── frontend/                        # React/Vite interface
├── requirements.txt                 # Shared Python dependencies
├── install.bat
├── start.bat
├── .env.example
├── .gitignore
└── README.md
```

All existing UI and backend behavior is preserved. Normal startup does not delete SQLite databases.

## Prerequisites

- Windows 10/11
- Python 3.10 or newer
- Node.js 18 or newer
- npm

## First-time installation

1. Copy `.env.example` to `.env`.
2. Double-click `install.bat`, or run it from Command Prompt.

The installer creates `.venv`, installs root `requirements.txt`, and runs `npm install` once.

## Start the application

Double-click `start.bat` or run:

```bat
start.bat
```

Services:

- Main backend/API: http://127.0.0.1:8002
- API documentation: http://127.0.0.1:8002/docs
- Meeting backend: http://127.0.0.1:8001
- Frontend: http://localhost:5173

## Microsoft Outlook

Outlook integration is optional. Add these values to `.env`:

```text
MICROSOFT_CLIENT_ID=
MICROSOFT_CLIENT_SECRET=
MICROSOFT_TENANT_ID=common
MICROSOFT_REDIRECT_URI=http://localhost:8002/api/outlook/callback
FRONTEND_URL=http://localhost:5173
```

Without credentials, the internal calendar and all existing calendar functionality continue working.

## Databases

- `backend/attendance.db` — employees, attendance, profiles, ODC, and app notifications
- `backend/organization_hierarchy.db` — organization hierarchy
- `backend/meeting-backend/meeting.db` — meeting users, meetings, summaries, and tasks
- `backend/app/chatbot/rag/chroma_db/` — persisted RAG vector data

Keep databases backed up before data resets. Setting `RESET_ON_STARTUP=true` intentionally recreates the main attendance database and should not be used for normal operation.

## Backup

A pre-consolidation full workspace archive was created at:

`C:\Users\sanjanavinu.kannan\Downloads\attendance-meeting-full-backup-2026-12-01.zip`

## Manual commands

Main backend:

```bat
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload
```

Meeting backend:

```bat
cd backend\meeting-backend
..\..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

Frontend:

```bat
cd frontend
npm install
npm run dev
```

## Validation

Frontend production build:

```bat
cd frontend
npm run build
```

Python syntax validation:

```bat
.venv\Scripts\python.exe -m compileall backend/app backend/meeting-backend
```



Run in terminal starts the start.bat 

```bat
cd /d "C:\Users\sanjanavinu.kannan\Downloads\attendance-meeting"
start.bat
```
