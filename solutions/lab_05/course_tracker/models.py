"""Модели студентов, работ, попыток и курса."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from logging import getLogger
from sys import getsizeof

from .exceptions import DuplicateLabError, DuplicateStudentError, NotAllowedError

logger = getLogger(__name__)


def normalize_id(value: str) -> str:
    """Убирает пробелы по краям и приводит идентификатор к нижнему регистру."""
    return value.strip().lower()


class SubmissionStatus(Enum):
    """Статусы попытки сдачи."""

    SUBMITTED = 1
    ACCEPTED = 2
    REJECTED = 3


class SortBy(Enum):
    """Поля сортировки студентов."""

    NAME = 1
    GROUP = 2
    ID = 3


@dataclass
class Submission:
    """Результат одной попытки сдачи лабораторной работы."""

    student_id: str
    lab_id: str
    attempt: int
    score: float
    comment: str = ""
    date: datetime = None
    status: SubmissionStatus = SubmissionStatus.SUBMITTED

    def __post_init__(self):
        """Проверяет идентификаторы, номер попытки и границы балла."""
        self.student_id = normalize_id(self.student_id)
        self.lab_id = normalize_id(self.lab_id)
        if not self.student_id or not self.lab_id:
            raise ValueError("Идентификаторы должны быть непустыми")
        if self.attempt <= 0:
            raise ValueError("Номер попытки должен быть положительным")
        if self.score < 0:
            raise ValueError("Результат должен быть неотрицательным")
        if not self.date:
            self.date = datetime.now()

    def __eq__(self, value: "Submission"):
        """Сравнивает идентификаторы, номер, балл и комментарий."""
        return bool(
            self.student_id == value.student_id
            and self.lab_id == value.lab_id
            and self.attempt == value.attempt
            and self.score == value.score
            and self.comment == value.comment
        )


class Student:
    """Студент и его попытки сдачи лабораторных работ."""

    def __init__(self, student_id: str, name: str, group: str):
        """Создает студента с идентификатором и непустым именем."""
        if not name.strip():
            raise ValueError("Имя студента не должно быть пустым")
        self.check_id(student_id)

        self.id = normalize_id(student_id)
        self.name = name.strip()
        self.__submissions: list[Submission] = []
        self.registration_date = date.today()
        self.group = group
        self.active = True

    def add_submission(self, submission: Submission):
        """Добавляет попытку в историю студента."""
        self.__submissions.append(submission)

    def trace_submissions_size(self) -> int:
        """Возвращает размер внутреннего списка попыток без вложенных объектов."""
        return getsizeof(self.__submissions)

    def get_submissions(self, lab_id: str):
        """Возвращает попытки по лабораторной работе."""
        lab_id = normalize_id(lab_id)
        return tuple(
            submission for submission in self.submissions if submission.lab_id == lab_id
        )

    def get_accepted_submissions(self, lab_id: str) -> tuple[Submission]:
        """Возвращает принятые попытки по работе."""
        lab_id = normalize_id(lab_id)
        return tuple(
            submission
            for submission in self.submissions
            if submission.status == SubmissionStatus.ACCEPTED
            and submission.lab_id == lab_id
        )

    @property
    def submissions(self) -> tuple[Submission]:
        """Возвращает кортеж попыток без доступа к внутреннему списку."""
        return tuple(self.__submissions)

    @property
    def sorted_submissions(self) -> list[Submission]:
        """Возвращает копию попыток, отсортированную по номеру и баллу."""
        return sorted(self.__submissions, key=lambda x: (x.attempt, x.score))

    @property
    def average_score(self) -> float:
        """Вычисляет средний балл принятых попыток."""

        accepted_labs = [
            i.score for i in self.__submissions if i.status == SubmissionStatus.ACCEPTED
        ]
        if not accepted_labs:
            return 0.0

        return sum(accepted_labs) / len(accepted_labs)

    def best_score(self, laboratory_id: str) -> float:
        """Возвращает лучший принятый балл по работе."""
        laboratory_id = normalize_id(laboratory_id)
        return max(
            (
                i.score
                for i in self.__submissions
                if i.status == SubmissionStatus.ACCEPTED and i.lab_id == laboratory_id
            ),
            default=0,
        )

    def __iter__(self):
        """Возвращает итератор попыток."""
        return iter(self.__submissions)

    def __len__(self):
        """Возвращает число попыток."""
        return len(self.__submissions)

    def __str__(self):
        """Возвращает краткое описание студента."""
        return f"Студент {self.name} - {len(self)} попыток, средний балл: {self.average_score}"

    def __repr__(self):
        """Возвращает представление студента для отладки."""
        return f"Student(id={self.id},name={self.name},submissions:{self.submissions})"

    @staticmethod
    def from_full_name(student_id: str, full_name: str, group: str):
        """Создает студента, используя полное имя."""
        return Student(student_id=student_id, name=full_name, group=group)

    @staticmethod
    def check_id(student_id: str):
        """Проверяет тип, пустоту и пробелы в идентификаторе."""
        if type(student_id) is not str:
            raise TypeError("id должен быть строкой")
        student_id_strip = student_id.strip()
        if not student_id_strip:
            raise ValueError("id не может быть пустым")
        if " " in student_id_strip:
            raise ValueError("id не может содержать пробелов")


@dataclass
class Lab:
    """Лабораторная работа курса."""

    id: str
    name: str
    max_score: int
    deadline: date
    tags: set[str]
    description: str = ""

    def __post_init__(self):
        """Проверяет поля и нормализует идентификатор и теги."""
        if not self.id.strip():
            raise ValueError("Идентификатор лабораторной не должен быть пустым")
        self.id = normalize_id(self.id)
        if not self.name.strip():
            raise ValueError("Название лабораторной не должно быть пустым")

        self.description = self.description.strip()
        self.tags = {tag.strip().lower() for tag in self.tags}

        if self.max_score <= 0:
            raise ValueError("Максимальный балл должен быть положительным")

        if "" in self.tags:
            raise ValueError("Теги не должны содержать пустых значений")


# Перенесено из solutions/lab_04/task_4.py.
class Course:
    """Курс со студентами, работами и их попытками."""

    def __init__(self):
        """Создает пустой курс."""
        self.__students: dict[str, Student] = {}
        self.__labs: dict[str, Lab] = {}

    def replace_state(self, course: "Course"):
        """Заменяет состояние курса состоянием другого курса."""
        self.__students = course.__students
        self.__labs = course.__labs

    def __iter__(self):
        """Возвращает итератор студентов."""
        return iter(self.__students.values())

    def __len__(self):
        """Возвращает число студентов."""
        return len(self.__students.values())

    def trace_object_counts(self) -> dict[str, int]:
        """Возвращает число студентов, работ и попыток"""
        return {
            "student_count": len(self.__students),
            "lab_count": len(self.__labs),
            "attempt_count": sum(len(student) for student in self.__students.values()),
        }

    def trace_collection_sizes(self) -> dict[str, int]:
        """Возвращает размеры внешних коллекций курса в байтах."""
        return {
            "student_dict_size": getsizeof(self.__students),
            "lab_dict_size": getsizeof(self.__labs),
            "submission_lists_size": sum(
                student.trace_submissions_size() for student in self.__students.values()
            ),
        }

    def __contains__(self, item: Student):
        """Проверяет регистрацию студента по его идентификатору."""
        return item.id in self.__students

    def add_student(self, student: Student):
        """Регистрирует студента с уникальным идентификатором."""
        if student.id in self.__students:
            raise DuplicateStudentError(
                "Студент с таким идентификатором уже существует"
            )
        self.__students[student.id] = student
        logger.debug("Студент добавлен в курс: %s", student.id)

    def get_student(self, student_id: str):
        """Возвращает студента курса по идентификатору."""
        student_id = normalize_id(student_id)
        if student_id not in self.__students:
            raise ValueError("Студента нет на курсе")

        return self.__students[student_id]

    def set_student_active(self, student_id: str, active: bool):
        """Изменяет признак активности студента."""
        student = self.get_student(student_id)

        student.active = active
        logger.debug("Активность студента %s: %s", student.id, active)

    def list_students(self, sort_by: SortBy = SortBy.ID) -> tuple[Student, ...]:
        """Возвращает кортеж студентов с выбранной сортировкой."""
        match sort_by:
            case SortBy.NAME:
                return tuple(sorted(self.__students.values(), key=lambda x: x.name))
            case SortBy.GROUP:
                return tuple(sorted(self.__students.values(), key=lambda x: x.group))
            case SortBy.ID:
                return tuple(sorted(self.__students.values(), key=lambda x: x.id))
            case _:
                raise NotImplementedError("Этот метод сортировки еще не реализован.")

    def list_labs(self):
        """Возвращает работы, отсортированные по идентификатору."""
        return tuple(sorted(self.__labs.values(), key=lambda x: x.id))

    def list_submissions(self) -> tuple[Submission, ...]:
        """Возвращает все попытки курса в порядке студентов по ID."""
        return tuple(
            submission
            for student in self.list_students()
            for submission in student
        )

    def search_students(self, query: str) -> list[Student]:
        """Ищет студентов по имени без учета регистра."""
        query = query.strip().lower()

        res = []
        for student in self.__students.values():
            if query in student.name.lower():
                res.append(student)

        return res

    def add_lab(self, lab: Lab):
        """Добавляет работу с уникальным идентификатором."""
        if lab.id in self.__labs:
            raise DuplicateLabError("Лабораторная с таким id уже существует")

        self.__labs[lab.id] = lab
        logger.debug("Работа добавлена в курс: %s", lab.id)

    def get_lab(self, lab_id: str):
        """Возвращает работу по идентификатору."""
        lab_id = normalize_id(lab_id)
        if lab_id not in self.__labs:
            raise ValueError("Лабораторная с таким id не существует")
        return self.__labs[lab_id]

    def search_labs(self, query: str):
        """Ищет работы по названию, описанию и тегам."""
        query = query.lower().strip()

        res = []

        for lab in self.__labs.values():
            if query in lab.name.lower() or query in lab.description.lower():
                res.append(lab)
            else:
                for tag in lab.tags:
                    if query in tag:
                        res.append(lab)
                        break
        return res

    def submit(self, lab_id: str, student_id: str, score: float, comment: str = ""):
        """Добавляет сдачу студенту, зарегистрированному на курсе."""
        lab_id = normalize_id(lab_id)
        student_id = normalize_id(student_id)
        if student_id not in self.__students:
            raise ValueError("Студента нет на курсе")

        if not self.__students[student_id].active:
            raise NotAllowedError("Неактивные студенты не могут сдавать работы")

        if lab_id not in self.__labs:
            raise ValueError("Лабораторная не существует")

        if score < 0:
            raise ValueError("Количество баллов должно быть неотрицательным")

        if score > self.__labs[lab_id].max_score:
            raise ValueError(
                "Количество баллов должно быть не более максимального балла лабораторной"
            )

        submissions: list[Submission] = self.__students[student_id].get_submissions(
            lab_id
        )

        attempt = max((subm.attempt for subm in submissions), default=0) + 1
        submission = Submission(student_id, lab_id, attempt, score, comment)

        self.__students[student_id].add_submission(submission)
        logger.debug("Добавлена попытка %s по работе %s студента %s", attempt, lab_id, student_id)

        return submission

    def restore_submission(self, submission: Submission):
        """Восстанавливает историческую попытку с проверкой данных."""
        student = self.get_student(submission.student_id)
        lab = self.get_lab(submission.lab_id)
        if submission.score > lab.max_score:
            raise ValueError(
                "Количество баллов должно быть не более максимального балла лабораторной"
            )
        if any(
            item.attempt == submission.attempt
            for item in student.get_submissions(lab.id)
        ):
            raise ValueError("Попытка с таким номером уже существует")
        student.add_submission(submission)

    def get_submission(self, lab_id: str, student_id: str, attempt: int) -> Submission:
        """Возвращает попытку студента по работе и номеру."""
        student = self.get_student(student_id)

        submissions: list[Submission] = student.get_submissions(lab_id)
        if not submissions:
            raise ValueError("У студента нет попыток по лабораторной")

        filtered_submissions: tuple[Submission] = tuple(
            i for i in submissions if i.attempt == attempt
        )

        if not filtered_submissions:
            raise ValueError("Такой попытки не существует")

        return filtered_submissions[0]

    def set_submission_status(
        self,
        student_id: str,
        lab_id: str,
        attempt: int,
        status: SubmissionStatus,
        comment: str = "",
    ):
        """Изменяет статус ожидающей проверки попытки."""
        submission = self.get_submission(lab_id, student_id, attempt)

        if submission.status != SubmissionStatus.SUBMITTED:
            raise NotAllowedError(
                "Статус попытки после отклонения или принятия нельзя изменить"
            )

        submission.status = status
        if comment:
            submission.comment = comment
        logger.debug("Статус попытки %s по работе %s студента %s: %s", attempt, lab_id, student_id, status.name.lower())

    def student_history(self, student_id: str) -> Iterator[Submission]:
        """Перебирает попытки студента."""
        student = self.get_student(student_id)

        yield from student

    def best_score(self, student_id: str, lab_id: str):
        """Возвращает лучший принятый балл студента по работе."""
        student = self.get_student(student_id)

        return student.best_score(lab_id)

    def average_score(self, student_id: str):
        """Возвращает средний балл принятых попыток студента."""
        student = self.get_student(student_id)

        return student.average_score

    def missing_labs(self, student_id: str) -> list[Lab]:
        """Возвращает работы без принятых попыток студента."""
        labs = []
        student = self.get_student(student_id)
        for lab in self.__labs:
            if not student.get_accepted_submissions(lab):
                labs.append(self.get_lab(lab))

        return labs

    def top_students(self, limit: int = 3):
        """Возвращает лучших студентов, включая разделивших последнее место."""
        if limit <= 0:
            raise ValueError("Лимит должен быть положительным числом")

        students = sorted(
            self.__students.values(), key=lambda x: x.average_score, reverse=True
        )
        if len(students) <= limit:
            return students
        cutoff = students[limit - 1].average_score # Находим балл последнего в списке
        return [student for student in students if student.average_score >= cutoff] # Добавляем в список всех с этим баллом
