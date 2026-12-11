# 🎬 TaskPilot AI (Track 1: Autopilot) — 3-Minute Demo Script

**Goal:** Show TaskPilot AI automating a complete real-world Excel processing, reporting, and file organization workflow end-to-end with human-in-the-loop safety gates.

**Pre-Demo Check (30 seconds before recording):**
1. Start the app: `streamlit run app.py` and open `http://localhost:8501`.
2. Ensure `sample_data/sample_sales.xlsx` is ready (automatically seeded on boot).
3. Start on the **Dashboard** page.

---

## [0:00 – 0:30] Introduction & Track 1 Autopilot Problem
- **Screen:** **Dashboard** (`Welcome to TaskPilot AI — Track 1: Autopilot`, KPI cards, Mode badge).
- **Say:**
  > "Hi! I built **TaskPilot AI** for **Track 1 – Autopilot** of the Vlinder *Beyond the Chat Box* hackathon. Most chatbots only generate text advice. TaskPilot AI automates a real, tedious multi-step workflow from start to finish: analyzing multi-sheet Excel workbooks, catching missing and duplicate data, updating the workbook with a formatted Summary sheet, generating reports, organizing output files, and verifying every artifact on disk—all under strict human approval gates."

## [0:30 – 1:30] Part 1 of Live Workflow — Excel Analysis & Approval Preview
- **Screen:** Click **AI Agent** in the sidebar.
- **Action:** Click **"📊 Excel Autopilot (Full)"** preset (which loads the full Excel prompt) and click **🚀 Execute Task**.
- **Say:**
  > "Notice the **Local Deterministic Mode** badge—everything runs locally with real Pandas, OpenPyXL, and Plotly code, and if a Gemini API key is configured in `.env`, it seamlessly upgrades to Gemini AI planning.
  > TaskPilot AI builds a 5-step plan: `excel_analyzer` → `excel_updater` → `report_generator` → `file_organizer` → `file_verifier`.
  > Step 1 inspected both worksheets in `sample_sales.xlsx` (`Sales_Data` and `Product_Catalog`), found **21 rows**, **3 missing values**, **1 duplicate record**, calculated **$39,305.00** in total revenue, and identified **Laptop Pro 15** as the top-selling product.
  > Now Step 2 (`excel_updater`) has paused at `AWAITING_APPROVAL`—showing the exact preview of the `Summary` worksheet while guaranteeing the original uploaded Excel file is never overwritten."

## [1:30 – 2:20] Part 2 — Human Approval, Resume, Reports & Output Organization
- **Action:** Click **✅ Approve & Execute** on the workbook update approval card.
- **Say:**
  > "Once I approve, TaskPilot AI writes the new workbook preserving `Sales_Data` and `Product_Catalog` plus the formatted `Summary` tab, automatically generates Markdown and HTML reports with Plotly charts, and pauses once more before moving those output files into category folders (`Data/`, `Documents/`, `Code/`)."
- **Action:** Click **✅ Approve & Execute** on the File Organizer approval card.
- **Say:**
  > "After approving output organization, `file_verifier` validates all 3 files on disk with SHA-256 and `openpyxl` checks. Look at the **Before vs. After Automation** card: an estimated ~19.3 minutes of manual auditing, formatting, and sorting completed in just a few seconds of tool execution—with downloadable `.xlsx`, `.md`, and `.html` files right below."

## [2:20 – 3:00] Background Jobs, Persistent Memory & Safety Center
- **Action:** Briefly open **Execution History** (show `Background Jobs` + `Persistent Agent Memory` tabs) and **Safety Center** (show `Safety Audit Log`).
- **Say:**
  > "Everything is backed by SQLite: persistent job checkpoints survive restarts without repeating completed file operations, user-scoped memory remembers preferences and tool frequencies without storing secrets, and every approval or rejection is permanently audited. Thank you!"
