import os
from datetime import date, datetime
from json import dump, load
from logging import getLogger
from pathlib import Path

from .models import Course, Lab, Student, Submission, SubmissionStatus

logger = getLogger(__name__)


def course_from_dict(data: dict) -> Course:
    """Восстанавливает курс из данных JSON."""
    course = Course()

    for item in data["students"]:
        student = Student(item["id"], item["name"], item["group"])
        student.registration_date = date.fromisoformat(item["registration_date"])
        student.active = item["active"]
        course.add_student(student)

    for item in data["labs"]:
        lab = Lab(
            id=item["id"],
            name=item["name"],
            max_score=item["max_score"],
            deadline=date.fromisoformat(item["deadline"]),
            tags=set(item["tags"]),
            description=item["description"],
        )
        course.add_lab(lab)

    for item in data["submissions"]:
        submission = Submission(
            student_id=item["student_id"],
            lab_id=item["lab_id"],
            attempt=item["attempt"],
            score=item["score"],
            date=datetime.fromisoformat(item["date"]),
            comment=item["comment"],
            status=SubmissionStatus[item["status"].upper()],
        )
        course.restore_submission(submission)

    return course


def load_course(path: str) -> Course:
    """Загружает курс из JSON или создает пустой, если файла нет."""
    path = Path(path)
    try:
        with path.open("r", encoding="utf-8") as f:
            data = load(f)
    except FileNotFoundError:
        logger.info("Файл курса %s не найден, создан пустой курс", path)
        return Course()
    course = course_from_dict(data)
    logger.info("Курс загружен из %s", path)
    return course


def course_to_dict(course: Course) -> dict:
    """Преобразует курс в данные для сохранения."""
    save = {}
    save["students"] = []
    save["submissions"] = []
    for student in course.list_students():
        save["students"].append(
            {
                "id": student.id,
                "name": student.name,
                "group": student.group,
                "registration_date": student.registration_date.isoformat(),
                "active": student.active,
            }
        )
    for submission in course.list_submissions():
        save["submissions"].append(
            {
                "student_id": submission.student_id,
                "lab_id": submission.lab_id,
                "attempt": submission.attempt,
                "score": submission.score,
                "date": submission.date.isoformat(),
                "comment": submission.comment,
                "status": submission.status.name.lower(),
            }
        )
    save["labs"] = []
    for lab in course.list_labs():
        save["labs"].append(
            {
                "id": lab.id,
                "name": lab.name,
                "description": lab.description,
                "max_score": lab.max_score,
                "deadline": lab.deadline.isoformat(),
                "tags": list(lab.tags),
            }
        )

    return save


def save_course(course: Course, path: str):
    """Записывает курс в JSON-файл."""
    save = course_to_dict(course)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = Path(f"{path}.tmp")
    try:
        with tmp_path.open("w", encoding="utf-8") as f:
            dump(save, f, ensure_ascii=False, indent=4)
        os.replace(tmp_path, path)
        logger.info("Курс сохранен в %s", path)
    except (OSError, TypeError):
        logger.exception("Не удалось сохранить курс в %s", path)
        tmp_path.unlink(missing_ok=True)
        raise
