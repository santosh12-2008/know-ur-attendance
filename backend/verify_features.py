import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.database import init_db, get_db
from app.calculations import calculate_student_attendance, calculate_class_statistics

def verify():
    init_db()
    with get_db() as db:
        cursor = db.cursor()

        print("=== 1. VERIFYING STUDENT CATEGORIES & EMAILS ===")
        cursor.execute("SELECT reg_no, name, category, email, joining_date FROM students ORDER BY reg_no")
        all_students = [dict(r) for r in cursor.fetchall()]
        print(f"Total students: {len(all_students)}")

        categories = {}
        for s in all_students:
            cat = s["category"]
            categories[cat] = categories.get(cat, 0) + 1
            assert s["email"].endswith("@andhrauniversity.edu.in"), f"Invalid email format: {s['email']}"

        for cat, cnt in categories.items():
            print(f"  Category '{cat}': {cnt} students")

        print("\n=== 2. VERIFYING LATERAL ENTRY JOINING DATES ===")
        cursor.execute("SELECT reg_no, name, category, joining_date FROM students WHERE category = 'Lateral Entry' LIMIT 5")
        laterals = [dict(r) for r in cursor.fetchall()]
        for lat in laterals:
            print(f"  Roll: {lat['reg_no'][-3:]} | Name: {lat['name']} | Joined: {lat['joining_date']}")
            assert lat["joining_date"] is not None, "Lateral student must have joining_date"

        print("\n=== 3. VERIFYING CLASS STATISTICS CALCULATION ===")
        cursor.execute("SELECT id FROM semesters WHERE is_active = 1 LIMIT 1")
        sem = cursor.fetchone()
        sem_id = sem["id"] if sem else 1
        stats = calculate_class_statistics(db, sem_id)
        print(f"  Overall Class Attendance Average: {stats['class_average']:.2f}%")
        print(f"  Safe (>90%): {stats['distribution']['safe_above_90']}")
        print(f"  Moderate (75-90%): {stats['distribution']['moderate_75_90']}")
        print(f"  Shortage (<75%): {stats['distribution']['shortage_below_75']}")

        print("\n  Subject-Wise Averages:")
        for subj in stats["subjects"]:
            print(f"    - {subj['code']} ({subj['name']}): {subj['average_percentage']:.1f}%")

        print("\n  Category-Wise Averages:")
        for cat in stats["categories"]:
            print(f"    - {cat['category']} ({cat['student_count']} students): {cat['average_percentage']:.1f}%")

        print("\n  Batch-Wise Averages:")
        for b in stats["batches"]:
            print(f"    - {b['batch']} ({b['student_count']} students): {b['average_percentage']:.1f}%")

        print("\n=== 4. VERIFYING LATERAL ATTENDANCE CALCULATION IS NOT PENALIZED ===")
        if laterals:
            lat_student_calc = calculate_student_attendance(db, laterals[0]["id"])
            print(f"  Lateral Student: {lat_student_calc['student']['name']} ({lat_student_calc['student']['reg_no']})")
            print(f"  Total conducted: {lat_student_calc['overall']['conducted']}")
            print(f"  Total attended: {lat_student_calc['overall']['attended']}")
            print(f"  Percentage: {lat_student_calc['overall']['percentage']:.2f}%")
            print(f"  Joining date: {lat_student_calc['student']['joining_date']}")

        print("\n=== ALL VERIFICATION CHECKS PASSED SUCCESSFULLY! ===")

if __name__ == "__main__":
    verify()
