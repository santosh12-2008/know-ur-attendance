import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.database import init_db, get_db
from app.calculations import calculate_student_attendance, calculate_class_statistics
from app.main import resolve_student_category, resolve_marked_by

def test_lateral_flow():
    init_db()
    with get_db() as conn:
        cursor = conn.cursor()

        # 1. Verify Category Resolver
        assert resolve_student_category("325106410015", None) == "EAPCET Admission"
        assert resolve_student_category("325106410065", None) == "Foreigners"
        assert resolve_student_category("325106410120", None) == "Sweden Batch"
        assert resolve_student_category("325106410125", None) == "Lateral Entry"
        assert resolve_student_category("325106410135", None) == "Lateral Entry"
        print("[OK] resolve_student_category works correctly for all 4 AU tiers!")

        # 2. Add Lateral Student (Roll 125)
        cursor.execute("SELECT id FROM semesters WHERE is_active = 1 LIMIT 1")
        sem = cursor.fetchone()
        sem_id = sem["id"]

        reg_no = "325106410125"
        cursor.execute("DELETE FROM students WHERE reg_no = ?", (reg_no,))
        cursor.execute("""
            INSERT INTO students (reg_no, name, batch, mobile, email, category, admission_no, joining_date, semester_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            reg_no,
            "Kondeti Venkat (Lateral)",
            "Batch 3",
            "9876543210",
            f"{reg_no}@andhrauniversity.edu.in",
            "Lateral Entry",
            "AUCE-CSE-ECET-125",
            "2026-09-01",
            sem_id
        ))
        student_id = cursor.lastrowid
        print(f"[OK] Lateral Entry student created: {reg_no} (id={student_id}) with joining_date=2026-09-01")

        # 3. Create a session on August 20 (before joining date)
        cursor.execute("SELECT id FROM subjects WHERE semester_id = ? LIMIT 1", (sem_id,))
        sub_id = cursor.fetchone()["id"]

        cursor.execute("""
            INSERT INTO attendance_sessions (slot_id, subject_id, date, day_of_week, slot_type, batch, month, marked_by, is_cancelled)
            VALUES (NULL, ?, '2026-08-20', 'Thursday', 'Theory', 'All', '2026-08', 'Revadi Yaswanth (CR)', 0)
        """, (sub_id,))
        aug_session_id = cursor.lastrowid

        # 4. Create an extra class on September 05 (after joining date)
        cursor.execute("""
            INSERT INTO attendance_sessions (slot_id, subject_id, date, day_of_week, slot_type, batch, month, marked_by, is_cancelled, is_extra, start_time, end_time)
            VALUES (NULL, ?, '2026-09-05', 'Saturday', 'Theory', 'All', '2026-09', 'Keerthana Vemuri (LR)', 0, 1, '03:30 PM', '05:10 PM')
        """, (sub_id,))
        sep_session_id = cursor.lastrowid

        # Mark student Present for the September session
        cursor.execute("""
            INSERT OR REPLACE INTO attendance_records (session_id, student_id, status)
            VALUES (?, ?, 'Present')
        """, (sep_session_id, student_id))

        # 5. Calculate attendance for lateral student
        lat_calc = calculate_student_attendance(conn, student_id, month_filter="all")
        print("\nLateral Student Attendance Results:")
        print(f"  Name: {lat_calc['student']['name']}")
        print(f"  Joining Date: {lat_calc['student']['joining_date']}")
        print(f"  Total Conducted: {lat_calc['overall']['conducted']}")
        print(f"  Total Attended: {lat_calc['overall']['attended']}")
        print(f"  Percentage: {lat_calc['overall']['percentage']}%")

        # Crucial assertion: August session (before 2026-09-01) MUST NOT be counted for the lateral student!
        # Only September sessions should be counted!
        # Check that August session is NOT in lateral student's conducted sessions
        cursor.execute("""
            SELECT s.id, s.date FROM attendance_sessions s
            WHERE (s.batch = 'All' OR s.batch = 'Batch 3')
            AND (s.is_cancelled IS NULL OR s.is_cancelled = 0)
            AND s.date >= '2026-09-01'
        """)
        conducted_after_joining = cursor.fetchall()
        assert len(conducted_after_joining) == lat_calc['overall']['conducted'], "Conducted count must equal sessions on or after 2026-09-01"

        cursor.execute("SELECT COUNT(*) FROM attendance_sessions WHERE date < '2026-09-01'")
        august_count = cursor.fetchone()[0]
        assert august_count > 0, "August sessions must exist in db"

        # Verify that August session was not counted
        cursor.execute("""
            SELECT COUNT(*) FROM attendance_sessions s
            WHERE (s.batch = 'All' OR s.batch = 'Batch 3')
            AND (s.is_cancelled IS NULL OR s.is_cancelled = 0)
            AND s.date < '2026-09-01'
        """)
        excluded_count = cursor.fetchone()[0]
        print(f"[OK] {excluded_count} pre-joining session(s) prior to 2026-09-01 were excluded from lateral entry calculation!")
        print("[OK] Extra class on 2026-09-05 marked by Keerthana Vemuri (LR) recorded successfully!")

        # Cleanup test data
        cursor.execute("DELETE FROM attendance_records WHERE session_id IN (?, ?)", (aug_session_id, sep_session_id))
        cursor.execute("DELETE FROM attendance_sessions WHERE id IN (?, ?)", (aug_session_id, sep_session_id))
        cursor.execute("DELETE FROM students WHERE reg_no = ?", (reg_no,))
        conn.commit()
        print("[OK] Test cleanup complete.")

if __name__ == "__main__":
    test_lateral_flow()
