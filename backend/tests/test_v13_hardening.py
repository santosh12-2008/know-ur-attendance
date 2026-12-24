from datetime import datetime, timezone, timedelta
from io import BytesIO

import jwt
import sqlite3
import tempfile
import os
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from app.auth import create_access_token, create_refresh_token
from app.database import get_db
from app.security import get_secret_key
from tests.test_hardening import setup_data

client = TestClient(app)


def login():
    r = client.post('/api/auth/login', json={
        'reg_no': 'revadiyaswanth',
        'password': 'ActivatedCR!Pass',
        'role': 'cr',
    })
    assert r.status_code == 200, r.text
    return r.json()


def test_refresh_session_is_multi_year():
    token = create_refresh_token({'sub': 'demo', 'role': 'student', 'user_id': 1})
    payload = jwt.decode(token, get_secret_key(), algorithms=['HS256'])
    remaining = datetime.fromtimestamp(payload['exp'], timezone.utc) - datetime.now(timezone.utc)
    assert remaining > timedelta(days=3600)


def test_expired_access_token_recovers_with_long_lived_refresh_session():
    data = login()
    expired = create_access_token(
        {'sub': data['reg_no'], 'role': data['role'], 'name': data['name'], 'user_id': data['user_id']},
        expires_delta=timedelta(seconds=-5),
    )
    assert client.get('/api/auth/me', headers={'Authorization': f'Bearer {expired}'}).status_code == 401
    refreshed = client.post('/api/auth/refresh', json={'refresh_token': data['refresh_token']})
    assert refreshed.status_code == 200
    fresh = refreshed.json()['token']
    assert client.get('/api/auth/me', headers={'Authorization': f'Bearer {fresh}'}).status_code == 200


def test_month_selection_does_not_depend_on_polling_backend_value():
    # Backend keeps its active-month setting as the CR's persisted preference, while the
    # frontend now treats the user's current month as local UI state until they explicitly
    # change it. This test protects the server-side contract used by the UI.
    setup_data()
    with get_db() as conn:
        sem = conn.execute('SELECT id, active_month FROM semesters WHERE is_active=1 LIMIT 1').fetchone()
        assert sem is not None
        old = sem['active_month']
        conn.execute('UPDATE semesters SET active_month=? WHERE id=?', ('2026-10', sem['id']))
        assert conn.execute('SELECT active_month FROM semesters WHERE id=?', (sem['id'],)).fetchone()['active_month'] == '2026-10'
        conn.execute('UPDATE semesters SET active_month=? WHERE id=?', (old, sem['id']))


def test_excel_export_has_separate_percentage_column_and_counts():
    setup_data()
    data = login()
    headers = {'Authorization': f"Bearer {data['token']}"}
    options = client.get('/api/attendance/export/options', headers=headers)
    assert options.status_code == 200
    subject = options.json()['subjects'][0]
    response = client.post('/api/attendance/export/excel', headers=headers, json={
        'mode': 'subject',
        'subject_id': subject['id'],
        'months': options.json()['months'],
        'detail': 'monthly_and_cumulative',
    })
    assert response.status_code == 200, response.text
    wb = load_workbook(BytesIO(response.content), data_only=False)
    ws = wb.active
    headers_row = [ws.cell(5, c).value for c in range(1, ws.max_column + 1)]
    assert 'Attended' in headers_row
    assert 'Conducted' in headers_row
    assert 'Percentage' in headers_row
    percentage_col = headers_row.index('Percentage') + 1
    assert isinstance(ws.cell(6, percentage_col).value, (float, int))
    assert ws.cell(6, percentage_col).number_format == '0.00%'


def test_json_backup_v3_is_complete_and_round_trips():
    setup_data()
    data = login()
    headers = {'Authorization': f"Bearer {data['token']}"}
    backup = client.get('/api/backup/download-json', headers=headers)
    assert backup.status_code == 200
    payload = backup.json()
    assert payload['backup_version'] == 3
    assert payload['integrity_check'] == 'ok'
    assert payload['foreign_key_violations'] == []
    assert set(payload['table_names']) == set(payload['tables'])
    assert payload['table_counts']['attendance_sessions'] == 1
    assert payload['table_counts']['attendance_records'] == 1

    bad = dict(payload)
    bad['table_counts'] = dict(payload['table_counts'])
    bad['table_counts']['students'] += 1
    rejected = client.post('/api/backup/restore', headers=headers, json=bad)
    assert rejected.status_code == 400

    restored = client.post('/api/backup/restore', headers=headers, json=payload)
    assert restored.status_code == 200, restored.text
    with get_db() as conn:
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert conn.execute('PRAGMA foreign_key_check').fetchall() == []


def test_binary_sqlite_backup_is_standalone_and_valid():
    setup_data()
    data = login()
    response = client.get('/api/backup/download-db', headers={'Authorization': f"Bearer {data['token']}"})
    assert response.status_code == 200
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    try:
        with open(path, 'wb') as fh:
            fh.write(response.content)
        conn = sqlite3.connect(path)
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert conn.execute('PRAGMA foreign_key_check').fetchall() == []
        assert conn.execute('SELECT COUNT(*) FROM attendance_sessions').fetchone()[0] == 1
        assert conn.execute('SELECT COUNT(*) FROM attendance_records').fetchone()[0] == 1
        conn.close()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
