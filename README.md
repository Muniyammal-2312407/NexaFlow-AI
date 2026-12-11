# 🧭 TaskPilot AI — Conversational Autonomous AI Agent

**Selected Hackathon Track:** **Track 1 – Autopilot** (*Beyond the Chat Box – AI Agent Hackathon* by Vlinder)

TaskPilot AI is a conversational, human-in-the-loop autonomous AI Agent built with **Python**, **Streamlit**, **Pandas**, **OpenPyXL**, **Plotly**, and **SQLite** (with optional **Google Gemini API** integration). Unlike a normal chatbot that only generates text, TaskPilot AI communicates naturally across multi-turn conversations, asks clarification questions when needed, combines follow-up instructions, builds structured plans, runs real tools, pauses for human approval before modifying files, verifies outputs on disk, and persists conversations, background jobs, and memory in SQLite.

---

## 1. What Problem TaskPilot AI Solves

Analysts, students, and operations teams spend hours on repetitive spreadsheet and reporting workflows:
- Auditing multi-sheet Excel workbooks for missing values and duplicate rows.
- Calculating revenue totals, averages, min/max bounds, and best-selling products.
- Building formatted `Summary` worksheets without overwriting original data.
- Generating HTML & Markdown reports, sorting output files into folders, and verifying deliverables.

Normal chatbots only reply with text instructions. TaskPilot AI **acts** end-to-end under strict safety guardrails.

## 2. Why It Is an AI Agent Rather Than a Normal Chatbot

1. **Multi-Turn Intent & Clarification (`agent/conversation.py`):** Recognizes greetings, ambiguous requests, file uploads without instructions, additive follow-up instructions (*"Also generate a summary sheet"*), and grounded Q&A over real tool outputs.
2. **Structured Planning & Dynamic Tool Selection (`agent/planner.py`):** Maps natural-language goals into validated multi-step plans across 8 tools (`ToolRegistry`).
3. **Real-World Execution & Checkpoints (`agent/executor.py`, `agent/job_manager.py`):** Runs real Pandas/OpenPyXL/Plotly/file operations with bounded retries, background job checkpoints, duplicate prevention, and restart recovery.
4. **Human-in-the-Loop Safety & Verification (`safety/`, `tools/file_verifier.py`):** Previews proposed workbook edits and file moves inside chat, waits for approval, verifies generated files with SHA-256 and `openpyxl`, and logs every decision.

---

## 3. How the Agent Works

```text
USER CONVERSATION
  → INTENT UNDERSTANDING (clarification, follow-up, or execution)
  → TASK PLANNING (Local Deterministic Planner or optional Gemini AI)
  → TOOL SELECTION (8-tool structured registry)
  → PERMISSION CHECK (workspace bounds, extension/size, prompt scan)
  → REAL TOOL EXECUTION (with checkpoints & retries)
  → HUMAN APPROVAL GATE (when creating updated workbooks or moving files)
  → RESULT VERIFICATION (disk existence, SHA-256, openpyxl Summary check)
  → FINAL RESPONSE (completion card, charts & downloadable artifacts)
```

---

## 4. System Architecture

```text
TaskPilot-AI/
├── app.py                        # Streamlit 7-page workspace (AI Agent primary chat screen)
├── config.py                     # Theme (#F7F8FC, #FFFFFF, #5267E8), paths & limits
├── requirements.txt              # Reproducible dependencies
├── .env.example                  # Environment template (API keys never committed)
├── .gitignore                    # Excludes .env, data/, logs/, outputs/, uploads/
│
├── ui/
│   ├── styles.py                 # Premium enterprise AI SaaS CSS styling
│   └── components.py             # Chat bubbles, Live Activity Panel, Approval & Completion cards
│
├── agent/
│   ├── conversation.py           # Multi-turn ConversationEngine + 8-stage activity snapshots
│   ├── planner.py                # Local Deterministic Planner + optional Gemini JSON planner
│   ├── executor.py               # 8-stage execution engine, checkpoints & approval resume
│   ├── verifier.py               # Independent verification of tool outputs & artifacts
│   ├── memory.py                 # Working AgentMemory snapshots & persistent memory bridge
│   └── job_manager.py            # SQLite background job queue, deduplication & crash recovery
│
├── tools/
│   ├── registry.py               # Structured ToolRegistry (8 approved tools, schemas & permissions)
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
├── safety/
│   ├── permissions.py            # Workspace confinement & protected path blocking
│   ├── validator.py              # File type/size validation & untrusted instruction scanner
│   └── approval.py               # Human approval queue & SQLite safety_audit table
│
├── database/
│   ├── db.py                     # SQLite schema initialization (8 tables)
│   ├── conversations.py          # Persistent conversations & multi-turn message store
│   ├── history.py                # Task history, step details & dashboard KPIs
│   ├── jobs.py                   # Background job persistence & idempotency checks
│   └── memory_store.py           # User-scoped persistent memory (outcomes, preferences, tool freq)
│
├── utils/
│   ├── logger.py                 # Automatic secret/API-key redacting logger
│   └── helpers.py                # JSON-safe serialization & sample data seeding
│
├── sample_data/
│   ├── sample_sales.xlsx         # Multi-sheet sample sales workbook (Sales_Data + Product_Catalog)
│   ├── sample_sales.csv          # Sample CSV sales dataset
│   ├── sample_notes.txt          # Sample strategy document
│   └── demo_workspace/           # Unorganized sample files for File Organizer demo
│
└── tests/                        # 29 automated pytest tests
```

---

## 5. Tool Execution (`ToolRegistry`)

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

## 6. Safety Mechanisms

- **Workspace Sandboxing & Path Traversal Protection:** Blocks paths outside `TaskPilot-AI`, `.env`, `.git`, `taskpilot.db`, and application source directories.
- **No Overwrite & No Automatic Deletion:** Original uploaded files remain strictly read-only; deletion operations are blocked by policy.
- **Human-in-the-Loop Approvals:** Workbook updates (`excel_updater`) and file moves (`file_organizer`) render inline preview cards inside the chat stream and pause until approved or rejected.
- **Untrusted Document Protection:** Uploaded files and spreadsheet cells are treated purely as untrusted data and scanned for embedded instruction-override attempts.
- **Secret Redaction & No Arbitrary Shell/`eval`:** `GEMINI_API_KEY` is read solely from `.env`/environment variables and automatically redacted in logs and SQLite records.

---

## 7. Example Workflows

### Conversational Multi-Turn Workflow
1. **User:** *"Analyze my sales Excel."*
2. **TaskPilot AI:** Asks the user to upload their `.xlsx`/`.csv` workbook (or reply `"use sample"`).
3. **User:** Uploads `sample_sales.xlsx`.
4. **TaskPilot AI:** Inspects both worksheets (`Sales_Data`, `Product_Catalog`) and asks to proceed or add instructions.
5. **User:** *"Also generate a summary sheet."*
6. **TaskPilot AI:** Combines the instructions, runs analysis, pauses with an inline Approval Card for the `Summary` worksheet, writes the new workbook upon approval, verifies it, and offers a downloadable `.xlsx` + grounded follow-up Q&A.

### Full One-Shot Autopilot Workflow
> *"Analyze this sales Excel file, calculate total revenue, identify the best-selling product, find missing values and duplicates, create a summary sheet, generate a report and organize the output files."*

Executes `excel_analyzer` → `excel_updater` (approval gate) → `report_generator` → `file_organizer` (approval gate) → `file_verifier`, returning downloadable `.xlsx`, `.md`, and `.html` files plus interactive Plotly charts and Before-vs-After metrics.

---

## 8. Installation & How to Run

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

# 5. Run TaskPilot AI
streamlit run app.py
```

Open `http://localhost:8501`.

---

## 9. Testing Evidence

- **`python -m pytest -v`:** **29 passed** across planner, tools, safety, executor, background jobs, persistent memory, and conversational multi-turn tests (`tests/test_conversation.py`, `tests/test_autopilot_e2e_and_jobs.py`, `tests/test_executor_and_db.py`, `tests/test_planner.py`, `tests/test_safety.py`, `tests/test_tools.py`).
- **Streamlit `AppTest`:** All 7 sidebar pages (`AI Agent`, `Dashboard`, `File Analyzer`, `Execution History`, `Safety Center`, `Settings`, `About Project`) and the end-to-end suggestion-card + two-approval conversational workflow verified cleanly with zero exceptions.
- **HTTP Health Check:** Live `streamlit run` verified (`/_stcore/health` → `200 ok`, `/` → `200`).
- **Gemini Integration Status:** Implemented in `agent/planner.py`, `agent/conversation.py`, and `tools/text_summarizer.py`, ready when `GEMINI_API_KEY` is provided. Not live-tested in this environment because no API key is configured; all verified tests ran in Local Deterministic Mode.

---

## 10. Known Limitations

- Without `GEMINI_API_KEY`, TaskPilot AI runs in **Local Deterministic Mode** (rule-based NLU and planning, transparently labeled in the UI).
- Background jobs run via in-process threads backed by SQLite, suited for single-node local/hackathon deployments.
- `file_organizer` organizes top-level files in a target directory rather than recursive nested folder trees for safer previews.
