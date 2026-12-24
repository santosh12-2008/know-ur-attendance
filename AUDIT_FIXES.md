# KnowUrAttendance full workflow audit

## Verified/fixed in this build

### CR/LR management
- Removed the non-working student search box from CR/LR management. Student selection is now a single roster selector.
- Main LR has no batch-assignment field. Main LR scope is explicitly `All`.
- Batch CR/Batch LR still require Batch 1, Batch 2 or Batch 3 and the backend verifies that the selected batch matches the student's current batch.
- CR/LR assignments remain unique per student and are rebound to the matching active-semester student row.

### Student date auditor
- Student audit requests carry authentication.
- Audit is restricted to the active semester and to the authenticated student's own record.
- Renderer is defensive against missing/null names, registration numbers, role labels, subjects, batches and attendance statuses so malformed historical data cannot blank the entire page.

### Semester management
- Semester list requests are authenticated.
- Only Main CR can create or delete semesters from the CR dashboard.
- Semester deletion requires the exact `DELETE SEMESTER` confirmation.
- The UI presents an explicit choice between `Backup & Delete` and `Delete Without Backup`.
- A backup failure aborts deletion.
- Deleting a semester also removes orphaned attendance-audit rows, student verification rows and email-dispatch ledger rows that are not protected by semester foreign keys.
- Active-semester deletion switches another semester active before removal.

### Excel export
- Excel options and export requests use authentication.
- Export reads the same attendance session/record truth used by the portal.
- Cancelled sessions are excluded.
- Batch lab exports are restricted to the assigned batch for batch CR/LR.
- Percentages are stored as numeric Excel percentages, not text.
- Duplicate timed attendance sessions are collapsed consistently for export.

### Email
- SMTP configuration is loaded from project-root `.env` or `backend/.env`, with `backend/.env` taking precedence locally.
- SMTP settings are reloaded when the Email Centre checks/sends, so configuration is not frozen at module import time.
- Gmail App Password whitespace is normalized.
- Batch email sending reuses one TLS connection instead of opening a new connection per student.
- Failed sends are logged and can be retried; successful sends are protected by the dispatch ledger unless a manual force-resend is explicitly requested.

### Environment / launcher
- `launch_portal.py` loads local environment variables before backend startup.
- Launcher diagnostics report whether Main CR bootstrap credentials and SMTP credentials are detected.
- Persistent database and JWT secret paths are kept outside the extracted application folder.

## Regression validation
- Backend test suite: **70 passed**.
- Python source compilation: passed.
- Added regression coverage for semester deletion cleanup and unauthenticated Excel export.

## Frontend build note
The source changes are included in `frontend/src`. The supplied environment used for this audit did not have the frontend npm dependency tree available and timed out while attempting `npm ci`, so a fresh Vite bundle could not be produced inside this environment. `launch_portal.py` is configured to rebuild the frontend automatically when Node/npm is available and the source is newer than `frontend/dist`.
