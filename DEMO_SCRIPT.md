# 🎬 TaskPilot AI (Track 1: Autopilot) — 3-Minute Live Demo Script

**Setup (before recording):**
1. Run `streamlit run app.py` and open `http://localhost:8501`.
2. You land directly on the **AI Agent** chat workspace (`New Chat` empty welcome state).

---

## [0:00 – 0:30] Introduction & Conversational Agent Workspace
- **On Screen:** Show the clean ChatGPT-style **AI Agent** workspace, left sidebar (`New Chat`, recent SQLite conversations, search, 7 pages), **Live Agent Activity** panel on the right, and the honest Mode badge (**Local Deterministic Mode** or **Gemini AI Mode**).
- **Say:**
  > "Hi! This is **TaskPilot AI**, built for **Track 1 – Autopilot** of the Vlinder *Beyond the Chat Box* hackathon. Unlike normal chatbots that only output text, TaskPilot AI is a conversational autonomous agent: you talk to it naturally, upload Excel workbooks, watch every execution stage live, approve real file modifications, and download verified deliverables."

## [0:30 – 1:10] Natural Multi-Turn Clarification & Context Combining
- **Action:** Type `"Analyze my sales Excel."` and press Enter.
- **On Screen:** Agent asks you to upload your workbook (or reply `"use sample"`).
- **Action:** Click the paperclip in the bottom composer (or **Quick Sample Attachments → `sample_sales.xlsx`**) and upload `sample_sales.xlsx`.
- **Say:**
  > "Notice it doesn't blindly guess—when a file is missing, it asks for it. Once uploaded, it inspects both worksheets (`Sales_Data` and `Product_Catalog`) read-only and summarizes what it can do."
- **Action:** Or start a **New Chat** and click **"📊 Analyze an Excel spreadsheet."** to run the full Track 1 Autopilot workflow end-to-end.

## [1:10 – 2:25] Full Excel Autopilot Execution & Human Approval Gates
- **On Screen:** Left chat shows the 5-step execution running; Right **Live Agent Activity** panel updates through `Understanding request`, `Planning task`, `Selecting tools`, `Checking permissions`, `Executing tools`, and pauses at `Waiting for approval`.
- **Action:** Show the inline **Approval Card** for `excel_updater` (source `sample_sales.xlsx`, destination `sample_sales_updated_<task_id>.xlsx`, preview of `Summary` worksheet, original sheets preserved). Click **✅ Approve & Execute**.
- **On Screen:** Agent writes the updated workbook, generates Markdown & HTML reports with Plotly charts, and pauses once more at the **File Organizer Approval Card** before moving the 3 generated deliverables into `Data/`, `Documents/`, and `Code/`.
- **Action:** Click **✅ Approve & Execute**.
- **On Screen:** Polished **Autopilot Execution Completed** card appears with verified `$39,305.00` total revenue, top product `Laptop Pro 15`, 3 missing values, 1 duplicate row, Before-vs-After value comparison (`~19.3 min` estimated manual effort vs a few seconds actual runtime), interactive Plotly charts, and **Download** buttons for `.xlsx`, `.md`, and `.html`.

## [2:25 – 3:00] Follow-Up Q&A, Persistence & Safety Center
- **Action:** Ask a follow-up question in chat: `"What was the top-selling product?"` (Agent answers directly from real tool output). Briefly click **Execution History** (Conversations, Background Jobs, Agent Memory) and **Safety Center**.
- **Say:**
  > "Every conversation, background job checkpoint, approval decision, and user-scoped memory record persists in SQLite across restarts—making TaskPilot AI reliable, auditable, and ready for real-world automation. Thank you!"
