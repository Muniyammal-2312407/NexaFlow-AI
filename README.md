# NexaFlow AI — From Intent to Action.

**Selected Hackathon Track:** **Track 1 – Autopilot** (*Beyond the Chat Box – AI Agent Hackathon* by Vlinder)

**NexaFlow AI** is a conversational, human-in-the-loop autonomous AI Agent built with **Python**, **Streamlit**, **Pandas**, **OpenPyXL**, **Plotly**, and **SQLite** (with optional **Google Gemini API** integration). Unlike conventional chatbots that only generate text, NexaFlow AI understands natural-language objectives across multi-turn conversations, builds execution plans, runs real tools, pauses for human approval before sensitive file operations, verifies deliverables on disk, and tracks real execution analytics in SQLite.

---

## 1. What Problem NexaFlow AI Solves

Analysts, students, and operations teams spend hours on repetitive spreadsheet and reporting workflows:
- Auditing multi-sheet Excel workbooks for missing values and duplicate rows.
- Calculating revenue totals, averages, min/max bounds, and best-selling products.
- Building formatted `Summary` worksheets without overwriting original data.
- Generating HTML & Markdown reports, sorting output files into folders, and verifying deliverables.

Standard chatbots only reply with text instructions. NexaFlow AI **executes** the workflow end-to-end safely.

---

## 2. System Architecture

```text
├── app.py                        # Streamlit 6-page workspace (Chat primary + Operations Dashboard)
├── config.py                     # NexaFlow AI identity, Midnight Indigo palette, workspace limits
├── requirements.txt              # Reproducible dependencies
├── .env.example                  # Environment template (API keys never committed)
├── .gitignore                    # Excludes .env, data/, logs/, outputs/, uploads/
│
├── assets/
│   ├── nexaflow_logo.svg         # Full NexaFlow AI vector lockup
│   ├── nexaflow_icon.svg         # Compact vector emblem
│   └── nexaflow_icon.png         # Browser favicon & compact icon
│
├── ui/
│   ├── styles.py                 # Midnight Indigo & Electric Violet CSS + Inter typography
│   └── components.py             # Logo headers, chat bubbles, collapsible Agent Activity, Approval & Completion cards
│
├── agent/
│   ├── conversation.py           # Multi-turn ConversationEngine + collapsible activity snapshots
│   ├── planner.py                # Local Deterministic Planner + optional Gemini JSON planner
│   ├── executor.py               # 8-stage execution engine, checkpoints & approval resume
│   ├── verifier.py               # Independent verification of tool outputs & artifacts
│   ├── memory.py                 # Working AgentMemory snapshots & persistent memory bridge
│   └── job_manager.py            # SQLite background job queue, deduplication & crash recovery
│
├── tools/                        # 8-Tool Registry (no eval() or arbitrary shell execution)
│   ├── registry.py               # Structured ToolRegistry with schemas & permissions
│   ├── tabular_utils.py          # Shared Pandas/NumPy/Plotly profiling & untrusted-cell scanner
│   ├── csv_analyzer.py           # CSV dataset analyzer
│   ├── excel_analyzer.py         # Multi-sheet .xlsx analyzer (openpyxl + Pandas)
│   ├── excel_updater.py          # Non-destructive .xlsx Summary sheet updater (approval-gated)
│   ├── text_summarizer.py        # Extractive TF-frequency summarizer + optional Gemini summary
│   ├── file_organizer.py         # Extension-based preview & approval-gated file mover
│   ├── report_generator.py       # Downloadable Markdown (.md) & HTML (.html) report generator
│   ├── calculator.py             # Safe AST-whitelisted mathematical evaluator
│   └── file_verifier.py          # Disk verification (existence, size, SHA-256, openpyxl check)
│
├── safety/                       # Workspace sandboxing, validation, untrusted doc scan, approval queue
├── database/                     # SQLite persistence (8 tables: tasks, steps, logs, jobs, memory, audit, conversations, messages)
├── utils/                        # Secret-redacting logger, JSON-safe helpers, demo data seeding
├── sample_data/                  # sample_sales.xlsx, sample_sales.csv, sample_notes.txt, demo_workspace/
└── tests/                        # 31 automated pytest tests
```

---

## 3. Registered Tools (`ToolRegistry`)

| Tool | Role | Mutating | Approval Required |
| --- | --- | :---: | :---: |
| `csv_analyzer` | Reads CSV files, calculates metrics, detects missing/duplicate rows, builds charts | No | No |
| `excel_analyzer` | Reads multi-sheet `.xlsx` workbooks, inspects sheets, computes metrics & charts | No | No |
| `excel_updater` | Previews & creates a new `.xlsx` copy preserving original sheets + formatted `Summary` tab | Yes | Yes |
| `text_summarizer` | Summarizes `.txt`/`.md` documents or pasted text | No | No |
| `file_organizer` | Categorizes files by extension, previews moves, moves files after approval | Yes | Yes |
| `report_generator` | Generates downloadable `.md` and `.html` reports with interactive Plotly charts | Yes | No |
| `calculator` | Safe AST-based math evaluation (zero `eval()`/`exec()`) | No | No |
| `file_verifier` | Verifies saved `.xlsx`, `.md`, `.html` files on disk (SHA-256 + `openpyxl` validation) | No | No |

---

## 4. Safety Mechanisms

- **Workspace Sandboxing & Path Traversal Protection:** Blocks paths outside the project workspace, `.env`, `.git`, database files, and source directories.
- **No Overwrite & No Automatic Deletion:** Original uploaded files remain strictly read-only; file deletion is blocked by policy.
- **Human-in-the-Loop Approvals:** Workbook updates (`excel_updater`) and file moves (`file_organizer`) render inline Approval Cards inside the chat stream and pause until approved or rejected.
- **Untrusted Document Protection:** Uploaded text and spreadsheet cells are scanned for embedded prompt-injection instructions and treated strictly as inert data.
- **Secret Redaction & No Arbitrary Shell/`eval`:** `GEMINI_API_KEY` is read solely from `.env`/environment variables and automatically redacted in logs and SQLite records.

---

## 5. Installation & Setup

```bash
# 1. Clone the repository
git clone https://github.com/<your-username>/TaskPilot-AI.git
cd TaskPilot-AI

# 2. (Optional) Create & activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Optional: Set GEMINI_API_KEY in .env for Gemini AI Mode
copy .env.example .env

# 5. Launch NexaFlow AI
streamlit run app.py
```

Open `http://localhost:8501`.

---

## 6. Demo Steps (Track 1 – Excel Autopilot)

1. Open the **Chat** page (*"What can I help you get done?"*).
2. Click **📊 Analyze Excel** (or upload your own `.xlsx` file and ask NexaFlow AI to analyze sales, create a summary sheet, generate a report, and organize output files).
3. Expand the **Agent Activity** bar to inspect real execution stages, active tool, elapsed time, and step results.
4. Review the inline **Approval Card** for `excel_updater` (`Summary` worksheet preview) and click **Approve**.
5. Review the second **Approval Card** for `file_organizer` and click **Approve**.
6. Inspect the **Completion Card** and download the updated `.xlsx` workbook, `.md` report, and `.html` report.
7. Visit **Dashboard** to see real SQLite KPIs, success rate, tasks over time, tool usage distribution, recent activity feed, and generated files.

---

## 7. Testing Evidence

- **`python -m pytest -v`:** **31 passed** across conversation engine, planner, 8 tools, safety guardrails, background job recovery, Dashboard SQLite analytics, and branding asset checks.
- **Streamlit `AppTest`:** All 6 workspace pages (`💬 Chat`, `📊 Dashboard`, `📁 Files & Data Workspace`, `📜 Activity History`, `🛡️ Safety Center`, `⚙️ Settings`), Excel Autopilot two-approval downloads, rejection flow, Dashboard Quick Actions, and conversation switching verified with zero exceptions.
- **HTTP Health Check:** Live `streamlit run` verified (`/_stcore/health` → `200 ok`, `/` → `200`).
- **Gemini Integration Status:** Implemented for when `GEMINI_API_KEY` is set in `.env`; not live-tested in this environment because no API key is configured. All verified runs executed in **Local Deterministic Mode**.

---

## 8. Remaining Limitations

- Without `GEMINI_API_KEY`, NexaFlow AI runs in **Local Deterministic Mode** (rule-based NLU/planning, transparently labeled in the UI).
- Background jobs run via in-process Python threads backed by SQLite, suited for single-node local/hackathon deployments.
- `file_organizer` categorizes top-level files within the target workspace folder rather than deep recursive folder trees.
