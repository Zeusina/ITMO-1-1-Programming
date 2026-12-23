import csv
import json
import math
from datetime import date, datetime
from logging import getLogger
from pathlib import Path

from .exceptions import DuplicateStudentError
from .models import Course, Student, Submission, SubmissionStatus
from .storage import course_to_dict, save_course

logger = getLogger(__name__)

STUDENT_FIELDS = ("id", "name", "group", "active", "registration_date")
REQUIRED_STUDENT_FIELDS = {"id", "name", "group"}
SUBMISSION_FIELDS = (
    "student_id",
    "lab_id",
    "attempt",
    "score",
    "date",
    "comment",
    "status",
)
COURSE_FIELDS = (
    "type",
    "id",
    "name",
    "group",
    "active",
    "registration_date",
    "description",
    "max_score",
    "deadline",
    "tags",
    "student_id",
    "lab_id",
    "attempt",
    "score",
    "date",
    "comment",
    "status",
)


def write_to_csv(inp: list[dict], path: str, fieldnames=None):
    """Записывает строки в CSV с заголовками."""
    if not inp and fieldnames is None:
        raise ValueError("Пустой список не подлежит экспорту")
    keys = fieldnames if fieldnames is not None else inp[0].keys()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys)

        writer.writeheader()
        writer.writerows(inp)
    logger.info("CSV экспортирован в %s: записей %s", path, len(inp))


def export_students(course: Course, path: str):
    """Экспортирует студентов курса в CSV."""
    students = course.list_students()
    students_list = []
    for student in students:
        students_list.append(
            {
                "id": student.id,
                "name": student.name,
                "group": student.group,
                "active": student.active,
                "registration_date": student.registration_date.isoformat(),
            }
        )

    write_to_csv(students_list, path, STUDENT_FIELDS)


def import_student_rows(course: Course, reader: csv.DictReader) -> dict:
    """Импортирует строки студентов и возвращает число и причины ошибок."""
    if not reader.fieldnames or not REQUIRED_STUDENT_FIELDS.issubset(reader.fieldnames):
        raise ValueError("В CSV нужны заголовки id, name и group")
    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("Заголовки CSV не должны повторяться")

    result = {"accepted": 0, "rejected": 0, "errors": []}
    for row in reader:
        try:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Число полей не соответствует заголовку")
            student = Student(row["id"], row["name"], row["group"])
            if "registration_date" in row:
                student.registration_date = date.fromisoformat(
                    row["registration_date"].strip()
                )
            if "active" in row:
                active = row["active"].strip().lower()
                if active not in ("true", "false"):
                    raise ValueError("Активность должна быть true или false")
                student.active = active == "true"
            course.add_student(student)
            result["accepted"] += 1
        except (ValueError, DuplicateStudentError) as e:
            result["rejected"] += 1
            result["errors"].append({"line": reader.line_num, "reason": str(e)})
            logger.warning("Отклонена строка %s импорта студентов: %s", reader.line_num, e)
    logger.info("Импорт студентов: принято %s, отклонено %s", result["accepted"], result["rejected"])
    return result


def import_students(course: Course, path: str):
    """Импортирует студентов из CSV, пропуская некорректные строки."""
    path = Path(path)
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return import_student_rows(course, reader)


def import_submission_rows(course: Course, reader: csv.DictReader) -> dict:
    """Импортирует исторические попытки и собирает ошибки строк."""
    if not reader.fieldnames or not set(SUBMISSION_FIELDS).issubset(reader.fieldnames):
        raise ValueError("В CSV нужны заголовки: " + ", ".join(SUBMISSION_FIELDS))
    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("Заголовки CSV не должны повторяться")

    result = {"accepted": 0, "rejected": 0, "errors": []}
    for row in reader:
        try:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Число полей не соответствует заголовку")
            score = float(row["score"])
            if not math.isfinite(score):
                raise ValueError("Результат должен быть конечным числом")
            status_name = row["status"].strip().upper()
            if status_name not in SubmissionStatus.__members__:
                raise ValueError("Статус должен быть submitted, accepted или rejected")
            submission = Submission(
                student_id=row["student_id"],
                lab_id=row["lab_id"],
                attempt=int(row["attempt"]),
                score=score,
                date=datetime.fromisoformat(row["date"].strip()),
                comment=row["comment"],
                status=SubmissionStatus[status_name],
            )
            course.restore_submission(submission)
            result["accepted"] += 1
        except ValueError as e:
            result["rejected"] += 1
            result["errors"].append({"line": reader.line_num, "reason": str(e)})
            logger.warning("Отклонена строка %s импорта попыток: %s", reader.line_num, e)
    logger.info("Импорт попыток: принято %s, отклонено %s", result["accepted"], result["rejected"])
    return result


def import_submissions(course: Course, path: str) -> dict:
    """Импортирует попытки из CSV, пропуская некорректные строки."""
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        return import_submission_rows(course, csv.DictReader(f))


def course_csv_rows(course: Course) -> list[dict]:
    """Возвращает записи всех сущностей курса для общего CSV."""
    data = course_to_dict(course)
    rows = []
    for kind, key in (
        ("student", "students"),
        ("lab", "labs"),
        ("submission", "submissions"),
    ):
        for item in data[key]:
            row = {"type": kind, **item}
            if kind == "lab":
                row["tags"] = json.dumps(sorted(item["tags"]), ensure_ascii=False)
            rows.append(row)
    return rows


def export_csv(course: Course, path: str):
    """Экспортирует полное состояние курса в один CSV."""
    write_to_csv(course_csv_rows(course), path, COURSE_FIELDS)


def export_json(course: Course, path: str):
    """Экспортирует полное состояние курса в JSON."""
    save_course(course, path)
