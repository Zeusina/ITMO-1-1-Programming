from csv import DictReader
from datetime import date, datetime
from io import StringIO
from sys import getsizeof

import pytest
from course_tracker.context_managers import UndoManager
from course_tracker.exceptions import DuplicateLabError, DuplicateStudentError
from course_tracker.import_export import (
    COURSE_FIELDS,
    course_csv_rows,
    import_student_rows,
    import_submission_rows,
    write_to_csv,
)
from course_tracker.memory import MemoryProfiler
from course_tracker.models import Course, Lab, SortBy, Student, SubmissionStatus
from course_tracker.services import ReportService
from course_tracker.snapshots import Snapshot
from course_tracker.storage import course_from_dict, course_to_dict


def test_course_identifiers_ignore_case():
    """Проверяет работу с ID без учета регистра."""
    course = Course()
    student = Student(" S001 ", "Анна", "P3120")
    lab = Lab(" LAB_01 ", "Типы", 100, date(2026, 10, 15), {"python"})
    course.add_student(student)
    course.add_lab(lab)

    assert course.get_student(" S001 ") is student
    assert course.get_lab(" LAB_01 ") is lab
    submission = course.submit(" LAB_01 ", " S001 ", 50)
    assert course.get_submission("Lab_01", "s001", 1) is submission

    with pytest.raises(DuplicateStudentError):
        course.add_student(Student("s001", "Другое имя", "P3120"))
    with pytest.raises(DuplicateLabError):
        course.add_lab(Lab("lab_01", "Другая", 100, date(2026, 10, 15), {"python"}))


def test_duplicate_student_registration_is_rejected():
    """Проверяет запрет повторной регистрации."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))

    with pytest.raises(DuplicateStudentError):
        course.add_student(Student("s001", "Борис", "P3121"))


def test_submission_rejects_score_outside_lab_range():
    """Проверяет границы балла попытки."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))

    with pytest.raises(ValueError):
        course.submit("lab_01", "s001", -1)
    with pytest.raises(ValueError):
        course.submit("lab_01", "s001", 101)


def test_multiple_accepted_attempts_best_and_average():
    """Проверяет лучший и средний баллы попыток."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    first = course.submit("lab_01", "s001", 60)
    second = course.submit("lab_01", "s001", 80)
    course.set_submission_status("s001", "lab_01", first.attempt, SubmissionStatus.ACCEPTED)
    course.set_submission_status("s001", "lab_01", second.attempt, SubmissionStatus.ACCEPTED)

    assert first.attempt == 1
    assert second.attempt == 2
    assert course.best_score("s001", "lab_01") == 80
    assert course.average_score("s001") == pytest.approx(70)


def test_course_get_submissions_returns_all_attempts():
    """Проверяет получение всех попыток курса."""
    course = Course()
    assert course.list_submissions() == ()

    course.add_student(Student("s002", "Борис", "P3121"))
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    boris_attempt = course.submit("lab_01", "s002", 50)
    anna_attempt = course.submit("lab_01", "s001", 80)
    course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.ACCEPTED)
    course.set_student_active("s002", False)

    submissions = course.list_submissions()

    assert submissions == (anna_attempt, boris_attempt)
    assert submissions[0].status == SubmissionStatus.ACCEPTED
    assert submissions[1].status == SubmissionStatus.SUBMITTED
    course.set_student_active("s002", True)
    course.submit("lab_01", "s002", 60)
    assert len(submissions) == 2
    assert len(course.list_submissions()) == 3


def test_missing_labs_requires_accepted_attempt():
    """Проверяет список работ без принятой попытки."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    first_lab = Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"})
    second_lab = Lab("lab_02", "Функции", 100, date(2026, 10, 15), {"python"})
    course.add_lab(first_lab)
    course.add_lab(second_lab)
    course.submit("lab_01", "s001", 80)
    course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.ACCEPTED)
    course.submit("lab_02", "s001", 50)

    assert course.missing_labs("s001") == [second_lab]


def test_student_report_with_rejected_attempt():
    """Проверяет отчет с отклоненной попыткой."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    lab = Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"})
    course.add_lab(lab)
    course.submit("lab_01", "s001", 80)
    course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.REJECTED)

    report = ReportService(course).student_report("s001")

    assert report["attempt_count"] == 1
    assert report["average_score"] == 0
    assert report["lab_results"] == {}
    assert report["missing_labs"] == [lab]
    assert report["progress"] == "0/1"


def test_student_report_uses_only_accepted_scores():
    """Проверяет учет только принятых результатов."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.add_lab(Lab("lab_02", "Функции", 100, date(2026, 10, 15), {"python"}))
    for score, status in [
        (60, SubmissionStatus.ACCEPTED),
        (80, SubmissionStatus.ACCEPTED),
        (100, SubmissionStatus.REJECTED),
    ]:
        submission = course.submit("lab_01", "s001", score)
        course.set_submission_status("s001", "lab_01", submission.attempt, status)
    course.submit("lab_02", "s001", 50)

    report = ReportService(course).student_report("s001")

    assert report["attempt_count"] == 4
    assert report["average_score"] == pytest.approx(70)
    assert report["lab_results"] == {"lab_01": "80/100"}
    assert [lab.id for lab in report["missing_labs"]] == ["lab_02"]
    assert report["progress"] == "1/2"


def test_lab_report_without_accepted_submissions():
    """Проверяет отчет без принятых попыток."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.submit("lab_01", "s001", 90)
    course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.REJECTED)

    report = ReportService(course).lab_report("lab_01")

    assert report["name"] == "Типы"
    assert report["accepted_submissions_count"] == 0
    assert report["student_count"] == 0
    assert report["max_result"] == 0
    assert report["average_result"] == 0
    assert report["score_distribution"] == {
        "0-<25%": 0,
        "25-<50%": 0,
        "50-<75%": 0,
        "75-100%": 0,
    }


def test_lab_report_distribution_and_accepted_scores():
    """Проверяет распределение принятых результатов."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_student(Student("s002", "Борис", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 200, date(2026, 10, 15), {"python"}))
    course.add_lab(Lab("lab_02", "Функции", 100, date(2026, 10, 15), {"python"}))
    for score in [0, 50, 100, 150, 200]:
        submission = course.submit("lab_01", "s001", score)
        course.set_submission_status(
            "s001", "lab_01", submission.attempt, SubmissionStatus.ACCEPTED
        )
    course.submit("lab_01", "s002", 200)
    course.set_submission_status("s002", "lab_01", 1, SubmissionStatus.REJECTED)
    course.submit("lab_02", "s002", 100)
    course.set_submission_status("s002", "lab_02", 1, SubmissionStatus.ACCEPTED)

    report = ReportService(course).lab_report("lab_01")

    assert report["accepted_submissions_count"] == 5
    assert report["student_count"] == 1
    assert report["max_result"] == 200
    assert report["average_result"] == pytest.approx(100)
    assert report["score_distribution"] == {
        "0-<25%": 1,
        "25-<50%": 1,
        "50-<75%": 1,
        "75-100%": 2,
    }


def test_reports_reject_unknown_student_or_lab():
    """Проверяет отчеты для неизвестного студента или работы."""
    reports = ReportService(Course())

    with pytest.raises(ValueError):
        reports.student_report("unknown")
    with pytest.raises(ValueError):
        reports.lab_report("unknown")


def test_missing_report_includes_rejected_and_inactive_students():
    """Проверяет несданные работы неактивных студентов."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_student(Student("s002", "Борис", "P3120"))
    course.add_student(Student("s003", "Вера", "P3120"))
    lab = Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"})
    course.add_lab(lab)
    course.submit("lab_01", "s001", 50)
    course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.REJECTED)
    course.submit("lab_01", "s002", 80)
    course.set_submission_status("s002", "lab_01", 1, SubmissionStatus.ACCEPTED)
    course.set_student_active("s003", False)

    report = ReportService(course).missing_report()

    assert report == {"Анна (s001)": [lab], "Вера (s003)": [lab]}


def test_missing_report_is_empty_when_all_labs_accepted():
    """Проверяет отчет при отсутствии несданных работ."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.submit("lab_01", "s001", 80)
    course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.ACCEPTED)

    assert ReportService(course).missing_report() == {}


def test_top_students_uses_accepted_scores_and_limits_results():
    """Проверяет рейтинг по принятым баллам и его лимит."""
    course = Course()
    anna = Student("s001", "Анна", "P3120")
    boris = Student("s002", "Борис", "P3120")
    vera = Student("s003", "Вера", "P3120")
    for student in (anna, boris, vera):
        course.add_student(student)
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.submit("lab_01", "s001", 60)
    course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.ACCEPTED)
    course.submit("lab_01", "s001", 100)
    course.set_submission_status("s001", "lab_01", 2, SubmissionStatus.REJECTED)
    course.submit("lab_01", "s002", 80)
    course.set_submission_status("s002", "lab_01", 1, SubmissionStatus.ACCEPTED)
    course.set_student_active("s003", False)

    assert course.top_students(2) == [boris, anna]
    assert course.top_students(5) == [boris, anna, vera]
    assert vera.average_score == 0


def test_top_students_includes_ties():
    """Проверяет включение студентов с равными баллами."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_student(Student("s002", "Борис", "P3120"))

    assert len(course.top_students(1)) == 2


def test_top_students_includes_only_ties_at_cutoff():
    """Проверяет равные баллы на границе рейтинга."""
    course = Course()
    for student_id in ("s001", "s002", "s003", "s004"):
        course.add_student(Student(student_id, student_id, "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    for student_id, score in (("s001", 100), ("s002", 70), ("s003", 70), ("s004", 20)):
        course.submit("lab_01", student_id, score)
        course.set_submission_status(student_id, "lab_01", 1, SubmissionStatus.ACCEPTED)

    assert [student.id for student in course.top_students(2)] == ["s001", "s002", "s003"]


def test_top_students_rejects_non_positive_limit():
    """Проверяет ограничение лимита рейтинга."""
    course = Course()

    with pytest.raises(ValueError):
        course.top_students(0)
    with pytest.raises(ValueError):
        course.top_students(-1)


def test_group_report_covers_all_students_and_accepted_attempts():
    """Проверяет групповой отчет и принятые попытки."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_student(Student("s002", "Борис", "P3121"))
    course.add_student(Student("s003", "Вера", "P3121"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.submit("lab_01", "s001", 100)
    course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.ACCEPTED)
    for score in (60, 60, 60):
        submission = course.submit("lab_01", "s002", score)
        course.set_submission_status(
            "s002", "lab_01", submission.attempt, SubmissionStatus.ACCEPTED
        )
    course.submit("lab_01", "s002", 0)
    course.set_submission_status("s002", "lab_01", 4, SubmissionStatus.REJECTED)
    course.set_student_active("s002", False)

    report = ReportService(course).group_report()

    assert report["student_count"] == 3
    assert report["group_counts"] == {"P3120": 1, "P3121": 2}
    assert report["average_score"] == pytest.approx(70)


def test_group_report_for_empty_course():
    """Проверяет групповой отчет для пустого курса."""
    report = ReportService(Course()).group_report()

    assert report["student_count"] == 0
    assert report["group_counts"] == {}
    assert report["average_score"] == 0


def test_list_students_sorting():
    """Проверяет сортировку студентов."""
    course = Course()
    assert course.list_students() == ()
    course.add_student(Student("s002", "Анна", "P3121"))
    course.add_student(Student("s001", "Борис", "P3120"))

    assert isinstance(course.list_students(), tuple)

    assert [student.id for student in course.list_students(SortBy.NAME)] == [
        "s002",
        "s001",
    ]
    assert [student.id for student in course.list_students(SortBy.GROUP)] == [
        "s001",
        "s002",
    ]
    assert [student.id for student in course.list_students(SortBy.ID)] == [
        "s001",
        "s002",
    ]


def test_search_students_and_labs_ignores_case():
    """Проверяет поиск студентов и работ без учета регистра."""
    course = Course()
    anna = Student("s001", "Анна Смирнова", "P3120")
    course.add_student(anna)
    course.add_student(Student("s002", "Борис Иванов", "P3121"))
    lab = Lab(
        "lab_01", "Базовые типы", 100, date(2026, 10, 15),
        {"Python"}, "Работа со строками",
    )
    course.add_lab(lab)

    assert course.search_students(" СМИР ") == [anna]
    assert course.search_students("не найден") == []
    assert course.search_labs("ТИПЫ") == [lab]
    assert course.search_labs("СТРОКАМИ") == [lab]
    assert course.search_labs("PYTHON") == [lab]
    assert course.search_labs("не найден") == []


def test_history_supports_repeated_and_independent_iteration():
    """Проверяет повторный и независимый обход истории."""
    course = Course()
    student = Student("s001", "Анна", "P3120")
    course.add_student(student)
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    first_attempt = course.submit("lab_01", "s001", 50)
    second_attempt = course.submit("lab_01", "s001", 80)

    first = course.student_history("s001")
    second = course.student_history("s001")
    assert next(first) is first_attempt
    assert next(second) is first_attempt
    assert list(first) == [second_attempt]
    assert list(second) == [second_attempt]
    assert list(course.student_history("s001")) == [first_attempt, second_attempt]
    assert list(student) == [first_attempt, second_attempt]
    assert list(student) == [first_attempt, second_attempt]
    assert len(student) == 2
    assert len(course) == 1
    assert student in course


def test_memory_profiler_measures_internal_collections():
    """Проверяет размеры внутренних коллекций."""
    course = Course()
    anna = Student("s001", "Анна", "P3120")
    boris = Student("s002", "Борис", "P3120")
    course.add_student(anna)
    course.add_student(boris)
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.submit("lab_01", "s001", 80)

    report = MemoryProfiler(course, ReportService(course)).get_current_memory()

    assert report["student_count"] == 2
    assert report["lab_count"] == 1
    assert report["attempt_count"] == 1
    assert report["student_dict_size"] == getsizeof(course._Course__students)
    assert report["lab_dict_size"] == getsizeof(course._Course__labs)
    assert report["submission_lists_size"] == (
        getsizeof(anna._Student__submissions) + getsizeof(boris._Student__submissions)
    )


def test_memory_profiler_for_empty_course():
    """Проверяет измерение памяти пустого курса."""
    course = Course()
    report = MemoryProfiler(course, ReportService(course)).get_current_memory()

    assert report["student_count"] == 0
    assert report["lab_count"] == 0
    assert report["attempt_count"] == 0
    assert report["submission_lists_size"] == 0


def test_memory_profile_counts_reports_for_list_and_generator():
    """Проверяет количество отчетов списка и генератора."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_student(Student("s002", "Борис", "P3121"))
    reports = ReportService(course)

    first = reports.iter_student_reports()
    second = reports.iter_student_reports()
    assert next(first)["name"] == "Анна"
    assert next(second)["name"] == "Анна"
    assert len(list(first)) == 1
    assert len(list(second)) == 1

    profile = MemoryProfiler(course, reports).profile_reports()

    assert profile["list_count"] == 2
    assert profile["generator_count"] == 2
    assert profile["list_peak_size"] >= 0
    assert profile["generator_peak_size"] >= 0


def test_memory_profile_for_empty_course():
    """Проверяет профилирование отчетов пустого курса."""
    course = Course()
    profile = MemoryProfiler(course, ReportService(course)).profile_reports()

    assert profile["list_count"] == 0
    assert profile["generator_count"] == 0
    assert profile["list_peak_size"] >= 0
    assert profile["generator_peak_size"] >= 0


def test_restore_course_from_dict():
    """Проверяет восстановление курса из словаря."""
    data = {
        "students": [
            {
                "id": "s001",
                "name": "Анна",
                "group": "P3120",
                "registration_date": "2026-09-01",
                "active": False,
            }
        ],
        "labs": [
            {
                "id": "lab_01",
                "name": "Типы",
                "description": "",
                "max_score": 100,
                "deadline": "2026-10-15",
                "tags": ["python"],
            }
        ],
        "submissions": [
            {
                "student_id": "s001",
                "lab_id": "lab_01",
                "attempt": 3,
                "score": 80,
                "date": "2026-10-10T12:30:00",
                "comment": "Попытка",
                "status": "accepted",
            }
        ],
    }

    course = course_from_dict(data)
    student = course.get_student("s001")
    submission = course.get_submission("lab_01", "s001", 3)

    assert student.active is False
    assert student.registration_date == date(2026, 9, 1)
    assert course.get_lab("lab_01").deadline == date(2026, 10, 15)
    assert submission.date == datetime(2026, 10, 10, 12, 30)
    assert submission.status == SubmissionStatus.ACCEPTED
    assert submission.comment == "Попытка"
    course.set_student_active("s001", True)
    assert course.submit("lab_01", "s001", 90).attempt == 4


def test_restore_rejects_duplicate_attempts():
    """Проверяет отклонение повторных номеров попыток."""
    data = {
        "students": [
            {
                "id": "s001",
                "name": "Анна",
                "group": "P3120",
                "registration_date": "2026-09-01",
                "active": True,
            }
        ],
        "labs": [
            {
                "id": "lab_01",
                "name": "Типы",
                "description": "",
                "max_score": 100,
                "deadline": "2026-10-15",
                "tags": ["python"],
            }
        ],
        "submissions": [],
    }
    attempt = {
        "student_id": "s001",
        "lab_id": "lab_01",
        "attempt": 1,
        "score": 80,
        "date": "2026-10-10T12:30:00",
        "comment": "",
        "status": "submitted",
    }
    data["submissions"] = [attempt, attempt]

    with pytest.raises(ValueError):
        course_from_dict(data)


def test_snapshot_is_independent_and_can_be_restored_again():
    """Проверяет независимость и повторное восстановление снимка."""
    course = Course()
    student = Student("s001", "Анна", "P3120")
    course.add_student(student)
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.submit("lab_01", "s001", 80)
    snapshot = Snapshot()
    snapshot.create(course)

    course.set_student_active("s001", False)
    course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.ACCEPTED)
    course.get_lab("lab_01").tags.add("новый")
    restored = snapshot.restore()

    assert restored.get_student("s001").active is True
    assert (
        restored.get_submission("lab_01", "s001", 1).status
        == SubmissionStatus.SUBMITTED
    )
    assert restored.get_lab("lab_01").tags == {"python"}
    restored.set_student_active("s001", False)
    assert snapshot.restore().get_student("s001").active is True


def test_snapshot_requires_creation():
    """Проверяет восстановление без созданного снимка."""
    with pytest.raises(ValueError):
        Snapshot().restore()


def test_course_dict_round_trip():
    """Проверяет преобразование курса в словарь и обратно."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.submit("lab_01", "s001", 80)

    data = course_to_dict(course)

    assert course_to_dict(course_from_dict(data)) == data


def test_undo_restores_changes_and_keeps_report_service_connected():
    """Проверяет отмену изменений и связь с отчетами."""
    course = Course()
    reports = ReportService(course)
    history = UndoManager(course)
    with history:
        course.add_student(Student("s001", "Анна", "P3120"))
    with history:
        course.add_student(Student("s002", "Борис", "P3120"))

    history.undo()
    assert reports.group_report()["student_count"] == 1
    assert course.get_student("s001").name == "Анна"
    history.undo()
    assert reports.group_report()["student_count"] == 0
    with pytest.raises(ValueError):
        history.undo()


def test_undo_ignores_noop_and_rolls_back_failed_changes():
    """Проверяет откат ошибки и пропуск изменений без результата."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    history = UndoManager(course)
    with history:
        course.set_student_active("s001", True)

    def failing_change():
        course.set_student_active("s001", False)
        raise ValueError("Ошибка")

    with pytest.raises(ValueError), history:
        failing_change()
    assert course.get_student("s001").active is True
    with pytest.raises(ValueError):
        history.undo()


def test_undo_manager_rejects_nested_contexts_and_remains_usable():
    """Проверяет запрет вложенных транзакций."""
    course = Course()
    history = UndoManager(course)

    with pytest.raises(RuntimeError), history:
        course.add_student(Student("s001", "Анна", "P3120"))
        with history:
            pass

    assert len(course) == 0
    with history:
        course.add_student(Student("s002", "Борис", "P3120"))
    history.undo()
    assert len(course) == 0


def test_undo_restores_status_and_snapshot_restore():
    """Проверяет отмену изменения статуса и восстановления снимка."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.submit("lab_01", "s001", 80)
    snapshot = Snapshot()
    snapshot.create(course)
    history = UndoManager(course)
    with history:
        course.set_submission_status("s001", "lab_01", 1, SubmissionStatus.ACCEPTED)
    with history:
        course.replace_state(snapshot.restore())
    assert (
        course.get_submission("lab_01", "s001", 1).status == SubmissionStatus.SUBMITTED
    )
    history.undo()
    assert (
        course.get_submission("lab_01", "s001", 1).status == SubmissionStatus.ACCEPTED
    )
    history.undo()
    assert (
        course.get_submission("lab_01", "s001", 1).status == SubmissionStatus.SUBMITTED
    )


def test_import_students_continues_after_invalid_rows():
    """Проверяет продолжение импорта после некорректных строк."""
    course = Course()
    reader = DictReader(
        StringIO(
            "id,name,group,active,registration_date\n"
            "s001,Анна,P3120,False,2026-09-01\n"
            "s001,Повтор,P3120,True,2026-09-01\n"
            "s002,,P3120,True,2026-09-01\n"
            "s003,Вера,P3120,maybe,2026-09-01\n"
            "s004,Иван,P3120,True,неверно\n"
            "s005,Ольга,P3121,True,2026-09-02\n"
        )
    )

    result = import_student_rows(course, reader)

    assert result["accepted"] == 2
    assert result["rejected"] == 4
    assert [error["line"] for error in result["errors"]] == [3, 4, 5, 6]
    assert course.get_student("s001").active is False
    assert course.get_student("s001").registration_date == date(2026, 9, 1)
    assert course.get_student("s005").active is True


def test_import_students_with_minimal_fields():
    """Проверяет импорт студента с обязательными полями."""
    course = Course()
    reader = DictReader(StringIO("id,name,group\ns001,Анна,P3120\n"))

    result = import_student_rows(course, reader)

    assert result == {"accepted": 1, "rejected": 0, "errors": []}
    assert course.get_student("s001").active is True


def test_import_students_rejects_bad_headers_and_rows():
    """Проверяет некорректные заголовки и строки студентов."""
    with pytest.raises(ValueError):
        import_student_rows(Course(), DictReader(StringIO("id,name\ns001,Анна\n")))
    with pytest.raises(ValueError):
        import_student_rows(Course(), DictReader(StringIO("id,id,name,group\n")))
    course = Course()
    result = import_student_rows(
        course, DictReader(StringIO("id,name,group\ns001,Анна\ns002,Вера,P3120\n"))
    )
    assert result["rejected"] == 1
    assert result["accepted"] == 1
    assert course.get_student("s002").name == "Вера"


def test_empty_csv_requires_fieldnames():
    """Проверяет необходимость заголовков для пустого CSV."""
    with pytest.raises(ValueError):
        write_to_csv([], "unused.csv")


def test_import_submissions_keeps_history_and_reports_bad_rows():
    """Проверяет импорт истории и отклонение неверных строк."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python"}))
    course.set_student_active("s001", False)
    reader = DictReader(
        StringIO(
            "student_id,lab_id,attempt,score,date,comment,status\n"
            "s001,lab_01,3,80,2026-10-10T12:30:00,История,accepted\n"
            "s001,lab_01,3,50,2026-10-10T12:30:00,,submitted\n"
            "s001,lab_01,4,nan,2026-10-10T12:30:00,,submitted\n"
            "s002,lab_01,1,50,2026-10-10T12:30:00,,submitted\n"
            "s001,lab_01,4,50,2026-10-10T12:30:00,,unknown\n"
            "s001,lab_01,4,101,2026-10-10T12:30:00,,submitted\n"
            "s001,lab_01,4,0,2026-10-11T12:30:00,,rejected\n"
        )
    )
    history = UndoManager(course)

    with history:
        result = import_submission_rows(course, reader)

    assert result["accepted"] == 2
    assert result["rejected"] == 5
    assert [error["line"] for error in result["errors"]] == [3, 4, 5, 6, 7]
    attempt = course.get_submission("lab_01", "s001", 3)
    assert attempt.status == SubmissionStatus.ACCEPTED
    assert attempt.date == datetime(2026, 10, 10, 12, 30)
    assert attempt.comment == "История"
    history.undo()
    assert course.get_student("s001").submissions == ()
    assert course.get_student("s001").active is False


def test_import_submissions_rejects_bad_headers():
    """Проверяет некорректные заголовки попыток."""
    with pytest.raises(ValueError):
        import_submission_rows(Course(), DictReader(StringIO("student_id,lab_id\n")))


def test_course_csv_rows_include_all_entities_and_fields():
    """Проверяет строки CSV для всех сущностей курса."""
    course = Course()
    course.add_student(Student("s001", "Анна", "P3120"))
    course.add_lab(Lab("lab_01", "Типы", 100, date(2026, 10, 15), {"python", "types"}))
    course.submit("lab_01", "s001", 80, "Попытка")

    rows = course_csv_rows(course)

    assert [row["type"] for row in rows] == ["student", "lab", "submission"]
    assert all(set(row).issubset(COURSE_FIELDS) for row in rows)
    assert rows[0]["id"] == "s001"
    assert rows[1]["tags"] == '["python", "types"]'
    assert rows[2]["comment"] == "Попытка"
    assert rows[2]["status"] == "submitted"
    assert course_csv_rows(Course()) == []
