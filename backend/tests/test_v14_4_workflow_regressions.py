from fastapi.testclient import TestClient
from app.main import app, get_db
from app.security import hash_password

client = TestClient(app)


def _main_cr_token():
    with get_db() as conn:
        conn.execute("DELETE FROM admin_accounts WHERE username='workflowcr'")
        conn.execute(
            "INSERT INTO admin_accounts (username,password_hash,name,role,email,password_changed_at,email_verified_at) VALUES (?,?,?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
            ('workflowcr', hash_password('Workflow!99'), 'Workflow CR', 'cr', 'workflow@example.com')
        )
    r = client.post('/api/auth/login', json={'reg_no': 'workflowcr', 'password': 'Workflow!99', 'role': 'crlr'})
    assert r.status_code == 200, r.text
    return r.json()['token']


def test_semester_delete_requires_confirmation_and_cleans_orphans():
    token = _main_cr_token()
    headers = {'Authorization': f'Bearer {token}'}
    with get_db() as conn:
        conn.execute("UPDATE semesters SET is_active=0")
        sem_id = conn.execute("INSERT INTO semesters (academic_year,name,start_month,end_month,active_month,is_active,setup_complete) VALUES ('2026-2027','DELETE-ME','2026-01','2026-02','2026-01',0,1)").lastrowid
        subj = conn.execute("INSERT INTO subjects (semester_id,code,name,type,faculty_name) VALUES (?,?,?,?,?)", (sem_id,'DM','Delete Me','Theory','X')).lastrowid
        stu = conn.execute("INSERT INTO students (reg_no,name,batch,email,category,admission_no,semester_id,password,password_changed_at) VALUES (?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)", ('999999999999','Delete Me','Batch 1','d@example.com','EAPCET Admission','D1',sem_id,hash_password('x'))).lastrowid
        sess = conn.execute("INSERT INTO attendance_sessions (subject_id,date,day_of_week,slot_type,batch,month) VALUES (?,?,?,?,?,?)", (subj,'2026-01-10','Saturday','Theory','All','2026-01')).lastrowid
        conn.execute("INSERT INTO attendance_audit_logs (session_id,student_id,student_reg_no,student_name,date,subject_name,slot_type,changed_by,previous_status,new_status) VALUES (?,?,?,?,?,?,?,?,?,?)", (sess,stu,'999999999999','Delete Me','2026-01-10','Delete Me','Theory','CR','Absent','Present'))
        conn.execute("INSERT INTO email_dispatch_log (semester_id,student_id,reg_no,student_name,email,period,report_type,status) VALUES (?,?,?,?,?,?,?,?)", (sem_id,stu,'999999999999','Delete Me','d@example.com','2026-01','MONTHLY','SENT'))
        conn.execute("INSERT INTO email_dispatch_runs (semester_id,period,report_type,status) VALUES (?,?,?,?)", (sem_id,'2026-01','MONTHLY','COMPLETED'))

    bad = client.request('DELETE', f'/api/semesters/{sem_id}', headers=headers, json={'confirmation':'NO','backup_downloaded':False})
    assert bad.status_code == 400

    ok = client.request('DELETE', f'/api/semesters/{sem_id}', headers=headers, json={'confirmation':'DELETE SEMESTER','backup_downloaded':False})
    assert ok.status_code == 200, ok.text
    with get_db() as conn:
        assert conn.execute('SELECT 1 FROM semesters WHERE id=?', (sem_id,)).fetchone() is None
        assert conn.execute('SELECT 1 FROM attendance_audit_logs WHERE student_id=?', (stu,)).fetchone() is None
        assert conn.execute('SELECT 1 FROM email_dispatch_log WHERE semester_id=?', (sem_id,)).fetchone() is None
        assert conn.execute('SELECT 1 FROM email_dispatch_runs WHERE semester_id=?', (sem_id,)).fetchone() is None


def test_excel_export_requires_authentication():
    r = client.get('/api/attendance/export/options')
    assert r.status_code == 401
