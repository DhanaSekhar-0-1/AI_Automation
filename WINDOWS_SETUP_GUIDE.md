# BookLeaf AI Automation — Windows Server 2022 Setup Guide

---

## 🎯 What This Project Does (Plain English)

BookLeaf Publishing is a self-publishing company in India. This system is an **AI-powered lead management bot** that:

1. **Captures leads** — when someone fills a website form, emails, or messages, their details auto-save to Airtable (like a smart CRM)
2. **Understands intent** — an AI model reads the message and decides: Is this a FAQ? A sales lead? An urgent complaint?
3. **Replies instantly** — sends an AI-generated response tailored to the inquiry (pricing, timelines, ISBNs, royalties, etc.)
4. **Escalates smartly** — if someone says "urgent" or "I want to speak to a human", it alerts your Slack channel and creates a task in Airtable
5. **Logs everything** — every conversation is saved so the team can review AI behavior
6. **Syncs to Google Sheets** — non-technical staff can see leads in a spreadsheet without touching Airtable

### The AI Stack (runs 100% locally, no API fees)
- **Ollama** — runs the Mistral 7B language model on your own machine
- **Sentence Transformers** — fast local embeddings for routing messages without hitting the LLM
- **Three-layer routing**: keyword match → semantic similarity → LLM classification (fastest to slowest)

---

## 📁 Project Folder Structure

```
bookleaf-ai/
├── .env                        ← Your API keys (copy from _env file)
├── credentials.json            ← Gmail OAuth (download from Google Cloud)
├── token.json                  ← Auto-generated after first Gmail auth
│
├── ai/
│   ├── embeddings.py           ← Semantic routing (sentence-transformers)
│   ├── ollama_client.py        ← Talks to local Ollama LLM
│   └── prompt_templates.py     ← All AI prompt text, FAQ answers
│
├── config/
│   └── settings.py             ← Reads .env, one config for everything
│
├── database/
│   └── schema.py               ← Python dataclasses matching Airtable tables
│
├── integrations/
│   ├── airtable_client.py      ← Read/write Airtable (Leads, Conversations, Tasks)
│   ├── gmail_client.py         ← Send emails + poll inbox
│   ├── sheets_client.py        ← Sync leads to Google Sheets
│   └── slack_client.py         ← Slack escalation alerts
│
├── workflows/
│   ├── intake_pipeline.py      ← FastAPI app — main entry point (port 8000)
│   └── routing.py              ← 3-layer intent classifier
│
├── ui/
│   └── app.py                  ← Gradio test chat UI (port 7860)
│
└── scripts/
    └── health_check.py         ← System status checker
```

---

## ✅ Prerequisites — Install These First

### 1. Python 3.12
Download: https://www.python.org/downloads/release/python-3120/

During install, **check "Add Python to PATH"** and **"Install for all users"**.

Verify in PowerShell:
```powershell
python --version
# Should show: Python 3.12.x
```

### 2. Git (to clone or manage files)
Download: https://git-scm.com/download/win

### 3. Ollama for Windows
Download: https://ollama.com/download/windows

Run the installer. After install, Ollama runs as a background service automatically.

Verify:
```powershell
ollama --version
```

---

## 🚀 Step-by-Step Setup

### Step 1 — Create Project Folder and Copy Files

```powershell
mkdir C:\bookleaf-ai
cd C:\bookleaf-ai
```

Copy all your uploaded files into this structure:
```
C:\bookleaf-ai\
├── ai\embeddings.py
├── ai\ollama_client.py
├── ai\prompt_templates.py
├── config\settings.py
├── database\schema.py
├── integrations\airtable_client.py
├── integrations\gmail_client.py
├── integrations\sheets_client.py
├── integrations\slack_client.py
├── workflows\intake_pipeline.py
├── workflows\routing.py
├── ui\app.py
├── scripts\health_check.py
└── .env
```

Also create empty `__init__.py` files in each subfolder (required by Python):
```powershell
# Run this from C:\bookleaf-ai
New-Item ai\__init__.py -Force
New-Item config\__init__.py -Force
New-Item database\__init__.py -Force
New-Item integrations\__init__.py -Force
New-Item workflows\__init__.py -Force
New-Item ui\__init__.py -Force
New-Item scripts\__init__.py -Force
```

### Step 2 — Create and Activate Virtual Environment

```powershell
cd C:\bookleaf-ai
python -m venv .venv
.venv\Scripts\Activate.ps1
```

If you get a "cannot be loaded" error, run this first:
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### Step 3 — Install Python Dependencies

```powershell
pip install --upgrade pip
pip install fastapi uvicorn[standard] httpx tenacity loguru pydantic pydantic-settings pyairtable google-auth google-auth-oauthlib google-api-python-client sentence-transformers numpy gradio rich
```

### Step 4 — Set Up the .env File

Create `C:\bookleaf-ai\.env` with this content (your actual keys from _env):

```env
# ── Airtable ──────────────────────────────────────────────────────────────────
AIRTABLE_API_KEY=your_airtable_personal_access_token
AIRTABLE_BASE_ID=appXXXXXXXXXXXXXX

# ── Ollama ────────────────────────────────────────────────────────────────────
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=mistral:7b-instruct
OLLAMA_TIMEOUT=30

# ── Gmail (OAuth2 – download credentials.json from Google Cloud Console) ──────
GMAIL_CREDENTIALS_PATH=./credentials.json
GMAIL_TOKEN_PATH=./token.json
GMAIL_SENDER_ADDRESS=your@gmail.com

# ── Google Sheets ─────────────────────────────────────────────────────────────
SHEETS_SPREADSHEET_ID=your_spreadsheet_id

# ── Slack ─────────────────────────────────────────────────────────────────────
SLACK_WEBHOOK_URL=your_slack_webhook_url

# ── App ───────────────────────────────────────────────────────────────────────
APP_HOST=0.0.0.0
APP_PORT=8000
APP_ENV=development       # development | production
LOG_LEVEL=INFO
WEBHOOK_SECRET=change_this_to_a_random_string

```

### Step 5 — Pull the AI Model via Ollama

Open a **new PowerShell window** (Ollama service should already be running):

```powershell
# Pull the main model (~4.1 GB — takes a few minutes)
ollama pull mistral:7b-instruct

# Verify it downloaded
ollama list
```

You should see `mistral:7b-instruct` in the list.

### Step 6 — Set Up Airtable

1. Go to https://airtable.com and log in (or create account)
2. Create a new **Base** named "BookLeaf AI"
3. Create these 3 tables with exact field names:

**Table: Leads**
| Field Name | Type |
|---|---|
| Name | Single line text |
| Email | Email |
| Phone | Phone number |
| Status | Single select (New, Contacted, Qualified, Escalated, Closed) |
| Source | Single select (Webhook, Gmail, Manual, Form, WhatsApp) |
| Notes | Long text |
| CreatedAt | Date/time |
| UpdatedAt | Date/time |

**Table: Conversations**
| Field Name | Type |
|---|---|
| LeadID | Single line text |
| LeadEmail | Email |
| UserMessage | Long text |
| AIResponse | Long text |
| Intent | Single select (FAQ, LeadQualify, Escalate, Unknown) |
| ModelUsed | Single line text |
| LatencyMs | Number |
| FlaggedForReview | Checkbox |
| Timestamp | Date/time |

**Table: Tasks**
| Field Name | Type |
|---|---|
| Title | Single line text |
| Owner | Single line text |
| DueDate | Date |
| Priority | Single select (Low, Medium, High, Urgent) |
| Status | Single select (Todo, In Progress, Done) |
| RelatedLead | Single line text |

Your Base ID is already in the .env file (`appJeeabebfb4NIp4`).

### Step 7 — Fix the Import Paths (Important!)

The code uses module imports like `from config import settings`. On Windows with the folder structure above, you need to run all commands **from** `C:\bookleaf-ai` and set PYTHONPATH.

Add this to your PowerShell session:
```powershell
$env:PYTHONPATH = "C:\bookleaf-ai"
```

To make it permanent (survives reboots):
```powershell
[System.Environment]::SetEnvironmentVariable("PYTHONPATH", "C:\bookleaf-ai", "Machine")
```

---

## ▶️ Running the Project

You need **two PowerShell windows** open at `C:\bookleaf-ai` with the venv activated.

### Window 1 — Start the FastAPI Pipeline Server

```powershell
cd C:\bookleaf-ai
.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "C:\bookleaf-ai"
uvicorn workflows.intake_pipeline:app --reload --host 0.0.0.0 --port 8000
```

You should see:
```
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Application startup complete.
```

### Window 2 — Start the Gradio Test UI

```powershell
cd C:\bookleaf-ai
.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "C:\bookleaf-ai"
python ui\app.py
```

You should see:
```
Running on local URL: http://0.0.0.0:7860
```

Open your browser: **http://localhost:7860**

---

## 🔍 Health Check

```powershell
cd C:\bookleaf-ai
.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "C:\bookleaf-ai"
python scripts\health_check.py
```

Expected output (all green):
```
Component              Status
─────────────────────────────────────
Ollama                 ✓ Running
Pipeline (FastAPI)     ✓ Running
Airtable               ✓ Connected
Gradio UI              ✓ Running
```

---

## 🧪 Test Messages to Try in the UI

Open http://localhost:7860 and try:

| Message | Expected Intent |
|---|---|
| "How much does publishing cost?" | FAQ → instant price answer |
| "I have a manuscript ready to publish" | LeadQualify → AI asks follow-up |
| "I want to speak to a manager" | Escalate → Slack alert + task created |
| "What is the turnaround time?" | FAQ → timeline answer |
| "Do you provide an ISBN?" | FAQ → ISBN answer |

---

## 🔁 Startup Scripts (Save as .ps1 files)

**start_pipeline.ps1** — save to `C:\bookleaf-ai\`:
```powershell
cd C:\bookleaf-ai
$env:PYTHONPATH = "C:\bookleaf-ai"
.venv\Scripts\Activate.ps1
uvicorn workflows.intake_pipeline:app --reload --host 0.0.0.0 --port 8000
```

**start_ui.ps1** — save to `C:\bookleaf-ai\`:
```powershell
cd C:\bookleaf-ai
$env:PYTHONPATH = "C:\bookleaf-ai"
.venv\Scripts\Activate.ps1
python ui\app.py
```

Double-click (or right-click → Run with PowerShell) to start each.

---

## ⚠️ Common Windows Issues & Fixes

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: config` | Set `$env:PYTHONPATH = "C:\bookleaf-ai"` |
| `cannot be loaded, script execution disabled` | Run `Set-ExecutionPolicy RemoteSigned -Scope CurrentUser` |
| Ollama not found | Restart PowerShell after installing Ollama |
| Port 8000 already in use | `netstat -ano \| findstr :8000` then `taskkill /PID <pid> /F` |
| Slow first LLM response | Normal — Mistral 7B loads into RAM on first call (30-60s) |
| `sentence_transformers` slow first run | Downloads model (~80MB) on first use, cached after |

---

## 📬 Gmail Setup (Optional — needed for email features)

1. Go to https://console.cloud.google.com
2. Create a project → Enable **Gmail API**
3. Create **OAuth 2.0 credentials** (Desktop app type)
4. Download as `credentials.json` → place at `C:\bookleaf-ai\credentials.json`
5. First time running gmail features, a browser window opens for authorization — it saves `token.json` automatically

---

## 🔄 Architecture Flow

```
User Message
     │
     ▼
POST /webhook/incoming (FastAPI, port 8000)
     │
     ├─ 1. Save/update Lead in Airtable
     │
     ├─ 2. Classify intent (3-layer):
     │       Layer 1: Keyword match (instant)
     │       Layer 2: Semantic similarity (local, ~50ms)
     │       Layer 3: Ollama LLM (local, 2-10s)
     │
     ├─ 3. Route to handler:
     │       FAQ        → keyword answer or LLM FAQ response
     │       LeadQualify → LLM asks about manuscript/needs
     │       Escalate   → Slack alert + Airtable Task created
     │       Unknown    → general LLM response
     │
     ├─ 4. Log Conversation to Airtable
     │
     └─ 5. Sync lead to Google Sheets (background)
```
