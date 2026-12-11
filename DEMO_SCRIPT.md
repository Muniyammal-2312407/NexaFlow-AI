# 🎬 NexaFlow AI (Track 1: Autopilot) — 3-Minute Live Demo Script

**Setup (before recording):**
1. Run `streamlit run app.py` and open `http://localhost:8501`.
2. Start on the **Chat** workspace (`New Chat` welcome screen).

---

## [0:00 – 0:30] Introduction & Branded Chat Workspace
- **On Screen:** Show **NexaFlow AI** logo, tagline (*"From Intent to Action."*), welcome heading **"What can I help you get done?"**, 4 suggestion cards, and the execution mode pill (**Local Deterministic Mode** or **Gemini AI Mode**).
- **Say:**
  > "Hi! This is **NexaFlow AI** — *From Intent to Action* — built for **Track 1 – Autopilot** of the Vlinder *Beyond the Chat Box* hackathon. Unlike normal chatbots that only generate text, NexaFlow AI executes real multi-step workflows safely using structured tools, human approvals, and SQLite persistence."

## [0:30 – 1:10] Multi-Turn Clarification & Context Combining
- **Action:** Type `"Analyze my sales Excel."` and send.
- **On Screen:** Agent asks you to upload your workbook (or reply `"use sample"`). Upload `sample_sales.xlsx` (or click **Workspace Options → `sample_sales.xlsx`**), then start a **New Chat** and click **📊 Analyze Excel** to run the full Autopilot workflow.
- **Say:**
  > "When a file is missing, NexaFlow asks clarifying questions instead of guessing. Now let's run the full Excel Autopilot pipeline."

## [1:10 – 2:20] Collapsible Agent Activity & Two-Stage Human Approval
- **On Screen:** Expand the **Agent Activity** bar briefly to show stage statuses, tool names, and elapsed time. Show the inline **Approval Card** for `excel_updater` (original sheets preserved + `Summary` sheet preview) and click **Approve**.
- **On Screen:** Agent writes the updated `.xlsx` workbook, generates `.md` and `.html` reports with Plotly charts, and pauses at the **File Organizer Approval Card**. Click **Approve**.
- **On Screen:** **Task Completed** card renders with `$39,305.00` total revenue, top product `Laptop Pro 15`, 3 missing values, 1 duplicate row, interactive Plotly charts, and downloadable `.xlsx`, `.md`, and `.html` files.

## [2:20 – 3:00] Operations Dashboard, History & Safety Center
- **Action:** Click **📊 Dashboard** to show real SQLite KPIs (Total Tasks, Completed, Failed, Pending Approvals, Success Rate, Est. Time Saved), Tasks Executed Over Time, Tool Usage Distribution, Activity Feed, and Recent Generated Files. Briefly open **📜 Activity History** and **🛡️ Safety Center**.
- **Say:**
  > "Every metric on this dashboard comes directly from SQLite—nothing is simulated. Approvals, conversations, background jobs, and user memory all persist across restarts. Thank you!"
