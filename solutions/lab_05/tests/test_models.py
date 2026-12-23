from datetime import date

import pytest
from course_tracker.models import Lab, Student, Submission


def test_student_is_created():
    """Проверяет создание студента."""
    student = Student("s001", "Анна Смирнова", "P3120")

    assert student.id == "s001"
    assert student.name == "Анна Смирнова"
    assert student.group == "P3120"
    assert student.active is True


def test_student_rejects_empty_id_or_name():
    """Проверяет отклонение пустого ID или имени."""
    with pytest.raises(ValueError):
        Student("", "Анна Смирнова", "P3120")
    with pytest.raises(ValueError):
        Student("s001", " ", "P3120")


def test_lab_is_created():
    """Проверяет создание лабораторной работы."""
    lab = Lab(
        id="lab_01",
        name="Базовые типы",
        max_score=100,
        deadline=date(2026, 10, 15),
        tags={"Python", "types"},
        description="Первая работа",
    )

    assert lab.id == "lab_01"
    assert lab.name == "Базовые типы"
    assert lab.max_score == 100
    assert lab.tags == {"python", "types"}


def test_lab_rejects_non_positive_max_score():
    """Проверяет ограничение максимального балла."""
    with pytest.raises(ValueError):
        Lab(
            id="lab_01",
            name="Базовые типы",
            max_score=0,
            deadline=date(2026, 10, 15),
            tags={"python"},
        )


def test_model_identifiers_are_lowercase():
    """Проверяет нормализацию идентификаторов."""
    student = Student("S001", "Анна", "P3120")
    lab = Lab("LAB_01", "Типы", 100, date(2026, 10, 15), {"python"})
    submission = Submission("S001", "LAB_01", 1, 50)

    assert student.id == "s001"
    assert lab.id == "lab_01"
    assert submission.student_id == "s001"
    assert submission.lab_id == "lab_01"


def test_submission_rejects_invalid_identifiers_attempt_and_score():
    """Проверяет некорректные поля попытки."""
    with pytest.raises(ValueError):
        Submission("", "lab_01", 1, 50)
    with pytest.raises(ValueError):
        Submission("s001", "", 1, 50)
    with pytest.raises(ValueError):
        Submission("s001", "lab_01", 0, 50)
    with pytest.raises(ValueError):
        Submission("s001", "lab_01", 1, -1)


def test_lab_rejects_empty_fields_and_tags():
    """Проверяет пустые поля и теги работы."""
    with pytest.raises(ValueError):
        Lab(" ", "Типы", 100, date(2026, 10, 15), {"python"})
    with pytest.raises(ValueError):
        Lab("lab_01", " ", 100, date(2026, 10, 15), {"python"})
    with pytest.raises(ValueError):
        Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python", " "})
