# KnowUrAttendance V14.2

## Password security and recovery
- All password changes now require a one-time verification code sent to the authoritative email stored for the account.
- Students reset passwords only through the email stored in their active student record.
- Main CR resets only through the configured Main CR email.
- Main LR / Batch CR / Batch LR reset only through the email stored on their assigned student record.
- The client cannot choose the destination email for password reset.
- Verification codes are hashed, expire after the verification window, are rate-limited, and are single-use.
- Legacy current-password change endpoints and CR-approval password reset endpoints were removed.
- Legacy plaintext password-reset values are sanitized during startup so old V13/V14 values do not survive into future backups.
- Login now contains a Forgot Password flow using email verification.
- Authenticated Student and CR/LR password-change UI now uses the same OTP-only flow.

## Audit and access-scope fixes
- Batch CR/LR date audit is restricted to their assigned batch and Lab sessions.
- Attendance session attribution continues to record the marking person's name, user ID, and role.
- Initial attendance marking creates audit rows with actor attribution, not only later edits.
- Recent attendance feed exposes the marking actor and role.

## Verification
- 64 tests passed, 1 intentionally skipped.
- 12 backend Python files compile/parse successfully.
- 28 frontend JSX files parse successfully with the TypeScript JSX parser.
- 28 frontend JSX files transpile successfully with TypeScript syntax checking.
- All relative frontend imports resolve to existing files.
- Vite production build could not be executed in the audit container because its local `node_modules` lacks the Vite binary after the environment's `npm ci` download timed out. No claim of a successful Vite build is made.
