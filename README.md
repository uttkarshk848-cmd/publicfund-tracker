# PublicFund — Government Fund Tracking & Civic Accountability System

A Flask + SQLite web application designed to track public infrastructure budgets, detect spending-vs-progress anomalies, log auditable financial updates, and let citizens submit photo evidence reports.

## Key Features
- **Smart Financial Anomaly Detection:** Automatically compares financial expenditure percentage against physical work completion percentage:
  - **Normal (`< 15 pts` gap):** Project is on track or completed.
  - **Warning (`15–30 pts` gap):** Flagged for closer monitoring.
  - **High Priority (`> 30 pts` gap):** Flagged for immediate human verification.
- **Role-Based Access Control (RBAC):**
  - **Public / Citizen:** View dashboards, inspect project audit logs, and submit complaints with photo evidence.
  - **Official:** Add new projects and record financial/physical progress updates.
  - **Admin:** All official privileges plus moderating and updating citizen complaint statuses (`Submitted`, `Under Review`, `Resolved`).
- **Immutable Audit Trail:** Every project creation and progress update is recorded in `project_updates` with user attribution, amounts, notes, and timestamps.
- **Citizen Evidence Uploads:** Uploaded images are validated, safely stored in `static/uploads/`, and displayed as clickable evidence thumbnails.
- **Interactive Analytics:** Real-time KPI cards, fund distribution doughnut chart, department comparison bar chart, and live search/alert filtering.

## Tech Stack
- **Backend:** Python, Flask, SQLite (`sqlite3`), Werkzeug Security
- **Frontend:** HTML5, CSS3, Jinja2, Chart.js, Vanilla JavaScript

## Getting Started

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt