# 🧭 TaskPilot AI — Autonomous AI Agent

**Selected Hackathon Track:** **Track 1 – Autopilot** (*Beyond the Chat Box – AI Agent Hackathon* by Vlinder)

TaskPilot AI is an autonomous, human-in-the-loop task execution agent built with **Python**, **Streamlit**, **Pandas**, **OpenPyXL**, **Plotly**, and **SQLite** (with optional **Google Gemini API** integration). Unlike conventional chatbots that only output text suggestions, TaskPilot AI executes a complete multi-step real-world workflow from start to finish: analyzing multi-sheet Excel/CSV datasets, detecting missing and duplicate records, staging a formatted `Summary` worksheet for human approval, generating HTML & Markdown reports, organizing output files into folders, and verifying every artifact on disk.

---

## 1. Problem Statement

Business analysts, students, and operations teams spend hours on repetitive spreadsheet auditing and reporting workflows:
- Opening multi-sheet Excel workbooks to inspect columns, missing cells, and duplicate orders.
- Manually computing totals, averages, min/max bounds, and best-selling products.
- Building formatted summary tabs without accidentally overwriting source data.
- Exporting reports, sorting generated deliverables into folders, and verifying everything is intact.

Standard chat interfaces only describe what to do, while unguarded agent scripts that run arbitrary `eval()` or shell commands risk silent data loss.

## 2. Track Selected: Track 1 – Autopilot

TaskPilot AI focuses exclusively on **Track 1 – Autopilot**:
1. **Acts, not just writes:** Executes real data profiling, workbook creation, file organization, and disk verification.
2. **Real-world file changes:** Creates formatted `.xlsx` workbooks (`Summary` tab), HTML/Markdown reports, and organized output directories—only after human approval.
3. **Accurate information routing:** Passes structured metrics, charts, and artifact paths across steps via `AgentMemory` and SQLite checkpoints.
4. **Proves real-world value:** Captures before-and-after metrics comparing an explicitly labeled manual time estimate against measured automation runtime.

## 3. Real-World Problem & Proposed Solution

**Chosen Autopilot Workflow:** *Automated Excel/CSV Data Processing, Workbook Updating, Report Generation, and Output Organization.*

Given a natural-language prompt such as:
> *"Analyze this sales Excel sheet, calculate total revenue, identify the best-selling product, find missing and duplicate records, update the workbook with a summary sheet, generate a report and organize the output files."*

TaskPilot AI:
1. Validates the uploaded `.xlsx` or `.csv` file inside a sandboxed workspace.
2. Reads all worksheets via `openpyxl`/`pandas` without modifying the original file.
3. Computes revenue totals, averages, min/max, top-selling product, missing values, and duplicate rows.
4. Stages a preview of a new updated `.xlsx` workbook (`Summary` sheet + all preserved original sheets) and pauses for **Human Approval**.
5. Writes the updated workbook upon approval, generates HTML/Markdown reports with interactive Plotly charts, stages output file organization for approval, organizes files into category folders, and verifies every file on disk with SHA-256 checksums and `openpyxl` validation.

---

## 4. System Architecture

```text
TaskPilot-AI/
├── app.py                        # Streamlit AI SaaS Dashboard (7 navigation views)
├── config.py                     # Theme, workspace boundaries, limits, env loading
├── requirements.txt              # Reproducible Python dependencies
├── .env.example                  # Template env file (never commit .env)
├── .gitignore                    # Excludes .env, data/, logs/, outputs/, uploads/
├── README.md                     # Complete project documentation
├── DEMO_SCRIPT.md                # 3-minute live demo walkthrough
├── VLINDER_SUBMISSION_CHECKLIST.md
│
├── agent/
│   ├── planner.py                # Local Deterministic Planner + optional Gemini Planner
│   ├── executor.py               # 8-stage execution engine, checkpoints, retries, approval resume
│   ├── verifier.py               # Independent verification of outputs & artifacts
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
│   ├── db.py                     # SQLite schema initialization (6 tables)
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
│   ├── sample_sales.csv          # Sample CSV sales dataset (21 rows, intentional nulls & duplicate)
│   ├── sample_notes.txt          # Sample operations brief
│   └── demo_workspace/           # Unorganized sample files for File Organizer demo
│
└── tests/
    ├── test_planner.py
    ├── test_tools.py
    ├── test_safety.py
    ├── test_executor_and_db.py
    └── test_autopilot_e2e_and_jobs.py
```

---

## 5. Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend UI | Streamlit (`#F5F7FB`, `#243B64`, `#5B8DEF`, `#16A36A`, `#E6A23C`, `#202938`, `#FFFFFF`) |
| Backend | Python 3.13 |
| AI Integration (Optional) | Google Gemini API (`google-genai`) + Local Deterministic Fallback |
| Data & Excel Automation | Pandas, NumPy, OpenPyXL |
| Charts | Plotly |
| Persistence | SQLite (`tasks`, `task_steps`, `safety_audit`, `execution_logs`, `background_jobs`, `agent_memory`) |
| Testing | Pytest + Streamlit `AppTest` |

---

## 6. Agent Execution Workflow

```text
User Input → Task Understanding → Planning → Tool Selection → Safety Check → Execution → Verification → Final Result
```

- **Background Job Manager (`agent/job_manager.py`):** Tracks jobs across `QUEUED`, `RUNNING`, `WAITING_FOR_APPROVAL`, `COMPLETED`, `FAILED`, and `REJECTED` states in SQLite, prevents duplicate execution via `idempotency_key`, preserves approval gates across app restarts, and recovers interrupted `RUNNING`/`QUEUED` jobs without repeating completed file operations.
- **Persistent Agent Memory (`database/memory_store.py`):** Stores user-scoped task outcomes, workflow preferences, and frequently used tools in SQLite (never storing API keys, passwords, or PII), with inspection and clearing controls in the UI.

---

## 7. Tool Descriptions (`ToolRegistry`)

| Tool | Purpose | Mutating | Approval Required |
| --- | --- | :---: | :---: |
| `csv_analyzer` | Profiles CSV rows/columns, stats, missing/duplicate rows, sales metrics, Plotly charts | No | No |
| `excel_analyzer` | Reads multi-sheet `.xlsx` workbooks, lists worksheets, computes metrics & charts | No | No |
| `excel_updater` | Previews & creates a new `.xlsx` copy preserving original sheets + formatted `Summary` tab | Yes | Yes |
| `text_summarizer` | Extracts key points & summaries from `.txt`/`.md` or inline text | No | No |
| `file_organizer` | Categorizes files by extension, previews moves, moves files after approval | Yes | Yes |
| `report_generator` | Creates downloadable Markdown & HTML reports with embedded Plotly charts | Yes | No |
| `calculator` | Evaluates math expressions safely using Python `ast.parse` whitelist | No | No |
| `file_verifier` | Verifies saved `.xlsx`, `.md`, `.html` files (existence, size, SHA-256, `Summary` sheet) | No | No |

---

## 8. Safety Mechanisms

1. **Workspace Restrictions & Path Traversal Protection:** `ensure_within_workspace()` blocks paths outside `TaskPilot-AI`, `.env`, `.git`, `taskpilot.db`, and application source directories.
2. **File Type & Size Validation:** Limits uploads to approved extensions (`.xlsx`, `.csv`, `.txt`, `.md`, `.json`) and `25 MB`.
3. **Human Approval Before Modifications:** Both `excel_updater` and `file_organizer` stage exact previews in `safety_audit` and pause until approved. Rejections leave all files untouched.
4. **Original File Preservation & No Deletion:** Original uploaded workbooks are never overwritten; file deletion is permanently blocked.
5. **Untrusted Document Instruction Protection:** `scan_untrusted_document_text()` scans uploaded text and spreadsheet cells for embedded override/bypass directives, flags warnings, and treats document contents strictly as inert data.
6. **Secret Redaction & No `eval`/Shell:** API keys live only in `.env`/environment variables, are automatically redacted from logs/DB, and zero `eval()`, `exec()`, or unrestricted shell commands are used.

---

## 9. Installation & How to Run

```bash
# 1. Clone the repository
git clone https://github.com/<your-username>/TaskPilot-AI.git
cd TaskPilot-AI

# 2. Create and activate a virtual environment (recommended)
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Optional: Configure Gemini API key (leave blank for Local Deterministic Mode)
copy .env.example .env

# 5. Run the application
streamlit run app.py
```

Open `http://localhost:8501` in your browser.

---

## 10. Demo Screenshots

> Add screenshots captured from your running app (`http://localhost:8501`):

- `docs/screenshots/01_dashboard.png` — Dashboard KPIs, Pending Approvals & Recent Activity
- `docs/screenshots/02_excel_autopilot.png` — 8-Stage Workflow, Excel Worksheet Inventory & Approval Preview
- `docs/screenshots/03_proof_of_value.png` — Before vs. After Automation Value Card & Plotly Charts
- `docs/screenshots/04_memory_and_jobs.png` — Background Jobs, Persistent Agent Memory & Safety Audit Log

---

## 11. Testing Evidence

Executed `python -m pytest -v`:
- **26 passed in 10.14s** across `tests/test_planner.py`, `tests/test_tools.py`, `tests/test_safety.py`, `tests/test_executor_and_db.py`, and `tests/test_autopilot_e2e_and_jobs.py`.
- Verified **all 7 Streamlit sidebar pages** via `streamlit.testing.v1.AppTest` (`ALL_7_PAGES_OK`).
- Verified live Streamlit server HTTP checks (`/_stcore/health` → `200 ok`, `/` → `200`).

---

## 12. Verified Demo Results (Before vs. After)

Running the Track 1 Autopilot prompt on `sample_data/sample_sales.xlsx`:

| Stage | Observed Output |
| --- | --- |
| **Before Automation** | `sample_sales.xlsx` (`21` rows × `8` columns across `2` worksheets: `Sales_Data`, `Product_Catalog`); `3` missing values (`region`: 2, `revenue`: 1); `1` duplicate order (`ORD-1019`); estimated manual effort: **~19.3 min** *(explicit estimate)* |
| **During Automation** | Planned 5 tools (`excel_analyzer` → `excel_updater` → `report_generator` → `file_organizer` → `file_verifier`); paused twice at Human Approval Gates (`apr_5ff2208e1b` workbook update, `apr_da6124ae2b` output organization); verified restart persistence (`WAITING_FOR_APPROVAL 1/5`) |
| **After Automation** | Total Revenue: **\$39,305.00** (Avg: **\$1,965.25**); Top Product: **Laptop Pro 15** (**\$23,200.00**); new workbook saved with preserved `Sales_Data` + `Product_Catalog` + formatted `Summary` tab; `.md` & `.html` reports generated; 3 output files organized (`Data/`, `Documents/`, `Code/`) and verified on disk; actual measured tool execution time: **3.443s** |

---

## 13. Limitations & Future Improvements

### Known Limitations
- Local Deterministic Mode uses rule-based intent extraction; complex free-form queries benefit from enabling Gemini AI Mode.
- Background jobs execute via in-process Python threads backed by SQLite (designed for single-node local/student deployments rather than multi-server worker clusters).
- File Organizer sorts top-level files within the target workspace folder rather than deep recursive trees for safer previews.

### Future Improvements
- Multi-sheet custom formula injection and pivot-summary templates in `excel_updater`.
- Scheduled recurring autopilot runs and email/Slack notification connectors.
- Multi-tenant PostgreSQL backend for cloud SaaS deployments.
