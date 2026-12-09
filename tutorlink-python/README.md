# TutorLink: Web-Based Online Tutoring and Learning Platform (Python / Flask)

A complete Python web application implementing every scope item and constraint from the **IT 122/122L SAD Project Proposal (Leyte Normal University)**.

Built with **Python 3**, **Flask 3.1**, **SQLAlchemy**, **openpyxl** (for styled `.xlsx` reports), and **Tailwind CSS**.

---

## Features Implemented (100% Aligned with Proposal)
- **User Account Management & RBAC:** Registration and login for Administrators, Tutors, and Students with Role-Based Access Control. New tutor accounts stay `pending` until approved by an Administrator.
- **Course Management:** Approved tutors can create, edit, and delete their courses. Administrators manage course categories. Students can search and filter courses by **title**, **category**, or **tutor**.
- **Lesson & Material Management:** Tutors upload lessons with files strictly limited to `PDF`, `DOCX`, `PPTX`, `JPG`, and `PNG` (max **10 MB**), plus external video links and external meeting links (Google Meet / Zoom).
- **Enrollment Management:** Students send enrollment requests; tutors approve or reject them. Materials and quizzes remain locked until approved.
- **Quiz & Assessment:** Tutors build **Multiple-Choice** and **True/False** quizzes only (no essay/open-ended questions), with automatic checking, instant scoring, and attempt history.
- **Progress Monitoring & Announcements:** Students track lesson completion percentages and quiz scores; tutors monitor every enrolled student's progress and post course announcements.
- **Administrator Excel (`.xlsx`) Reports:** Multi-sheet styled Excel workbook export (Summary, Users, Courses & Enrollments, Quiz Performance).

---

## Quick Start (Runs in Under 2 Minutes)

### 1. Create and activate a virtual environment
**Windows (PowerShell / CMD):**
```bash
cd tutorlink-python
python -m venv venv
venv\Scripts\activate
```

**macOS / Linux:**
```bash
cd tutorlink-python
python3 -m venv venv
source venv/bin/activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Run the application
```bash
python run.py
```
On first launch, TutorLink automatically creates the SQLite database (`instance/tutorlink.db`) and seeds ready-to-use test accounts and sample course data.

Open your browser to: **http://127.0.0.1:5000**

---

## Default Test Accounts (Password: `password123`)

| Role | Email | Status |
| :--- | :--- | :--- |
| **Administrator** | `admin@tutorlink.test` | Approved |
| **Tutor** | `tutor@tutorlink.test` | Approved |
| **Pending Tutor** | `pendingtutor@tutorlink.test` | Pending Admin Approval |
| **Student** | `student@tutorlink.test` | Approved |

---

## Running Automated Tests
```bash
python -m unittest discover -s tests -v
```
