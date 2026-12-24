# KnowUrAttendance — AUCE(A) CSE Attendance Portal

A local-first attendance portal for the Computer Science & Systems Engineering department.

## What is included

- React/Vite frontend source in `frontend/src`
- Frontend source in `frontend/src`; the launcher builds it when `dist` is absent or stale
- FastAPI backend in `backend/app`
- SQLite database created automatically on first run
- Automated daily backups outside the application folder
- Excel attendance export
- Student first-login verification and password reset
- CR/LR role assignment and batch-scoped access
- Attendance modification audit logging
- Student date audit and class statistics
- Docker/Render deployment files

## Important security/configuration note

**Do not ship or commit real credentials.** The previous source archive contained a real `backend/.env`; it has been removed from this finalized source package.

For local SMTP, JWT, and Main CR bootstrap configuration:

1. Copy `backend/.env.example` to `backend/.env`.
2. Fill in the required values.
3. Keep `backend/.env` private.

`BOOTSTRAP_CR_*` values are used only to create/activate the initial Main CR account.
After activation, the database is authoritative, so changing `.env` does not silently
change the CR credentials.

The application now loads `backend/.env` explicitly before database/auth initialization, while existing environment variables always take precedence.

## Sending email

Set `SMTP_EMAIL` (the From address) and `BREVO_API_KEY` to send through Brevo over HTTPS.
The address must be a verified sender in Brevo. Use this on hosts that block SMTP, such as
Railway's Free, Trial and Hobby plans. Without the key, the app sends over SMTP with
`SMTP_APP_PASSWORD`.

## Attendance/email integrity fixes in this build

- **Cumulative email cutoff:** selecting September now calculates cumulative attendance from the semester start through September. October includes October only when the cutoff is October. The selected month is no longer ignored.
- **Only marked attendance counts:** attendance, cumulative reports, statistics, and Excel exports ignore unmarked timetable sessions. A session with no valid `Present`/`Absent` record is not treated as a conducted class.
- **Lateral entry:** records before the student's effective joining date are excluded. The student's own joining date is authoritative when present.
- **Dropped students:** attendance after a student's recorded drop date is excluded from that student's calculations and Excel reports.
- **Cancellation and holidays:** cancelled sessions and holiday dates are excluded from attendance. Holiday marking removes existing attendance records for that date.
- **Excel organization:** exports now include registration number, name, batch, category, joining date, active/dropped status, monthly figures, subject-wise figures, and a true semester-to-selected-month cumulative section. Lab exports remain batch-specific.
- **CR/LR password reset:** password-reset email resolution is tied to the active CR/LR assignment. An LR's OTP is sent to the email stored on that LR's assigned student record, not to the Main CR or another batch role.
- **Email deliverability:** the application sends authenticated SMTP mail from the configured sender, but inbox/spam placement is controlled by the recipient/provider. A Gmail sender can still be placed in spam, especially during bulk sends or with institutional recipient filtering. The application cannot guarantee inbox placement.

## Local Windows startup

Requirements:

- Windows 10/11
- Python 3.10+
- Node.js 20.19+ (or a newer compatible LTS release) when `frontend/dist` must be built
- Chrome/Edge or another modern browser

Double-click:

```text
start_portal.bat
```

The launcher:

1. Checks/install Python dependencies.
2. Builds the frontend when source files are newer than `frontend/dist`.
3. Keeps the live SQLite database in a persistent per-machine data directory rather than overwriting it when the application folder is replaced.
4. Creates a daily database backup and keeps the most recent 30.
5. Starts FastAPI/Uvicorn and opens the portal.

For a manual development setup:

```powershell
python -m pip install -r backend\requirements.txt
cd frontend
npm install
npm run build
cd ..
python launch_portal.py
```

## First-time database setup

A new database receives the standard AUCE(A) CSE academic template (semester, subjects, timetable structure and empty batch placeholders), but **no fake student or attendance records**.

The Main CR account is bootstrapped only when `BOOTSTRAP_CR_*` environment values are supplied. Students are created by the CR setup/import workflow and activate their own accounts through the email verification flow.

## Data integrity rules

- A student's registration number is unique **within a semester**.
- Re-running student setup/import does not create another student row for an existing registration number.
- A completed student first-login setup cannot be repeated; the student must use normal login or password reset.
- Attendance records are unique per `(session, student)`.
- A timetable-linked attendance session is unique per `(slot, date)`.
- Forms allow one response per student per form and replace the student's previous response.
- CR/LR active assignment is protected against duplicate active assignment to the same student.
- Attendance edits are written to the audit log.
- Student date auditing returns only the student's own attendance record; class-wide records are available only to authorized staff.

Some repeated rows are intentional rather than duplicates: attendance audit events, helpdesk requests, and email-dispatch history are event/ledger tables.

## Reported issues fixed in this build

### Student portal: Audit Specific Date

The student portal previously called `/api/attendance/date-audit`, but that endpoint required CR/LR staff authorization. It now accepts authenticated students and scopes the result to:

- classes applicable to the student's batch;
- theory classes marked for `All`;
- the student's own attendance status only;
- active-semester data;
- lateral-entry joining-date rules.

The endpoint no longer exposes the full class roster to students.

### Student portal: Class Statistics

The class statistics endpoint previously required staff authorization even though the student portal displayed the feature. Authenticated students can now retrieve the aggregate statistics used by that view.

### Authentication/configuration

- Database-path resolution is runtime-safe instead of being permanently captured at Python import time.
- JWT secret resolution is runtime-safe and no longer becomes inconsistent if environment configuration is established before/after module import.
- Legacy password-change URLs return a clear 404 rather than falling through to the frontend and producing misleading 405 responses.
- The real source `.env` was removed from the deliverable and replaced by `.env.example`.

### Active-semester identity safety

Student-facing form, recent-session, helpdesk, and date-audit lookups are restricted to the active semester and prefer the authenticated student ID. This prevents an old archived semester with the same registration number from being accidentally selected.

## Testing

Backend regression suite:

```text
91 passed, 1 skipped
```

The suite includes authentication, setup, semester handling, attendance integrity, backup/restore, CR/LR scoping, password reset, and the student date-audit/class-statistics regression tests.

The checked-in `frontend/dist` is retained as the offline startup bundle. A fresh frontend build should be run with:

```powershell
cd frontend
npm install
npm run lint
npm run build
```

The development container used for this audit had incomplete platform-specific optional native npm bindings in its pre-extracted `node_modules`, so the existing dependency directory was not used as a frontend build verification source. The application itself does not ship `node_modules`; the launcher installs dependencies on the target machine.

## Project hygiene

Generated/dependency artifacts are intentionally excluded from the final source package:

- `frontend/node_modules`
- Python `__pycache__` / `.pyc`
- `.pytest_cache`
- local database files and backups
- generated dependency stamp
- real `.env`
- obsolete helper script `wait_and_open.ps1`
- superseded version-by-version change logs

The current source, latest change notes, tests, launcher, deployment files, public assets, and pre-built frontend bundle are retained.
