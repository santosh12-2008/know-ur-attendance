from app.main import app, get_db
from app.database import reset_academic_data
from app import email_service
from app.security import hash_password
from fastapi.testclient import TestClient
import pytest

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_data():
    with get_db() as conn:
        reset_academic_data(conn)
        sem = conn.execute("INSERT INTO semesters (academic_year,name,start_month,end_month,active_month,is_active,setup_complete) VALUES ('2026-2027','Reset Test','2026-07','2026-11','2026-09',1,1)").lastrowid
        sid = conn.execute("INSERT INTO students (reg_no,name,batch,email,category,admission_no,semester_id,password,password_changed_at) VALUES (?,?,?,?,?,?,?, ?, CURRENT_TIMESTAMP)", ('325106410001','Reset Student','Batch 1','student-reset@example.com','EAPCET Admission','A1',sem,hash_password('Old!Pass99'))).lastrowid
        conn.execute("INSERT INTO cr_lr_assignments (student_id,role,batch,assigned_by,active,password_hash,password_changed_at,email_verified_at) VALUES (?, 'batch_cr','Batch 1',1,1,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)", (sid, hash_password('OldCR!Pass99')))
        conn.execute("DELETE FROM admin_accounts WHERE username = 'maincrtest'")
        conn.execute("INSERT INTO admin_accounts (username,password_hash,name,role,email,password_changed_at) VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)", ('maincrtest',hash_password('OldAdmin!Pass99'),'Main CR Test','cr','maincr-reset@example.com'))


def _mock_sender(monkeypatch):
    sent=[]
    monkeypatch.setattr(email_service, 'send_verification_code_email', lambda email, recipient_name, code, purpose='FIRST_LOGIN': (sent.append((email,code,purpose)) or True, None))
    return sent


def _reset(role, identifier, new_password, sent, monkeypatch):
    start = client.post('/api/auth/password-reset/start', json={'role':role,'identifier':identifier})
    assert start.status_code == 200, start.text
    vid = start.json()['verification_id']
    assert sent[-1][2] == 'PASSWORD_RESET'
    verify = client.post('/api/auth/password-reset/verify', json={'verification_id':vid,'code':sent[-1][1]})
    assert verify.status_code == 200, verify.text
    complete = client.post('/api/auth/password-reset/complete', json={'verification_id':vid,'new_password':new_password})
    assert complete.status_code == 200, complete.text


def test_student_forgot_password_uses_database_email_only(monkeypatch):
    sent=_mock_sender(monkeypatch)
    _reset('student','325106410001','NewStudent!99',sent,monkeypatch)
    assert sent[-1][0] == 'student-reset@example.com'
    login=client.post('/api/auth/login',json={'reg_no':'325106410001','password':'NewStudent!99','role':'student'})
    assert login.status_code == 200


def test_batch_cr_reset_uses_assigned_student_email(monkeypatch):
    sent=_mock_sender(monkeypatch)
    _reset('crlr','325106410001','NewBatchCR!99',sent,monkeypatch)
    assert sent[-1][0] == 'student-reset@example.com'
    login=client.post('/api/auth/login',json={'reg_no':'325106410001','password':'NewBatchCR!99','role':'crlr'})
    assert login.status_code == 200
    assert login.json()['role'] == 'batch_cr'




def test_main_lr_reset_uses_assigned_student_email(monkeypatch):
    sent = _mock_sender(monkeypatch)
    with get_db() as conn:
        sem = conn.execute("SELECT id FROM semesters WHERE is_active=1 LIMIT 1").fetchone()["id"]
        sid = conn.execute(
            """INSERT INTO students
               (reg_no,name,batch,email,category,admission_no,semester_id,password,password_changed_at)
               VALUES (?,?,?,?,?,?,?, ?, CURRENT_TIMESTAMP)""",
            ("325106410059", "Main LR Student", "Batch 2", "lr-reset@example.com",
             "EAPCET Admission", "LR1", sem, hash_password("OldLR!Pass99")),
        ).lastrowid
        conn.execute(
            """INSERT INTO cr_lr_assignments
               (student_id,role,batch,assigned_by,active,password_hash,password_changed_at,email_verified_at)
               VALUES (?, 'main_lr', NULL, 1, 1, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""",
            (sid, hash_password("OldLR!Pass99")),
        )

    _reset("crlr", "325106410059", "NewMainLR!99", sent, monkeypatch)
    assert sent[-1][0] == "lr-reset@example.com"
    login = client.post(
        "/api/auth/login",
        json={"reg_no": "325106410059", "password": "NewMainLR!99", "role": "crlr"},
    )
    assert login.status_code == 200
    assert login.json()["role"] == "main_lr"


def test_main_cr_reset_uses_main_cr_email(monkeypatch):
    sent=_mock_sender(monkeypatch)
    _reset('crlr','maincrtest','NewMainCR!99',sent,monkeypatch)
    assert sent[-1][0] == 'maincr-reset@example.com'
    login=client.post('/api/auth/login',json={'reg_no':'maincrtest','password':'NewMainCR!99','role':'crlr'})
    assert login.status_code == 200
    assert login.json()['role'] == 'cr'


def test_password_reset_code_is_one_time(monkeypatch):
    sent=_mock_sender(monkeypatch)
    start=client.post('/api/auth/password-reset/start',json={'role':'student','identifier':'325106410001'})
    vid=start.json()['verification_id']; code=sent[-1][1]
    assert client.post('/api/auth/password-reset/verify',json={'verification_id':vid,'code':code}).status_code == 200
    assert client.post('/api/auth/password-reset/verify',json={'verification_id':vid,'code':code}).status_code == 400


def test_old_password_change_routes_are_disabled():
    assert client.put('/api/auth/change-student-password',json={'current_password':'x','new_password':'New!Pass99'}).status_code == 404
    assert client.put('/api/auth/change-admin-password',json={'current_password':'x','new_password':'New!Pass99'}).status_code == 404
    assert client.post('/api/auth/forgot-password',json={'reg_no':'325106410001','new_password':'New!Pass99'}).status_code == 404
    assert client.get('/api/auth/password-requests').status_code == 404

def test_batch_date_audit_cannot_see_other_batch(monkeypatch):
    with get_db() as conn:
        lab = conn.execute("INSERT INTO subjects (semester_id,code,name,type,faculty_name) SELECT id,'LABX','Lab X','Lab','Faculty' FROM semesters WHERE is_active=1 LIMIT 1").lastrowid
        sid1 = conn.execute("SELECT id FROM students WHERE reg_no='325106410001'").fetchone()['id']
        sid2 = conn.execute("INSERT INTO students (reg_no,name,batch,email,category,admission_no,semester_id,password,password_changed_at) SELECT '325106410002','Other Batch','Batch 2','other@example.com','EAPCET Admission','A2',semester_id,?,CURRENT_TIMESTAMP FROM students WHERE id=?", (hash_password('Other!Pass99'), sid1)).lastrowid
        sess1 = conn.execute("INSERT INTO attendance_sessions (subject_id,date,day_of_week,slot_type,batch,month,marked_by,marked_by_user_id,marked_by_role,is_cancelled,is_extra) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (lab,'2026-09-12','Saturday','Lab','Batch 1','2026-09','Reset Student',sid1,'batch_cr',0,0)).lastrowid
        sess2 = conn.execute("INSERT INTO attendance_sessions (subject_id,date,day_of_week,slot_type,batch,month,marked_by,marked_by_user_id,marked_by_role,is_cancelled,is_extra) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (lab,'2026-09-12','Saturday','Lab','Batch 2','2026-09','Other Batch',sid2,'batch_cr',0,0)).lastrowid
    login=client.post('/api/auth/login',json={'reg_no':'325106410001','password':'OldCR!Pass99','role':'crlr'})
    assert login.status_code == 200
    h={'Authorization':f"Bearer {login.json()['token']}"}
    r=client.get('/api/attendance/date-audit?date=2026-09-12',headers=h)
    assert r.status_code == 200
    ids={x['id'] for x in r.json()['sessions']}
    assert sess1 in ids and sess2 not in ids


def test_student_can_use_date_audit_and_class_statistics_without_roster_leak():
    with get_db() as conn:
        sem = conn.execute("SELECT id FROM semesters WHERE is_active=1 LIMIT 1").fetchone()["id"]
        subject_id = conn.execute(
            "INSERT INTO subjects (semester_id,code,name,type,faculty_name) VALUES (?,?,?,?,?)",
            (sem, "AUD101", "Audit Theory", "Theory", "Faculty"),
        ).lastrowid
        other_id = conn.execute(
            """INSERT INTO students
               (reg_no,name,batch,email,category,admission_no,semester_id,password,password_changed_at)
               VALUES (?,?,?,?,?,?,?, ?, CURRENT_TIMESTAMP)""",
            ("325106410002", "Other Student", "Batch 1", "other@example.com",
             "EAPCET Admission", "A2", sem, hash_password("Other!Pass99")),
        ).lastrowid
        student_id = conn.execute(
            "SELECT id FROM students WHERE reg_no='325106410001' AND semester_id=?",
            (sem,),
        ).fetchone()["id"]
        session_id = conn.execute(
            """INSERT INTO attendance_sessions
               (subject_id,date,day_of_week,slot_type,batch,month,marked_by,is_cancelled,is_extra)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (subject_id, "2026-09-12", "Saturday", "Theory", "All", "2026-09",
             "Reset Student", 0, 0),
        ).lastrowid
        conn.execute(
            "INSERT INTO attendance_records (session_id,student_id,status) VALUES (?,?,?)",
            (session_id, student_id, "Present"),
        )
        conn.execute(
            "INSERT INTO attendance_records (session_id,student_id,status) VALUES (?,?,?)",
            (session_id, other_id, "Absent"),
        )

    login = client.post(
        "/api/auth/login",
        json={"reg_no": "325106410001", "password": "Old!Pass99", "role": "student"},
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['token']}"}

    audit = client.get("/api/attendance/date-audit?date=2026-09-12", headers=headers)
    assert audit.status_code == 200, audit.text
    payload = audit.json()
    assert payload["scope"] == "student"
    assert [s["id"] for s in payload["sessions"]] == [session_id]
    assert payload["sessions"][0]["my_status"] == "Present"
    assert len(payload["sessions"][0]["records"]) == 1
    assert payload["sessions"][0]["records"][0]["reg_no"] == "325106410001"

    stats = client.get("/api/attendance/statistics?month=2026-09", headers=headers)
    assert stats.status_code == 200, stats.text
    assert "class_average" in stats.json()
