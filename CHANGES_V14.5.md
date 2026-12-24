# V14.5 — verified fixes

## Bugs found and fixed (each verified by running code, not by reading notes)
1. **Student "Audit Specific Date" blank white page** — `StudentDashboard.jsx` called
   `getLocalDateISO()` without importing it → ReferenceError → whole React tree unmounted.
   Import added. A static scan of all 30 frontend files now reports 0 undefined names.
2. **Old code still running after an update** — `launch_portal.py` reused any server already on
   port 8000 and just opened Chrome. It now compares a backend fingerprint
   (`/api/build-info`) with the code on disk and restarts a stale server automatically.
   Startup prints `[build] backend … | frontend …`; the same ID is shown in the portal footer.
   `index.html` is now served with `no-store`, so browsers cannot reuse a stale copy.
3. **Excel ≠ portal for duplicate sessions** — Excel kept only the last duplicate session and
   dropped the other's records (a Present could become Absent). Duplicates are now merged with
   "Present wins", identical to the portal. Regression test added.
4. **Exactly 75.00 % shown as "Attendance Shortage — need 0 classes"** — colour/distribution/banners
   treated 75.0 as red while the eligibility maths and emails treated it as OK. 75.0 is now
   consistently "meets the minimum".
5. **Email batches lost messages when Gmail dropped the connection** — the session died after one
   disconnect and every remaining student failed. It now reconnects and retries. Port 465
   (implicit TLS) is also supported. Verified against a real local SMTP server that drops the
   connection every 2 messages (7/7 delivered).
6. **Blank-page safety net** — a new ErrorBoundary shows a readable error + Reload button
   instead of a white page if any component ever crashes.

## Already correct in the source (symptoms came from an old bundle/server)
- CR/LR management has no search box; Main LR has no batch field (scope "All").
- Semester delete asks "Backup & Delete" / "Delete Without Backup" and requires typing
  DELETE SEMESTER. Delete SQL verified on a populated semester (full cascade, 0 orphans).
  Note: the final remaining semester can never be deleted (by design).

## Not verified in this environment
- No Vite build and no browser click-through were possible (no network for npm). The launcher
  rebuilds the frontend on first start; check the footer "build" ID afterwards.

## Tests
`python -m unittest tests.test_percentage_format tests.test_excel_matches_portal tests.test_threshold_boundary`
