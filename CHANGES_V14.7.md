# KnowUrAttendance V14.7

## Reliability and attribution hardening

- Attendance actor identity is derived only from the authenticated server-side token.
- Every newly marked attendance session stores `marked_by`, `marked_by_user_id`, and `marked_by_role`.
- Re-marking, cancellation, uncancellation, custom-day sessions, extra classes, and session deletion now preserve the authenticated actor identity.
- Attendance modification audit events persist the actor name, role, and user ID.
- Audit UI displays the stored actor-role badge.
- Missing legacy actor metadata is displayed as `Unverified`; it is never guessed as Main CR.
- Recent feed/date audit use `Last marked by` wording to distinguish the current session actor from historical edits.
- Main CR bootstrap environment values are now bootstrap-only after activation. Restarting the app cannot silently revert database-managed CR identity changes.
- Local launcher loads `.env` before resolving `PORTAL_HOST`/`PORTAL_PORT`.
- Local launcher now defaults to `127.0.0.1`; LAN access requires explicit `PORTAL_HOST=0.0.0.0`.
- JWT local configuration no longer warns about a nonexistent hard-coded default. A persistent per-machine key is generated when `JWT_SECRET_KEY` is omitted.
- Removed numeric admission-category labels such as `EAPCET Admission (001-062)`.
- Updated local-development documentation and regression expectations.

## Verification

- Backend regression suite: **91 passed, 1 skipped**.
- Frontend source was reviewed for the attribution/category changes. A production Vite build could not be completed in the isolated build environment because npm dependency installation timed out; the launcher will rebuild `frontend/dist` automatically on a normal development machine with Node/npm access.
