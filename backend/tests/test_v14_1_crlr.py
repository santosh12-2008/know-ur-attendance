from fastapi.testclient import TestClient
import pytest
from app.main import app, get_db
from app.database import reset_academic_data
from app import email_service
from app.security import hash_password

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_role_test_data():
    with get_db() as conn:
        reset_academic_data(conn)
        sem = conn.execute("INSERT INTO semesters (academic_year,name,start_month,end_month,active_month,is_active,setup_complete) VALUES ('2026-2027','Role Test','2026-07','2026-11','2026-09',1,1)").lastrowid
        theory = conn.execute("INSERT INTO subjects (semester_id,code,name,type,faculty_name) VALUES (?,?,?,?,?)", (sem,'T1','Theory Test','Theory','Faculty')).lastrowid
        lab = conn.execute("INSERT INTO subjects (semester_id,code,name,type,faculty_name) VALUES (?,?,?,?,?)", (sem,'L1','Lab Test','Lab','Faculty')).lastrowid
        conn.execute("INSERT INTO timetable_slots (semester_id,day_of_week,start_time,end_time,subject_id,slot_type,batch) VALUES (?,?,?,?,?,?,?)", (sem,'Saturday','09:00 AM','09:50 AM',theory,'Theory','All'))
        conn.execute("INSERT INTO timetable_slots (semester_id,day_of_week,start_time,end_time,subject_id,slot_type,batch) VALUES (?,?,?,?,?,?,?)", (sem,'Saturday','01:30 PM','04:00 PM',lab,'Lab','Batch 1'))
        for i in range(3,6):
            reg=f'325106410{i:03d}'
            conn.execute("INSERT INTO students (reg_no,name,batch,email,category,admission_no,semester_id) VALUES (?,?,?,?,?,?,?)", (reg,f'Student {i}','Batch 1',f's{i}@example.com','EAPCET Admission',f'A{i}',sem))


def main_cr_headers():
    r = client.post('/api/auth/login', json={'reg_no': 'revadiyaswanth', 'password': 'ActivatedCR!Pass', 'role': 'crlr'})
    assert r.status_code == 200, r.text
    return {'Authorization': f"Bearer {r.json()['token']}"}


def test_combined_crlr_first_login_binds_batch_role_to_student_email(monkeypatch):
    sent = []
    monkeypatch.setattr(email_service, 'send_verification_code_email', lambda email, recipient_name, code, purpose='FIRST_LOGIN': (sent.append((email, code, purpose)) or True, None))
    with get_db() as conn:
        student = conn.execute("SELECT * FROM students WHERE reg_no = '325106410003'").fetchone()
        conn.execute("UPDATE students SET email = 'batchcr@example.com' WHERE id = ?", (student['id'],))
        conn.execute("INSERT INTO cr_lr_assignments (student_id, role, batch, assigned_by, active) VALUES (?, 'batch_cr', ?, 1, 1)", (student['id'], student['batch']))
    wrong = client.post('/api/auth/first-login/start', json={'role': 'crlr', 'identifier': '325106410003', 'email': 'wrong@example.com'})
    assert wrong.status_code == 403
    assert not sent
    start = client.post('/api/auth/first-login/start', json={'role': 'crlr', 'identifier': '325106410003', 'email': 'batchcr@example.com'})
    assert start.status_code == 200
    vid = start.json()['verification_id']
    assert sent[-1][0] == 'batchcr@example.com'
    verify = client.post('/api/auth/first-login/verify', json={'verification_id': vid, 'code': sent[-1][1]})
    assert verify.status_code == 200
    complete = client.post('/api/auth/first-login/complete', json={'verification_id': vid, 'new_password': 'BatchCR!New99'})
    assert complete.status_code == 200
    assert complete.json()['role'] == 'batch_cr'
    assert complete.json()['assigned_batch'] == student['batch']
    login = client.post('/api/auth/login', json={'reg_no': '325106410003', 'password': 'BatchCR!New99', 'role': 'crlr'})
    assert login.status_code == 200
    assert login.json()['role'] == 'batch_cr'
    assert login.json()['assigned_batch'] == student['batch']


def test_batch_cr_cannot_use_theory_or_other_batch():
    with get_db() as conn:
        student = conn.execute("SELECT * FROM students WHERE reg_no = '325106410004'").fetchone()
        conn.execute("UPDATE students SET email = 'batchcr2@example.com' WHERE id = ?", (student['id'],))
        conn.execute("INSERT INTO cr_lr_assignments (student_id, role, batch, assigned_by, password_hash, password_changed_at, email_verified_at, active) VALUES (?, 'batch_cr', ?, 1, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1)", (student['id'], student['batch'], hash_password('BatchCR2!Pass')))
    r = client.post('/api/auth/login', json={'reg_no': '325106410004', 'password': 'BatchCR2!Pass', 'role': 'crlr'})
    assert r.status_code == 200
    h = {'Authorization': f"Bearer {r.json()['token']}"}
    # Theory is forbidden even if the request is otherwise structurally valid.
    theory = client.post('/api/attendance/mark', headers=h, json={
        'date': '2026-09-12', 'day_of_week': 'Saturday', 'subject_id': 1,
        'slot_id': 1, 'slot_type': 'Theory', 'batch': 'All', 'month': '2026-09', 'absent_student_ids': []
    })
    assert theory.status_code == 403
    # A different lab batch is also forbidden.
    other = client.post('/api/attendance/mark', headers=h, json={
        'date': '2026-09-12', 'day_of_week': 'Saturday', 'subject_id': 2,
        'slot_id': 2, 'slot_type': 'Lab', 'batch': 'Batch 2', 'month': '2026-09', 'absent_student_ids': []
    })
    assert other.status_code == 403


def test_batch_audit_is_scoped_and_initial_mark_records_actor():
    with get_db() as conn:
        student = conn.execute("SELECT * FROM students WHERE reg_no = '325106410005'").fetchone()
        conn.execute("UPDATE students SET email = 'batchlr@example.com' WHERE id = ?", (student['id'],))
        conn.execute("INSERT INTO cr_lr_assignments (student_id, role, batch, assigned_by, password_hash, password_changed_at, email_verified_at, active) VALUES (?, 'batch_lr', ?, 1, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1)", (student['id'], student['batch'], hash_password('BatchLR!Pass')))
    r = client.post('/api/auth/login', json={'reg_no': '325106410005', 'password': 'BatchLR!Pass', 'role': 'crlr'})
    assert r.status_code == 200
    h = {'Authorization': f"Bearer {r.json()['token']}"}
    mark = client.post('/api/attendance/mark', headers=h, json={
        'date': '2026-09-12', 'day_of_week': 'Saturday', 'subject_id': 2,
        'slot_id': 2, 'slot_type': 'Lab', 'batch': 'Batch 1', 'month': '2026-09', 'absent_student_ids': []
    })
    assert mark.status_code == 200, mark.text
    logs = client.get('/api/attendance/audit-logs', headers=h)
    assert logs.status_code == 200
    assert logs.json()
    assert all((x.get('student_reg_no') or '').startswith('325106410') for x in logs.json())
    fresh = [x for x in logs.json() if x.get('session_id') == mark.json()['session_id']]
    assert fresh
    assert all(x.get('changed_by') == 'Student 5' for x in fresh)
    assert all(x.get('changed_by_role') == 'batch_lr' for x in fresh)
