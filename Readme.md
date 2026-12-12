# CareerPilot AI — Installation & Local Run Guide

**Project:** CareerPilot AI (Group 10)  
**Repository:** https://github.com/linfelicis/Careerpilot  
**Stack:** Python · Streamlit · SQLite · OpenAI API (Optional) · Tavily API (Optional)

> **Overview:** CareerPilot AI is a local-first job application copilot designed for students and early-career applicants. It combines deterministic job matching, anti-fabrication resume verification, sourced interview practice (STAR feedback), and a drag-and-drop application tracker with follow-up reminders. All core features work locally without external API keys.

---

## 1. Environment Requirements

| Component | Requirement | Notes |
| :--- | :--- | :--- |
| **Operating System** | Windows 10/11, macOS, or Linux | Tested on Windows (PowerShell) and macOS |
| **Python** | Python **3.11+** (tested on 3.13.3) | Managed automatically if using `uv` |
| **Package Manager** | **`uv`** (recommended) or standard **`pip`** | `uv sync` reproduces exact versions from `uv.lock`; `pip` uses `requirements.txt` |
| **Database** | SQLite 3 (built into Python) | Local file `careerpilot.sqlite3` created automatically |
| **Browser** | Modern browser (Chrome, Edge, Safari, Firefox) | Interface runs locally on `http://localhost:8501` |
| **OpenAI API Key** | **Optional** | Enables GPT-4.1-mini drafting/feedback & Whisper audio transcription |
| **Tavily API Key** | **Optional** | Enables live web job fetching & question collection (controlled in backend) |

### Core Python Dependencies (from `pyproject.toml` / `requirements.txt`)

* **UI:** `streamlit`, `streamlit-sortables` (`pandas`, `altair`, `pillow` are installed automatically with Streamlit)
* **Document Parsing:** `pypdf` (PDF resumes; DOCX and TXT are parsed with the Python standard library)
* **AI & Web Search (Optional):** `openai`, `tavily-python` (`requests`, `httpx` are installed automatically with them)

---

## 2. Installation Instructions

### Step 1: Clone the Repository

```bash
git clone https://github.com/linfelicis/Careerpilot.git
cd Careerpilot
```

### Step 2: Install Dependencies (Choose Option A or Option B)

#### Option A: Using `uv` (Recommended — Reproducible Lockfile)

1. Install `uv` (if not already installed):
   * **Windows (PowerShell):**
     ```powershell
     powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
     ```
   * **macOS / Linux:**
     ```bash
     curl -LsSf https://astral.sh/uv/install.sh | sh
     ```
2. Sync dependencies in the project root directory (same level as `pyproject.toml` and `uv.lock`):
   ```bash
   uv sync
   ```
   This automatically creates a local `.venv` virtual environment and installs all locked dependencies.

#### Option B: Without `uv` (Standard Python `venv` + `pip`)

1. Create and activate a virtual environment:
   * **Windows (PowerShell):**
     ```powershell
     python -m venv .venv
     .venv\Scripts\activate
     ```
   * **macOS / Linux:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```
2. Install dependencies from `requirements.txt`:
   ```bash
   pip install -r requirements.txt
   ```

### Step 3: Import the Reviewed Interview Question Bank (Required on First Run)

A fresh clone has no `careerpilot.sqlite3`, so the question bank starts empty and the **Sourced Questions** tab will show nothing until you import it. Run this once before launching the app; it loads 377 reviewed, source-attributed questions (DBS, Maybank, Shopee, Grab, plus general role questions) into SQLite:

* **With `uv`:** `uv run python build_question_bank.py import`
* **Without `uv` (in activated `.venv`):** `python build_question_bank.py import`

---

## 3. API Keys & Backend Tavily Live-Search Switch

CareerPilot AI is designed to run **fully locally by default** using deterministic Python rules and a frozen snapshot of **550+ real MyCareersFuture job postings**. External APIs are optional and strictly controlled.

### 3.1 Configuring API Keys (`.streamlit/secrets.toml`)

To enable AI drafting, audio transcription, or live job fetching, create `.streamlit/secrets.toml` in the project root (this file is listed in `.gitignore` and is never committed to Git):

```toml
# Optional: Enables GPT-4.1-mini (CV tailoring, STAR feedback, match explanation)
# and Whisper (voice transcription). Leave empty or omit for local rule-based mode.
OPENAI_API_KEY = "sk-your-openai-key-here"

# Optional: Enables Tavily live web search for fetching fresh job postings
# when the backend live-search switch is turned on.
TAVILY_API_KEY = "tvly-your-tavily-key-here"
```

### 3.2 Tavily API Live-Search Switch (Backend-Controlled)

To avoid accidental API credit consumption, network latency, and non-reproducible results during grading or live demos, **live web search via Tavily is controlled in the backend rather than exposed as a public UI toggle**:

| Mode | Configuration | Behavior |
| :--- | :--- | :--- |
| **Offline / Frozen Snapshot Mode (Default)** | Backend live-search switch set to **OFF** (or `TAVILY_API_KEY` omitted) | Searches and ranks purely against the local frozen snapshot of 550+ real MyCareersFuture postings (plus any user-imported JDs). Zero network latency and 100% reproducible. |
| **Live Search Mode (On-Demand)** | Set backend live-search switch to **ON** in the job search module (`tavily_jobs.py` / `services.py`) **and** provide a valid `TAVILY_API_KEY` in `.streamlit/secrets.toml` | Queries public job pages via Tavily API in real time and appends newly parsed listings to the local SQLite job library. |
| **Batch Snapshot Refresh (CLI)** | Run `uv run python fetch_jobs.py` (or `python fetch_jobs.py`) with `TAVILY_API_KEY` configured | Manually refreshes the local job dataset from the command line without slowing down the web UI. |

### 3.3 OpenAI API Fallback Behavior

* **With `OPENAI_API_KEY`:** Job Matching displays AI explanations, CV Tailoring drafts tailored sections with GPT-4.1-mini (still strictly gated by the deterministic Python verifier), and Interview Preparation provides AI STAR evaluation and Whisper voice transcription.
* **Without `OPENAI_API_KEY`:** The sidebar displays a non-blocking notice (*"AI features are unavailable right now. All other pages work as usual."*). All core workflows—resume parsing, deterministic 60/40 job scoring, anti-fabrication verification, export blocking, and application tracking—continue to work fully offline.

---

## 4. How to Run Locally

### Option A: Using `uv` (Recommended)

From the project root directory, run:

```bash
uv run streamlit run app.py
```

### Option B: Without `uv` (Standard Python / Activated `.venv`)

Make sure your virtual environment is activated, then run `streamlit` directly:

**Windows (PowerShell):**

```powershell
.venv\Scripts\activate
streamlit run app.py
```

**macOS / Linux:**

```bash
source .venv/bin/activate
streamlit run app.py
```

*(If dependencies are installed globally in your Python environment, you can also run `streamlit run app.py` or `python -m streamlit run app.py` directly.)*

### Running on a Custom Port (Optional)

If default port `8501` is busy, specify `--server.port`:

```bash
uv run streamlit run app.py --server.port 8502
# or without uv:
streamlit run app.py --server.port 8502
```

Once started, open your browser and navigate to:

* **Local URL:** `http://localhost:8501` (or the custom port you specified)

---

## 5. Quick Verification Walkthrough

After launching the app, you can verify all five modules end to end:

1. **Job Discovery:** Click **Load Sample Resume** to fill the profile with a built-in synthetic candidate (no file needed), or upload your own PDF/DOCX/TXT resume and click **Read Resume** to auto-populate the profile fields. Review/edit entries, then click **Confirm Profile**. Browse or search the frozen job library on the right.
2. **Job Matching:** Select a job to inspect the deterministic match score (40 points eligibility + 60 points skills), matched requirements, skill gaps, and keyword search baseline.
3. **CV Tailoring:** Edit any section or intentionally insert an unsupported claim (e.g., an unbacked tool or metric), click **Save & Verify Changes**, and observe the red warning banner and disabled **Download Resume** button until the unsupported line is fixed or excluded.
4. **Interview Preparation:** Switch between **Sourced Questions** (with source links and collection dates) and **Mock Interview** (practice STAR answers, optional voice recording, and saved practice history).
5. **Application Tracker:** Drag cards across Kanban stages (`Saved`, `Applied`, `Interview`, `Offer`, `Rejected`), adjust the follow-up reminder threshold (default: 7 days), and view overdue reminders.

---

## 6. Project Structure & Data Privacy

```text
Careerpilot/
├── app.py                        # Main Streamlit application & 5-page UI
├── services.py                   # Deterministic job matching, parsing, and scoring rules
├── resume_verify.py              # Anti-fabrication verifier & CV/cover letter drafting
├── interview_ai.py               # Sourced question bank lookup & STAR evaluation
├── job_tracker_ext.py            # Application tracker, status board, and 7-day reminders
├── tavily_jobs.py                # Tavily API integration & backend live-search logic
├── fetch_jobs.py                 # Standalone CLI script to refresh job snapshots
├── build_question_bank.py        # CLI importer for the reviewed interview question bank
├── llm_client.py                 # OpenAI API wrapper (GPT-4.1-mini & Whisper) + logging
├── ui_extensions.py              # Kanban board CSS, entry editors, and JD import panel
├── telemetry.py                  # Local event & latency logging to SQLite
├── pyproject.toml & uv.lock      # Reproducible dependency specification (uv)
├── requirements.txt              # Standard pip dependency list
└── .streamlit/secrets.toml       # Local API keys (excluded via .gitignore)
```

**Privacy & Local Storage:**

* All user profiles, saved jobs, applications, and telemetry logs stay on your local machine in `careerpilot.sqlite3`.
* No applications are ever sent externally to employers (`Submit Application` records a local receipt in the tracker).
* Resume or answer text is sent to OpenAI **only** when `OPENAI_API_KEY` is explicitly configured and an AI feature is triggered.

---

## 7. Troubleshooting

* **Port `8501` is already in use:** Run `uv run streamlit run app.py --server.port 8502` (or `streamlit run app.py --server.port 8502`).
* **Only `[AI generated]` interview questions appear:** Company-specific sourced questions cover DBS, Maybank, Shopee, and Grab (with similar-role fallback for tech/data roles). If none appear for those companies, re-run `uv run python build_question_bank.py import` (or `python build_question_bank.py import`).