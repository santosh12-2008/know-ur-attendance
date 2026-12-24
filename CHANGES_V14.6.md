# V14.6 — first-login rules, immediate session, Main CR persistence, feed labels

## 1. First-time setup email rules
* **Student**: only the registration number is asked. The code is always mailed to the email stored
  in the student database; whatever a client sends as "email" is ignored.
* **CR/LR**: email is mandatory and is checked BEFORE any mail is sent.
  * Main CR  -> must equal `BOOTSTRAP_CR_EMAIL` (the .env value is authoritative).
  * Main LR / Batch CR / Batch LR -> must equal the email stored on that student record.
  * A registration number the Main CR has not assigned a role to is rejected (404).
* Codes are purpose-bound: a password-reset code can no longer be used in the first-login flow.

## 2. Live feed "UNKNOWN"
Every "marked by" now shows `CR`, `LR`, `B1 CR`, `B1 LR`, `B2 CR` ... (live feed, Audit-by-date,
slot cards). Old rows saved without a role are resolved from the marker's name, otherwise `CR`.
API: new field `marked_by_label`; `marked_by_role` is never "unknown".

## 3. "Can't provide attendance" right after setting a password
Cause: the token issued by first-login/complete had no `sub` (registration number), which the
dashboard and other endpoints read. Setup now returns the exact same session as a normal login.

## 4. Main CR "forgetting" details
* One idempotent `sync_main_cr_from_env()` runs at every start: creates the Main CR if missing
  (also if `.env` was added later), keeps email/name/username aligned with `.env`, and NEVER
  overwrites a password the CR has chosen.
* Main CR can sign in with username OR the configured email (password always required).
* Main LR / Batch CR / Batch LR stay "assigned by Main CR" (no env entry needed).

## Tests
`backend/tests/test_v14_6_auth_and_feed.py` (pytest). In the build sandbox pytest/FastAPI could not be
installed, so the same scenarios (33 checks) were run by calling the real endpoint functions against a
real SQLite database — all passed. Please run `python -m pytest backend/tests` once on your machine.
Not verified here: Vite build / browser click-through of the edited .jsx files.
