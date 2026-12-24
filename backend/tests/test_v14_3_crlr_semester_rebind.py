from app.main import app, get_db
from app.database import reset_academic_data
from app.security import hash_password
from fastapi.testclient import TestClient
import pytest

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_data():
    with get_db() as conn:
        reset_academic_data(conn)
        old = conn.execute("INSERT INTO semesters (academic_year,name,start_month,end_month,active_month,is_active,setup_complete) VALUES ('2026-2027','3-1','2026-07','2026-11','2026-09',1,1)").lastrowid
        sid = conn.execute("INSERT INTO students (reg_no,name,batch,email,category,admission_no,semester_id,password,password_changed_at) VALUES (?,?,?,?,?,?,?, ?, CURRENT_TIMESTAMP)", ('325106410001','CR Student','Batch 1','crstudent@example.com','EAPCET Admission','A1',old,hash_password('Student!99'))).lastrowid
        conn.execute("INSERT INTO cr_lr_assignments (student_id,role,batch,assigned_by,active,password_hash,password_changed_at,email_verified_at) VALUES (?, 'batch_cr','Batch 1',1,1,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)", (sid, hash_password('CRPass!99')))
        new = conn.execute("INSERT INTO semesters (academic_year,name,start_month,end_month,active_month,is_active,setup_complete) VALUES ('2026-2027','3-2','2026-12','2027-04','2026-12',0,1)").lastrowid
        conn.execute("INSERT INTO students (reg_no,name,batch,email,category,admission_no,semester_id,password,password_changed_at) VALUES (?,?,?,?,?,?,?, ?, CURRENT_TIMESTAMP)", ('325106410001','CR Student','Batch 1','crstudent@example.com','EAPCET Admission','A1',new,hash_password('Student!99')))
        conn.execute("UPDATE semesters SET is_active = 0 WHERE id = ?", (new,))


def test_activation_rebinds_assignment_to_new_semester_student():
    with get_db() as conn:
        new = conn.execute("SELECT id FROM semesters WHERE name='3-2'").fetchone()['id']
        target_student = conn.execute("SELECT id FROM students WHERE semester_id=? AND reg_no='325106410001'", (new,)).fetchone()['id']
    main = client.post('/api/auth/login', json={'reg_no':'325106410001','password':'x','role':'crlr'})
    assert main.status_code in (401, 404)
    # Use a direct activation payload with a main-CR token created by the existing test fixture setup.
    with get_db() as conn:
        conn.execute("DELETE FROM admin_accounts WHERE username='semtest'")
        conn.execute("INSERT INTO admin_accounts (username,password_hash,name,role,email,password_changed_at) VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)", ('semtest',hash_password('Admin!99'),'Main','cr','semtest@example.com'))
    login = client.post('/api/auth/login', json={'reg_no':'semtest','password':'Admin!99','role':'crlr'})
    assert login.status_code == 200
    new = target_student
    semester_id = client.get('/api/semesters', headers={'Authorization':f"Bearer {login.json()['token']}"}).json()
    target_sem = next(x['id'] for x in semester_id if x['name']=='3-2')
    r = client.put(f'/api/semesters/{target_sem}/activate', headers={'Authorization':f"Bearer {login.json()['token']}"})
    assert r.status_code == 200, r.text
    cr = client.post('/api/auth/login', json={'reg_no':'325106410001','password':'CRPass!99','role':'crlr'})
    assert cr.status_code == 200, cr.text
    assert cr.json()['role'] == 'batch_cr'
    assert cr.json()['semester_id'] == target_sem

def test_login_repairs_stale_assignment_without_manual_reassignment():
    with get_db() as conn:
        # Recreate the stale state directly: active semester has the student row,
        # but the only active CR/LR assignment still points at the old semester row.
        conn.execute("UPDATE semesters SET is_active = 0 WHERE name='3-1'")
        conn.execute("UPDATE semesters SET is_active = 1 WHERE name='3-2'")
        conn.execute("UPDATE cr_lr_assignments SET student_id = (SELECT id FROM students WHERE semester_id=(SELECT id FROM semesters WHERE name='3-1') AND reg_no='325106410001') WHERE active=1")
    r = client.post('/api/auth/login', json={'reg_no':'325106410001','password':'CRPass!99','role':'crlr'})
    assert r.status_code == 200, r.text
    assert r.json()['role'] == 'batch_cr'
    active_sem = client.get('/api/semesters/active').json()
    assert r.json()['semester_id'] == active_sem['id']
