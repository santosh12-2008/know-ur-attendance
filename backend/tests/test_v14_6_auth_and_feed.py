"""V14.6 regression tests: first-time setup rules, immediate-session validity,
Main CR persistence and the live-feed 'marked by' label."""
import os
import pytest
from fastapi.testclient import TestClient
from app.main import app, get_db
from app.database import reset_academic_data, init_db
from app import email_service
from app.security import hash_password

client = TestClient(app)
MAIN_EMAIL = "cr.test@example.com"


@pytest.fixture(autouse=True)
def data():
    with get_db() as conn:
        reset_academic_data(conn)
        conn.execute("DELETE FROM auth_verification_codes")
        sem = conn.execute("INSERT INTO semesters (academic_year,name,start_month,end_month,active_month,is_active,setup_complete) VALUES ('2026-2027','T','2026-07','2026-11','2026-09',1,1)").lastrowid
        sub = conn.execute("INSERT INTO subjects (semester_id,code,name,type,faculty_name) VALUES (?,?,?,?,?)", (sem, 'L1', 'Lab', 'Lab', 'F')).lastrowid
        for i, b in ((3, 'Batch 1'), (4, 'Batch 2'), (5, 'Batch 1')):
            conn.execute("INSERT INTO students (reg_no,name,batch,email,category,admission_no,semester_id) VALUES (?,?,?,?,?,?,?)",
                         (f'325106410{i:03d}', f'Student {i}', b, f's{i}@example.com', 'EAPCET Admission', f'A{i}', sem))
        # make the Main CR "not yet activated" for the setup tests
        conn.execute("UPDATE admin_accounts SET password_changed_at = NULL, email_verified_at = NULL WHERE role = 'cr'")
    yield
    with get_db() as conn:
        conn.execute("UPDATE admin_accounts SET email = ?, password_hash = ?, password_changed_at = CURRENT_TIMESTAMP, email_verified_at = CURRENT_TIMESTAMP WHERE role = 'cr'",
                     (MAIN_EMAIL, hash_password("ActivatedCR!Pass")))


@pytest.fixture
def sent(monkeypatch):
    box = []
    monkeypatch.setattr(email_service, 'send_verification_code_email',
                        lambda email, recipient_name, code, purpose='FIRST_LOGIN': (box.append((email, code)) or True, None))
    return box


def finish_setup(role, identifier, email, sent, pwd):
    start = client.post('/api/auth/first-login/start', json={'role': role, 'identifier': identifier, 'email': email})
    assert start.status_code == 200, start.text
    vid = start.json()['verification_id']
    assert client.post('/api/auth/first-login/verify', json={'verification_id': vid, 'code': sent[-1][1]}).status_code == 200
    done = client.post('/api/auth/first-login/complete', json={'verification_id': vid, 'new_password': pwd})
    assert done.status_code == 200, done.text
    return done.json()


# ---------- 1. student: no email asked, mail only to the stored address ----------
@pytest.mark.parametrize("typed", ["", "random@nowhere.com", "attacker@evil.com"])
def test_student_setup_ignores_typed_email_and_mails_stored_one(sent, typed):
    r = client.post('/api/auth/first-login/start', json={'role': 'student', 'identifier': '325106410003', 'email': typed})
    assert r.status_code == 200, r.text
    assert sent[-1][0] == 's3@example.com'


def test_student_setup_works_without_email_field(sent):
    r = client.post('/api/auth/first-login/start', json={'role': 'student', 'identifier': '325106410003'})
    assert r.status_code == 200
    assert sent[-1][0] == 's3@example.com'


# ---------- 4. CR/LR: only authorised + matching email ----------
def test_main_cr_random_email_blocked_and_nothing_sent(sent):
    for ident in ('revadiyaswanth', MAIN_EMAIL):
        r = client.post('/api/auth/first-login/start', json={'role': 'crlr', 'identifier': ident, 'email': 'random@x.com'})
        assert r.status_code == 403, r.text
    r = client.post('/api/auth/first-login/start', json={'role': 'crlr', 'identifier': 'revadiyaswanth', 'email': ''})
    assert r.status_code == 400
    assert sent == []


def test_main_cr_correct_email_by_username_or_email(sent):
    s = finish_setup('crlr', 'revadiyaswanth', MAIN_EMAIL, sent, 'MyOwnCR!Pass1')
    assert sent[-1][0] == MAIN_EMAIL and s['role'] == 'cr'
    # login by username AND by email both work with the chosen password
    for ident in ('revadiyaswanth', MAIN_EMAIL):
        r = client.post('/api/auth/login', json={'reg_no': ident, 'password': 'MyOwnCR!Pass1', 'role': 'crlr'})
        assert r.status_code == 200 and r.json()['role'] == 'cr'


def test_unassigned_student_cannot_start_crlr_setup(sent):
    r = client.post('/api/auth/first-login/start', json={'role': 'crlr', 'identifier': '325106410003', 'email': 's3@example.com'})
    assert r.status_code == 404
    r = client.post('/api/auth/first-login/start', json={'role': 'crlr', 'identifier': 's3@example.com', 'email': 's3@example.com'})
    assert r.status_code == 404
    assert sent == []


def test_assigned_batch_cr_needs_matching_email(sent):
    with get_db() as conn:
        st = conn.execute("SELECT id, batch FROM students WHERE reg_no='325106410003'").fetchone()
        conn.execute("INSERT INTO cr_lr_assignments (student_id, role, batch, assigned_by, active) VALUES (?, 'batch_cr', ?, 1, 1)", (st['id'], st['batch']))
    bad = client.post('/api/auth/first-login/start', json={'role': 'crlr', 'identifier': '325106410003', 'email': 'random@x.com'})
    assert bad.status_code == 403 and sent == []
    ok = finish_setup('crlr', '325106410003', 's3@example.com', sent, 'BatchCR!Pass77')
    assert ok['role'] == 'batch_cr'


# ---------- 3. session right after setup must work immediately ----------
def test_student_token_after_setup_has_sub_and_dashboard_works(sent):
    s = finish_setup('student', '325106410003', '', sent, 'Stud!Pass1234')
    assert s['reg_no'] == '325106410003'
    h = {'Authorization': f"Bearer {s['token']}"}
    r = client.get('/api/student/dashboard', headers=h)
    assert r.status_code == 200, r.text
    assert client.get('/api/student/recent-sessions', headers=h).status_code == 200
    assert client.get('/api/auth/me', headers=h).json()['sub'] == '325106410003'


def test_setup_session_equals_normal_login_session(sent):
    s = finish_setup('student', '325106410004', '', sent, 'Stud!Pass1234')
    n = client.post('/api/auth/login', json={'reg_no': '325106410004', 'password': 'Stud!Pass1234', 'role': 'student'}).json()
    keys = {'role', 'reg_no', 'name', 'user_id', 'batch', 'email', 'category', 'semester_id'}
    assert {k: s[k] for k in keys} == {k: n[k] for k in keys}


def test_batch_cr_token_after_setup_works_immediately(sent):
    with get_db() as conn:
        st = conn.execute("SELECT id, batch FROM students WHERE reg_no='325106410003'").fetchone()
        conn.execute("INSERT INTO cr_lr_assignments (student_id, role, batch, assigned_by, active) VALUES (?, 'batch_cr', ?, 1, 1)", (st['id'], st['batch']))
    s = finish_setup('crlr', '325106410003', 's3@example.com', sent, 'BatchCR!Pass77')
    h = {'Authorization': f"Bearer {s['token']}"}
    me = client.get('/api/auth/me', headers=h).json()
    assert me['sub'] == '325106410003' and me['assigned_batch'] == 'Batch 1'
    assert client.get('/api/attendance/eligible-students?batch=Batch 1', headers=h).status_code == 200


def test_verification_codes_are_purpose_bound(sent):
    r = client.post('/api/auth/password-reset/start', json={'role': 'student', 'identifier': '325106410005'})
    assert r.status_code == 200
    vid = r.json()['verification_id']
    v = client.post('/api/auth/first-login/verify', json={'verification_id': vid, 'code': sent[-1][1]})
    assert v.status_code == 400


# ---------- Main CR details persist across restarts ----------
def test_main_cr_password_and_identity_survive_restart_without_env_reversion(monkeypatch, sent):
    finish_setup('crlr', 'revadiyaswanth', MAIN_EMAIL, sent, 'MyOwnCR!Pass1')
    init_db(); init_db()            # simulate two restarts
    r = client.post('/api/auth/login', json={'reg_no': 'revadiyaswanth', 'password': 'MyOwnCR!Pass1', 'role': 'crlr'})
    assert r.status_code == 200
    monkeypatch.setenv('BOOTSTRAP_CR_EMAIL', 'new.cr@example.com')
    init_db()
    with get_db() as conn:
        assert conn.execute("SELECT email FROM admin_accounts WHERE role='cr'").fetchone()['email'] == MAIN_EMAIL
    assert client.post('/api/auth/login', json={'reg_no': 'revadiyaswanth', 'password': 'MyOwnCR!Pass1', 'role': 'crlr'}).status_code == 200
    monkeypatch.setenv('BOOTSTRAP_CR_EMAIL', MAIN_EMAIL)
    init_db()


def test_main_cr_created_when_env_added_after_first_run(monkeypatch):
    with get_db() as conn:
        conn.execute("DELETE FROM admin_accounts")
    init_db()
    with get_db() as conn:
        row = conn.execute("SELECT username, email, password_changed_at FROM admin_accounts WHERE role='cr'").fetchone()
    assert row and row['username'] == 'revadiyaswanth' and row['email'] == MAIN_EMAIL and row['password_changed_at'] is None


# ---------- 2. live feed label ----------
def _mark(headers, slot_batch='Batch 1'):
    with get_db() as conn:
        sem = conn.execute("SELECT id FROM semesters WHERE is_active=1").fetchone()['id']
        sub = conn.execute("SELECT id FROM subjects LIMIT 1").fetchone()['id']
    return sem, sub


def test_feed_labels_cr_lr_and_batch_roles_never_unknown():
    with get_db() as conn:
        sub = conn.execute("SELECT id FROM subjects LIMIT 1").fetchone()['id']
        st = conn.execute("SELECT id FROM students WHERE reg_no='325106410004'").fetchone()['id']  # Batch 2
        conn.execute("INSERT INTO cr_lr_assignments (student_id, role, batch, assigned_by, password_hash, password_changed_at, active) VALUES (?, 'batch_lr', 'Batch 2', 1, ?, CURRENT_TIMESTAMP, 1)", (st, hash_password('x12345678')))
        rows = [
            ('2026-09-01', 'Theory', 'All',     'Main CR',   'cr'),        # explicit main CR
            ('2026-09-02', 'Theory', 'All',     'Somebody',  None),        # legacy row, no role
            ('2026-09-03', 'Lab',    'Batch 2', 'Student 4', 'batch_lr'),  # batch LR of Batch 2
            ('2026-09-04', 'Lab',    'Batch 1', 'Student 3', 'batch_cr'),  # batch CR of Batch 1
            ('2026-09-05', 'Lab',    'Batch 3', 'Student 4', None),        # legacy, name matches Batch 2 LR
            ('2026-09-06', 'Theory', 'All',     'Lady',      'main_lr'),
        ]
        for d, t, b, who, role in rows:
            conn.execute("INSERT INTO attendance_sessions (subject_id,date,day_of_week,slot_type,batch,month,marked_by,marked_by_role,is_cancelled) VALUES (?,?,?,?,?,?,?,?,0)",
                         (sub, d, 'Monday', t, b, '2026-09', who, role))
    r = client.post('/api/auth/login', json={'reg_no': 'revadiyaswanth', 'password': 'x', 'role': 'crlr'})
    with get_db() as conn:
        conn.execute("UPDATE admin_accounts SET password_hash=?, password_changed_at=CURRENT_TIMESTAMP WHERE role='cr'", (hash_password('FeedCR!Pass99'),))
    tok = client.post('/api/auth/login', json={'reg_no': 'revadiyaswanth', 'password': 'FeedCR!Pass99', 'role': 'crlr'}).json()['token']
    feed = client.get('/api/student/recent-sessions', headers={'Authorization': f'Bearer {tok}'}).json()
    by_date = {x['date']: x for x in feed}
    assert by_date['2026-09-01']['marked_by_label'] == 'CR'
    assert by_date['2026-09-02']['marked_by_label'] == 'Unverified'
    assert by_date['2026-09-03']['marked_by_label'] == 'B2 LR'
    assert by_date['2026-09-04']['marked_by_label'] == 'B1 CR'
    assert by_date['2026-09-05']['marked_by_label'] == 'Unverified'
    assert by_date['2026-09-06']['marked_by_label'] == 'LR'
    assert all(x['marked_by_role'] != 'unknown' for x in feed)
