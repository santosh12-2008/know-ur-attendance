# V15.0 Attendance Integrity & Email Fixes

## Fixed

- Cumulative attendance emails now honor the selected cutoff month.
- Cumulative calculations are semester-to-selected-month, not full-semester regardless of selection.
- Only valid marked attendance records (`Present` / `Absent`) contribute to conducted and attended counts.
- Unmarked timetable sessions are excluded from Excel attendance columns.
- Lateral-entry attendance before each student's effective joining date is excluded.
- Dropped-student attendance after the recorded drop date is excluded.
- Excel reports now include student identity fields: registration number, name, batch, category, joining date, and active/dropped status.
- Excel cumulative columns now represent true semester-to-cutoff totals.
- CR/LR password-reset routing resolves an active assignment's authoritative student email before falling back to the Main CR.
- Added a regression test for Main LR password-reset email routing.
- Removed the live `.env` from the source package and added `backend/.env.example`.
- Supplied `03-10.db` is now the packaged `backend/attendance.db`; supplied JSON backup is retained under `backups/03-10.json`.

## Verification

- Backend regression suite: **93 passed**.
- Direct validation against the supplied database confirmed:
  - September cumulative: 108/114 for the sampled active student.
  - October cumulative: 111/117 for the sampled active student.
  - 42 historical lateral-entry records before individual joining dates are ignored by calculations.
  - 10 post-drop historical records are ignored for dropped students.
- Frontend `dist` was synchronized with the source change and `.source-hash`.
- A fresh Linux Vite build could not be reproduced because the supplied dependency tree lacks the platform-specific Rolldown native binding. The existing built bundle was patched for the corresponding UI text and the launcher hash was updated.

## Email deliverability

Spam placement cannot be guaranteed by application code. Gmail/recipient-provider filtering, sender reputation, authentication, and institutional mail policies can still place a legitimate message in spam. The application uses authenticated SMTP from the configured sender.
