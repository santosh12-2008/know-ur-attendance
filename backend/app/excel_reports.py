"""Attendance Excel exports.

The exporter intentionally reads the same attendance_sessions/attendance_records truth
used by the portal. It never calculates an overall percentage by averaging percentages.
All totals are built from integer attended/conducted counts first.
"""
from __future__ import annotations

from io import BytesIO
from typing import Optional, Iterable
import sqlite3

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.dimensions import ColumnDimension


def _month_sort(value: str) -> tuple[int, int]:
    try:
        y, m = value.split("-")
        return int(y), int(m)
    except Exception:
        return (9999, 99)


def _pct(attended: int, conducted: int) -> Optional[float]:
    return (attended / conducted * 100.0) if conducted else None


def _norm(v: object) -> str:
    return str(v or "").strip()


def _is_lateral(student, semester) -> bool:
    try:
        return int(str(student["reg_no"])[-3:]) >= 125
    except Exception:
        return _norm(student["category"]).lower() == "lateral entry"


def _joining_date(student, semester) -> Optional[str]:
    if not _is_lateral(student, semester):
        return None
    return _norm(student["joining_date"]) or _norm(semester["lateral_joining_date"]) or "2026-08-02"


def _session_key(row) -> tuple:
    start = _norm(row["start_time"]).upper().replace(".", ":")
    end = _norm(row["end_time"]).upper().replace(".", ":")
    if not start and not end:
        return ("legacy", row["id"])
    return (
        row["date"], row["subject_id"], _norm(row["slot_type"]) or "Theory",
        _norm(row["batch"]) or "All", start, end,
    )


def _session_label(row) -> str:
    date = _norm(row["date"])
    try:
        from datetime import datetime
        d = datetime.strptime(date, "%Y-%m-%d")
        date_label = d.strftime("%d %b")
    except Exception:
        date_label = date
    start = _norm(row["start_time"])
    end = _norm(row["end_time"])
    if start or end:
        return f"{date_label}\n{start}-{end}".strip("-")
    return date_label


def _unique_student_sessions(rows: Iterable) -> list:
    """Collapse only exact timed duplicates, preserving Present if duplicates disagree."""
    unique = {}
    for row in rows:
        key = _session_key(row)
        previous = unique.get(key)
        if previous is None or (_norm(previous["status"]) != "Present" and _norm(row["status"]) == "Present"):
            unique[key] = row
    return sorted(unique.values(), key=lambda r: (_norm(r["date"]), _norm(r["start_time"]), int(r["id"])))


def _students(conn, semester_id: int, batch: Optional[str] = None) -> list:
    sql = "SELECT * FROM students WHERE semester_id = ?"
    params = [semester_id]
    if batch and batch != "All":
        sql += " AND UPPER(TRIM(batch)) = UPPER(TRIM(?))"
        params.append(batch)
    sql += " ORDER BY reg_no COLLATE NOCASE ASC"
    return conn.execute(sql, params).fetchall()


def _subjects(conn, semester_id: int) -> list:
    return conn.execute(
        """SELECT * FROM subjects WHERE semester_id = ?
           ORDER BY CASE WHEN UPPER(type) = 'THEORY' THEN 0 ELSE 1 END, code COLLATE NOCASE ASC""",
        (semester_id,),
    ).fetchall()


def _sessions_for_subject(conn, semester_id: int, subject_id: int, month_set: Optional[set[str]] = None) -> list:
    clauses = [
        "s.subject_id = ?",
        "sub.semester_id = ?",
        "(s.is_cancelled IS NULL OR s.is_cancelled = 0)",
        "EXISTS (SELECT 1 FROM attendance_records ar WHERE ar.session_id = s.id AND ar.status IN ('Present', 'Absent'))",
    ]
    params = [subject_id, semester_id]
    if month_set:
        placeholders = ",".join("?" for _ in month_set)
        clauses.append(f"s.month IN ({placeholders})")
        params.extend(sorted(month_set))
    rows = conn.execute(
        f"""SELECT s.*, sub.name AS subject_name, sub.code AS subject_code, sub.type AS subject_type
             FROM attendance_sessions s
             JOIN subjects sub ON sub.id = s.subject_id
             WHERE {' AND '.join(clauses)}
             ORDER BY s.date ASC, s.start_time ASC, s.id ASC""",
        params,
    ).fetchall()
    # A duplicate session must not produce duplicate columns in the workbook, but its
    # attendance records must NOT be discarded either: every duplicate id is remembered in
    # "dup_ids" so _record_map can merge them (Present wins), exactly like the portal does.
    unique = {}
    for row in rows:
        key = _session_key(row)
        if key not in unique:
            entry = dict(row)
            entry["dup_ids"] = [row["id"]]
            unique[key] = entry
        else:
            unique[key]["dup_ids"].append(row["id"])
    return list(sorted(unique.values(), key=lambda r: (_norm(r["date"]), _norm(r["start_time"]), int(r["id"]))))


def _record_map(conn, sessions: list, student_ids: list[int]) -> dict[tuple[int, int], str]:
    """Map (canonical_session_id, student_id) -> status, merging duplicate sessions.

    `sessions` are the de-duplicated session rows from _sessions_for_subject. Records that
    belong to a collapsed duplicate are folded into the canonical session; if duplicates
    disagree, Present wins (same rule as calculations.calculate_student_attendance).
    """
    if not sessions or not student_ids:
        return {}
    canonical = {}
    for sess in sessions:
        for dup_id in (sess.get("dup_ids") if isinstance(sess, dict) else None) or [sess["id"]]:
            canonical[dup_id] = sess["id"]
    all_ids = list(canonical)
    up = ",".join("?" for _ in student_ids)
    result = {}
    # chunk to stay well below SQLite's variable limit
    for i in range(0, len(all_ids), 400):
        chunk = all_ids[i:i + 400]
        sp = ",".join("?" for _ in chunk)
        rows = conn.execute(
            f"SELECT session_id, student_id, status FROM attendance_records WHERE session_id IN ({sp}) AND student_id IN ({up}) AND status IN ('Present', 'Absent')",
            [*chunk, *student_ids],
        ).fetchall()
        for row in rows:
            key = (canonical[row["session_id"]], row["student_id"])
            old = result.get(key)
            if old is None or (old != "Present" and row["status"] == "Present"):
                result[key] = row["status"]
    return result


def _eligible(row, student, semester) -> bool:
    batch = _norm(row["batch"]) or "All"
    if batch.upper() != "ALL" and batch.lower() != _norm(student["batch"]).lower():
        return False
    joining = _joining_date(student, semester)
    if joining and _norm(row["date"]) < joining:
        return False
    # Dropped students remain visible in exports for historical transparency,
    # but classes after their recorded drop date are not attendance opportunities.
    if int(student["is_dropped"] or 0) and _norm(student["dropped_date"]):
        if _norm(row["date"]) >= _norm(student["dropped_date"]):
            return False
    return True


def _subject_session_rows(conn, subject, semester, students, month_set, batch_filter=None):
    sessions = _sessions_for_subject(conn, semester["id"], subject["id"], month_set)
    if batch_filter and batch_filter != "All":
        sessions = [s for s in sessions if _norm(s["batch"]).lower() == batch_filter.lower()]
    ids = [s["id"] for s in sessions]
    student_ids = [s["id"] for s in students]
    records = _record_map(conn, sessions, student_ids)
    return sessions, records


thin = Side(style="thin", color="B8C2CC")
border = Border(left=thin, right=thin, top=thin, bottom=thin)
month_fill = PatternFill("solid", fgColor="DCE6F1")
summary_fill = PatternFill("solid", fgColor="E2F0D9")
lab_fill = PatternFill("solid", fgColor="FCE4D6")


def _style_range(ws, min_row, max_row, min_col, max_col):
    for row in ws.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col):
        for cell in row:
            cell.border = border
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _subject_sheet(wb, conn, semester, subject, students, month_set, batch_filter=None, detail="monthly_and_cumulative", cumulative_end_month=None):
    suffix = f" - {batch_filter}" if batch_filter and batch_filter != "All" else ""
    base_title = f"{subject['code']} {subject['name']}{suffix}"
    title = base_title[:31]
    n = 2
    while title in wb.sheetnames:
        tail = f"~{n}"
        title = base_title[:31-len(tail)] + tail
        n += 1
    ws = wb.create_sheet(title=title)
    sessions, records = _subject_session_rows(conn, subject, semester, students, month_set, batch_filter)
    cumulative_sessions = sessions
    if detail in {"cumulative", "monthly_and_cumulative"} and cumulative_end_month:
        # Cumulative means semester-to-date through the latest selected month,
        # while monthly/daily columns remain limited to the user's selected months.
        cumulative_sessions = _sessions_for_subject(conn, semester["id"], subject["id"], None)
        if batch_filter and batch_filter != "All":
            cumulative_sessions = [
                s for s in cumulative_sessions
                if _norm(s["batch"]).lower() == batch_filter.lower()
            ]
        cumulative_records = _record_map(
            conn, cumulative_sessions, [s["id"] for s in students]
        )
    else:
        cumulative_records = records

    # Only students relevant to a batch-specific lab appear on that subject sheet.
    show_monthly = detail in {"monthly", "monthly_and_cumulative"}
    show_cumulative = detail in {"cumulative", "monthly_and_cumulative"}
    show_daily = show_monthly
    if subject["type"].lower() == "lab":
        batches = {(_norm(s["batch"]) or "All") for s in sessions}
        if batch_filter and batch_filter != "All":
            students = [s for s in students if _norm(s["batch"]).lower() == batch_filter.lower()]
        elif batches and batches != {"All"}:
            # For an all-subject export, a separate sheet is created per lab batch.
            students = [s for s in students if _norm(s["batch"]) in batches]

    if not sessions and not (show_cumulative and cumulative_sessions):
        ws["A1"] = f"{subject['code']} {subject['name']} | {subject['type']}" + suffix
        ws["A1"].font = Font(bold=True, size=13)
        ws["A2"] = "No conducted attendance sessions in the selected period."
        return ws

    # Title only, no department/company banner.
    last_col = 6 + (len(sessions) if show_daily else 0) + (len({s["month"] for s in sessions}) * 3 if show_monthly else 0) + (3 if show_cumulative else 0)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(6, last_col))
    ws.cell(1, 1, f"{subject['code']} {subject['name']} | {subject['type']}" + suffix)
    ws.cell(1, 1).font = Font(bold=True, size=14)
    ws.cell(1, 1).alignment = Alignment(horizontal="center")
    ws.cell(2, 1, f"Semester: {semester['name']} | Period: {', '.join(sorted(month_set, key=_month_sort)) if month_set else 'All months'}")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(6, last_col))

    # Two header rows: month group, then actual class dates, then month summary columns.
    ws.cell(4, 1, "Reg. No")
    ws.cell(4, 2, "Student Name")
    ws.cell(4, 3, "Batch")
    ws.cell(4, 4, "Category")
    ws.cell(4, 5, "Joining Date")
    ws.cell(4, 6, "Status")
    for c in range(1, 7):
        ws.cell(4, c).font = Font(bold=True)
        ws.cell(4, c).fill = lab_fill if subject["type"].lower() == "lab" else month_fill
        ws.cell(4, c).alignment = Alignment(horizontal="center")

    col = 7
    sessions_by_month = {}
    for session in sessions:
        sessions_by_month.setdefault(session["month"], []).append(session)
    month_summary_cols = {}
    for month in sorted(sessions_by_month, key=_month_sort):
        start = col
        if show_daily:
            for session in sessions_by_month[month]:
                ws.cell(5, col, _session_label(session))
                col += 1
        if show_monthly:
            for label in ("Attended", "Conducted", "Percentage"):
                ws.cell(5, col, label)
                col += 1
        if show_daily or show_monthly:
            end = col - 1
            ws.merge_cells(start_row=4, start_column=start, end_row=4, end_column=end)
            ws.cell(4, start, month_label(month))
            ws.cell(4, start).font = Font(bold=True)
            ws.cell(4, start).fill = month_fill
            ws.cell(4, start).alignment = Alignment(horizontal="center")
            if show_monthly:
                month_summary_cols[month] = (end - 2, end - 1, end)

    cumulative_start = None
    if show_cumulative:
        cumulative_start = col
        for label in ("Cumulative Attended", "Cumulative Conducted", "Cumulative Percentage"):
            ws.cell(5, col, label)
            col += 1
        ws.merge_cells(start_row=4, start_column=cumulative_start, end_row=4, end_column=col - 1)
        ws.cell(4, cumulative_start).font = Font(bold=True)
        ws.cell(4, cumulative_start).fill = summary_fill
        ws.cell(4, cumulative_start).alignment = Alignment(horizontal="center")
        ws.cell(4, cumulative_start, "CUMULATIVE")

    for c in range(3, col):
        ws.cell(5, c).font = Font(bold=True)
        ws.cell(5, c).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        if subject["type"].lower() == "lab":
            ws.cell(5, c).fill = lab_fill

    for r, student in enumerate(students, 6):
        ws.cell(r, 1, student["reg_no"])
        ws.cell(r, 2, student["name"])
        ws.cell(r, 3, student["batch"])
        ws.cell(r, 4, student["category"])
        ws.cell(r, 5, _joining_date(student, semester) or "")
        ws.cell(r, 6, "DROPPED" if int(student["is_dropped"] or 0) else "ACTIVE")
        cumulative_attended = 0
        cumulative_conducted = 0
        col = 7
        for month in sorted(sessions_by_month, key=_month_sort):
            month_att = 0
            month_cond = 0
            for session in sessions_by_month[month]:
                status = records.get((session["id"], student["id"])) if _eligible(session, student, semester) else None
                value = "P" if status == "Present" else ("A" if status == "Absent" else "")
                if show_daily:
                    ws.cell(r, col, value)
                    col += 1
                if value:
                    month_cond += 1
                    month_att += value == "P"
            if show_monthly:
                ws.cell(r, col, month_att); ws.cell(r, col + 1, month_cond)
                p = _pct(month_att, month_cond)
                ws.cell(r, col + 2, (p / 100.0) if p is not None else "")
                ws.cell(r, col + 2).number_format = '0.00%'
                col += 3
        if show_cumulative:
            # Recompute cumulative from the semester start through the selected
            # cutoff instead of summing only the displayed monthly columns.
            cumulative_attended = 0
            cumulative_conducted = 0
            for session in cumulative_sessions:
                if cumulative_end_month and _norm(session["month"]) > _norm(cumulative_end_month):
                    continue
                status = cumulative_records.get((session["id"], student["id"])) if _eligible(session, student, semester) else None
                if status in {"Present", "Absent"}:
                    cumulative_conducted += 1
                    if status == "Present":
                        cumulative_attended += 1
            ws.cell(r, cumulative_start, cumulative_attended)
            ws.cell(r, cumulative_start + 1, cumulative_conducted)
            p = _pct(cumulative_attended, cumulative_conducted)
            ws.cell(r, cumulative_start + 2, (p / 100.0) if p is not None else "")
            ws.cell(r, cumulative_start + 2).number_format = '0.00%'

    _style_range(ws, 4, max(5, 5 + len(students)), 1, col - 1)
    for row in range(6, 6 + len(students)):
        for c in range(1, col):
            if show_cumulative and cumulative_start is not None and c >= cumulative_start:
                ws.cell(row, c).fill = summary_fill
        # Percentage cells use Excel numeric percentages rather than strings.
        for c in range(3, col):
            header = _norm(ws.cell(5, c).value).lower()
            if "percentage" in header:
                ws.cell(row, c).number_format = '0.00%'

    ws.freeze_panes = "G6"
    ws.auto_filter.ref = f"A5:{get_column_letter(col - 1)}{max(5, 5 + len(students))}"
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 32
    ws.column_dimensions["C"].width = 13
    ws.column_dimensions["D"].width = 20
    ws.column_dimensions["E"].width = 15
    ws.column_dimensions["F"].width = 12
    for c in range(7, col):
        ws.column_dimensions[get_column_letter(c)].width = 14
    return ws


def month_label(value: str) -> str:
    try:
        from datetime import datetime
        return datetime.strptime(value, "%Y-%m").strftime("%B %Y")
    except Exception:
        return value


def _overall_sheet(wb, conn, semester, students, subjects, month_set, detail="monthly_and_cumulative", cumulative_end_month=None):
    show_monthly = detail in {"monthly", "monthly_and_cumulative"}
    show_cumulative = detail in {"cumulative", "monthly_and_cumulative"}
    ws = wb.create_sheet("Overall Attendance", 0)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=7 + len(month_set) * 3 + len(subjects) * 3 + 3)
    ws.cell(1, 1, "Overall Attendance")
    ws.cell(1, 1).font = Font(bold=True, size=14)
    ws.cell(1, 1).alignment = Alignment(horizontal="center")
    ws.cell(2, 1, f"Semester: {semester['name']} | Selected months: {', '.join(sorted(month_set, key=_month_sort)) if month_set else 'All months'}")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ws.max_column)

    ws.cell(4, 1, "Reg. No"); ws.cell(4, 2, "Student Name"); ws.cell(4, 3, "Batch")
    ws.cell(4, 4, "Category"); ws.cell(4, 5, "Joining Date"); ws.cell(4, 6, "Status")
    c = 7
    month_cols = {}
    for month in sorted(month_set, key=_month_sort):
        if not show_monthly:
            continue
        start = c
        for label in ("Attended", "Conducted", "Percentage"):
            ws.cell(5, c, f"{month_label(month)} {label}")
            c += 1
        ws.merge_cells(start_row=4, start_column=start, end_row=4, end_column=c - 1)
        ws.cell(4, start, month_label(month)); ws.cell(4, start).font = Font(bold=True); ws.cell(4, start).fill = month_fill
        month_cols[month] = (start, start + 1, start + 2)
    subject_cols = {}
    for subject in subjects:
        start = c
        for label in ("Attended", "Conducted", "Percentage"):
            ws.cell(5, c, f"{subject['code']} {label}")
            c += 1
        ws.merge_cells(start_row=4, start_column=start, end_row=4, end_column=c - 1)
        ws.cell(4, start, f"{subject['code']} {subject['name']}" + (f" | {subject['type']}"))
        ws.cell(4, start).font = Font(bold=True)
        ws.cell(4, start).fill = lab_fill if subject["type"].lower() == "lab" else month_fill
        subject_cols[subject["id"]] = (start, start + 1, start + 2)
    cum_start = c if show_cumulative else None
    if show_cumulative:
        for label in ("Cumulative Attended", "Cumulative Conducted", "Cumulative Percentage"):
            ws.cell(5, c, label); c += 1
        ws.merge_cells(start_row=4, start_column=cum_start, end_row=4, end_column=c - 1)
        ws.cell(4, cum_start, "CUMULATIVE"); ws.cell(4, cum_start).font = Font(bold=True); ws.cell(4, cum_start).fill = summary_fill

    for cc in range(1, c):
        ws.cell(4, cc).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.cell(5, cc).font = Font(bold=True)
        ws.cell(5, cc).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.cell(4, cc).border = border; ws.cell(5, cc).border = border

    # Precompute per-subject sessions and records once, avoiding N+1 queries per student.
    subject_cache = {}
    for subject in subjects:
        sessions = _sessions_for_subject(conn, semester["id"], subject["id"], month_set)
        ids = [s["id"] for s in sessions]
        records = _record_map(conn, sessions, [s["id"] for s in students])
        cumulative_sessions = sessions
        cumulative_records = records
        if show_cumulative and cumulative_end_month:
            cumulative_sessions = _sessions_for_subject(conn, semester["id"], subject["id"], None)
            cumulative_records = _record_map(conn, cumulative_sessions, [s["id"] for s in students])
        subject_cache[subject["id"]] = (sessions, records, cumulative_sessions, cumulative_records)

    for r, student in enumerate(students, 6):
        ws.cell(r, 1, student["reg_no"]); ws.cell(r, 2, student["name"]); ws.cell(r, 3, student["batch"])
        ws.cell(r, 4, student["category"]); ws.cell(r, 5, _joining_date(student, semester) or "")
        ws.cell(r, 6, "DROPPED" if int(student["is_dropped"] or 0) else "ACTIVE")
        total_att = total_cond = 0
        # Month totals across all relevant subjects/labs.
        for month in sorted(month_set, key=_month_sort):
            att = cond = 0
            for subject in subjects:
                sessions, records, cumulative_sessions, cumulative_records = subject_cache[subject["id"]]
                for session in sessions:
                    if session["month"] != month or not _eligible(session, student, semester):
                        continue
                    if (session["id"], student["id"]) in records:
                        cond += 1
                        if records[(session["id"], student["id"])] == "Present": att += 1
            if show_monthly:
                a,b,pcol = month_cols[month]
                ws.cell(r, a, att); ws.cell(r, b, cond)
                p = _pct(att, cond); ws.cell(r, pcol, p / 100.0 if p is not None else "")
            total_att += att; total_cond += cond
        for subject in subjects:
            sessions, records, cumulative_sessions, cumulative_records = subject_cache[subject["id"]]
            att = cond = 0
            for session in sessions:
                if not _eligible(session, student, semester):
                    continue
                if (session["id"], student["id"]) in records:
                    cond += 1
                    if records[(session["id"], student["id"])] == "Present": att += 1
            a,b,pcol = subject_cols[subject["id"]]
            ws.cell(r, a, att); ws.cell(r, b, cond)
            p = _pct(att, cond); ws.cell(r, pcol, p / 100.0 if p is not None else "")
        if show_cumulative:
            total_att = total_cond = 0
            for subject in subjects:
                _, _, cumulative_sessions, cumulative_records = subject_cache[subject["id"]]
                for session in cumulative_sessions:
                    if cumulative_end_month and _norm(session["month"]) > _norm(cumulative_end_month):
                        continue
                    if not _eligible(session, student, semester):
                        continue
                    if (session["id"], student["id"]) in cumulative_records:
                        total_cond += 1
                        if cumulative_records[(session["id"], student["id"])] == "Present":
                            total_att += 1
            ws.cell(r, cum_start, total_att); ws.cell(r, cum_start + 1, total_cond)
            p = _pct(total_att, total_cond); ws.cell(r, cum_start + 2, p / 100.0 if p is not None else "" )

    _style_range(ws, 4, max(5, 5 + len(students)), 1, c - 1)
    for row in range(6, 6 + len(students)):
        for cc in range(1, c):
            if show_cumulative and cum_start is not None and cc >= cum_start:
                ws.cell(row, cc).fill = summary_fill
            if "percentage" in _norm(ws.cell(5, cc).value).lower():
                ws.cell(row, cc).number_format = '0.00%'
    ws.freeze_panes = "G6"
    ws.auto_filter.ref = f"A5:{get_column_letter(c - 1)}{max(5, 5 + len(students))}"
    ws.column_dimensions["A"].width = 18; ws.column_dimensions["B"].width = 32; ws.column_dimensions["C"].width = 13
    ws.column_dimensions["D"].width = 20; ws.column_dimensions["E"].width = 15; ws.column_dimensions["F"].width = 12
    for cc in range(7, c): ws.column_dimensions[get_column_letter(cc)].width = 16
    return ws


def build_attendance_workbook(conn: sqlite3.Connection, semester_id: int, mode: str, subject_id: Optional[int], batch: Optional[str], months: Optional[list[str]], detail: str = "monthly_and_cumulative") -> BytesIO:
    semester = conn.execute("SELECT * FROM semesters WHERE id = ?", (semester_id,)).fetchone()
    if not semester:
        raise ValueError("Semester not found")
    subjects = _subjects(conn, semester_id)
    if not subjects:
        raise ValueError("No subjects configured for this semester")

    start, end = semester["start_month"], semester["end_month"]
    all_months = []
    from datetime import date
    y, m = map(int, start.split("-")); ey, em = map(int, end.split("-"))
    while (y, m) <= (ey, em):
        all_months.append(f"{y:04d}-{m:02d}")
        m += 1
        if m == 13: m = 1; y += 1
    selected = set(months or all_months)
    selected = {m for m in selected if m in all_months}
    cumulative_end_month = max(selected, key=_month_sort) if selected else None
    if not selected:
        raise ValueError("No valid months selected")

    wb = Workbook()
    wb.remove(wb.active)
    students_all = _students(conn, semester_id)

    if detail not in {"monthly", "cumulative", "monthly_and_cumulative"}:
        raise ValueError("Invalid export detail mode")

    if mode == "subject":
        subject = next((s for s in subjects if int(s["id"]) == int(subject_id or 0)), None)
        if not subject:
            raise ValueError("Subject not found")
        effective_batch = batch or "All"
        if subject["type"].lower() == "lab" and effective_batch == "All":
            raise ValueError("A batch must be selected for a lab subject")
        students = _students(conn, semester_id, effective_batch if subject["type"].lower() == "lab" else None)
        _subject_sheet(wb, conn, semester, subject, students, selected, effective_batch if subject["type"].lower() == "lab" else None, detail)
    else:
        _overall_sheet(wb, conn, semester, students_all, subjects, selected, detail, cumulative_end_month)
        for subject in subjects:
            if subject["type"].lower() == "lab":
                sessions = _sessions_for_subject(conn, semester_id, subject["id"], selected)
                batches = sorted({(_norm(s["batch"]) or "All") for s in sessions if _norm(s["batch"]).upper() != "ALL"})
                if batches:
                    for b in batches:
                        _subject_sheet(wb, conn, semester, subject, _students(conn, semester_id, b), selected, b, detail, cumulative_end_month)
                else:
                    _subject_sheet(wb, conn, semester, subject, students_all, selected, None, detail, cumulative_end_month)
            else:
                _subject_sheet(wb, conn, semester, subject, students_all, selected, None, detail, cumulative_end_month)

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output
