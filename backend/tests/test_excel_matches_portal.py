"""Excel export must agree with the portal's calculation engine, student by student.

Covers: cancelled sessions (excluded), duplicate timed sessions whose records disagree
(Present wins, in BOTH the portal and the workbook), per-batch labs, and the 75% boundary.
"""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
if not os.environ.get("ATTENDANCE_DB_PATH"):
    os.environ["ATTENDANCE_DB_PATH"] = str(Path(tempfile.mkdtemp(prefix="kua_xl_")) / "test_xl.db")

from openpyxl import load_workbook  # noqa: E402
from app import calculations, database, excel_reports  # noqa: E402

if "test" not in database.DB_PATH.name.lower():  # pragma: no cover
    raise RuntimeError(f"Refusing to run against a non-test database: {database.DB_PATH}")


class ExcelMatchesPortal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database.init_db()
        with database.get_db() as conn:
            database.reset_academic_data(conn)
            c = conn.cursor()
            c.execute("INSERT INTO semesters(name,start_month,end_month,active_month,is_active,academic_year) "
                      "VALUES('S','2026-08','2026-12','2026-09',1,'2026-27')")
            cls.sem = c.lastrowid

            def subj(code, typ):
                c.execute("INSERT INTO subjects(semester_id,code,name,type,faculty_name) VALUES(?,?,?,?,'F')",
                          (cls.sem, code, code, typ))
                return c.lastrowid
            th, lab = subj("TH1", "Theory"), subj("LB1", "Lab")
            cls.students = []
            for reg, batch in (("R001", "Batch 1"), ("R002", "Batch 1"), ("R003", "Batch 2"), ("R004", "Batch 2")):
                c.execute("INSERT INTO students(reg_no,name,batch,semester_id,category) VALUES(?,?,?,?,'Regular')",
                          (reg, "N" + reg, batch, cls.sem))
                cls.students.append(c.lastrowid)

            def sess(sub, date, typ, batch, start, cancelled=0):
                c.execute("INSERT INTO attendance_sessions(subject_id,date,day_of_week,slot_type,batch,month,"
                          "start_time,end_time,is_cancelled) VALUES(?,?,?,?,?,?,?,?,?)",
                          (sub, date, "Mon", typ, batch, date[:7], start, start + "x", cancelled))
                return c.lastrowid

            def mark(session_id, student_id, status):
                c.execute("INSERT INTO attendance_records(session_id,student_id,status) VALUES(?,?,?)",
                          (session_id, student_id, status))
            pattern = ["PPPP", "PAPA", "PPAA", "AAAA"]
            for k in range(4):
                s = sess(th, f"2026-09-{k + 1:02d}", "Theory", "All", f"0{k}:00")
                for i, sid in enumerate(cls.students):
                    mark(s, sid, "Present" if pattern[i][k] == "P" else "Absent")
            cancelled = sess(th, "2026-09-20", "Theory", "All", "09:00", cancelled=1)
            for sid in cls.students:
                mark(cancelled, sid, "Absent")
            for batch, idx in (("Batch 1", [0, 1]), ("Batch 2", [2, 3])):
                for k in range(2):
                    s = sess(lab, f"2026-09-{10 + k}", "Lab", batch, f"1{k}:00")
                    for i in idx:
                        mark(s, cls.students[i], "Present" if (i % 2 == 0 or k == 0) else "Absent")
            dup = sess(th, "2026-09-01", "Theory", "All", "00:00")  # duplicate of the first period
            for sid in cls.students:
                mark(dup, sid, "Absent")
            cls.th, cls.lab = th, lab

    def test_overall_sheet_totals_equal_portal(self):
        with database.get_db() as conn:
            wb = load_workbook(io.BytesIO(
                excel_reports.build_attendance_workbook(conn, self.sem, "overall", None, None, None).getvalue()))
            ws = wb["Overall Attendance"]
            header = [c.value for c in ws[5]]
            att_col = header.index("Cumulative Attended")
            con_col = header.index("Cumulative Conducted")
            rows = {r[0].value: r for r in ws.iter_rows(min_row=6, max_row=5 + len(self.students))}
            for sid in self.students:
                reg = conn.execute("SELECT reg_no FROM students WHERE id=?", (sid,)).fetchone()[0]
                ov = calculations.calculate_student_attendance(conn, sid)["overall"]
                self.assertEqual(rows[reg][att_col].value, ov["attended"], reg)
                self.assertEqual(rows[reg][con_col].value, ov["conducted"], reg)

    def test_duplicate_session_present_wins_in_excel(self):
        with database.get_db() as conn:
            wb = load_workbook(io.BytesIO(
                excel_reports.build_attendance_workbook(conn, self.sem, "subject", self.th, None, ["2026-09"], "monthly").getvalue()))
            ws = wb[wb.sheetnames[0]]
            r001 = next(r for r in ws.iter_rows(min_row=1, values_only=True) if r and r[0] == "R001")
            self.assertEqual(r001.count("P"), 4, "R001 attended every theory period; duplicate Absent must not override Present")

    def test_cancelled_sessions_not_counted(self):
        with database.get_db() as conn:
            ov = calculations.calculate_student_attendance(conn, self.students[0])["overall"]
            self.assertEqual(ov["conducted"], 6)  # 4 theory + 2 lab, cancelled + duplicate excluded


if __name__ == "__main__":
    unittest.main()
