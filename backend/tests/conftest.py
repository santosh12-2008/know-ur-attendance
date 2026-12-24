import os
import pytest
from pathlib import Path

# Ensure tests use an isolated test database
TEST_DB_PATH = Path(__file__).resolve().parent.parent / "test_attendance.db"
os.environ["ATTENDANCE_DB_PATH"] = str(TEST_DB_PATH)
os.environ["BOOTSTRAP_CR_USERNAME"] = "revadiyaswanth"
os.environ["BOOTSTRAP_CR_PASSWORD"] = "BootstrapOnly!Pass9"
os.environ["BOOTSTRAP_CR_NAME"] = "Revadi Yaswanth (CR)"
os.environ["BOOTSTRAP_CR_EMAIL"] = "cr.test@example.com"

# Start every test session from a clean isolated database before module-level logins run.
if TEST_DB_PATH.exists():
    try:
        TEST_DB_PATH.unlink()
    except Exception:
        pass

from app.database import init_db

# Module-level tests perform their staff login during collection, so initialize the
# isolated database before test modules are imported as well as in the session fixture.
init_db()
# Existing API tests are legacy functional tests, not first-login tests. Mark their
# fixture CR account as already initialized so those tests exercise application features
# rather than the new first-login onboarding flow. Dedicated auth tests cover onboarding.
from app.database import get_db
from app.security import hash_password
with get_db() as _conn:
    _conn.execute("UPDATE admin_accounts SET email = ?, password_hash = ?, password_changed_at = CURRENT_TIMESTAMP, email_verified_at = CURRENT_TIMESTAMP WHERE username = ? AND role = 'cr'", ("cr.test@example.com", hash_password("ActivatedCR!Pass"), "revadiyaswanth"))

@pytest.fixture(scope="session", autouse=True)
def initialize_test_db():
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except Exception:
            pass
    init_db()
    with get_db() as _conn:
        _conn.execute("UPDATE admin_accounts SET email = ?, password_hash = ?, password_changed_at = CURRENT_TIMESTAMP, email_verified_at = CURRENT_TIMESTAMP WHERE username = ? AND role = 'cr'", ("cr.test@example.com", hash_password("ActivatedCR!Pass"), "revadiyaswanth"))
        for _reg in ["325106410001", "325106410028"]:
            _conn.execute("UPDATE students SET password = ?, password_changed_at = CURRENT_TIMESTAMP, email_verified_at = CURRENT_TIMESTAMP WHERE reg_no = ?", (hash_password(f"{_reg}@CSE"), _reg))
    yield
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except Exception:
            pass
