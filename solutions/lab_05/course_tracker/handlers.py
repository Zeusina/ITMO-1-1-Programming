"""Обработчики команд консольного интерфейса."""

import csv
import logging
from datetime import date

from .context_managers import UndoManager
from .decorator import LoggerManager
from .exceptions import DuplicateLabError, DuplicateStudentError, NotAllowedError
from .import_export import export_csv, export_json, import_students, import_submissions
from .memory import MemoryProfiler
from .models import Course, Lab, SortBy, Student, SubmissionStatus
from .services import ReportService
from .snapshots import Snapshot
from .storage import save_course

HELP = """Команды:
  help - показать справку
  save - сохранить данные
  snapshot create | restore - создать или восстановить снимок
  undo - отменить последнее изменение
  memory - показать данные о памяти
  memory profile - сравнить память списка и генератора отчетов
  exit - сохранить данные и завершить работу

Студенты:
  student add ID "Имя" Группа
  student list [name|group|id] - сортировка по имени по умолчанию
  student show|activate|deactivate ID
  student search "Запрос"

Лабораторные работы:
  lab add ID "Название" Балл ГГГГ-ММ-ДД тег,тег ["Описание"]
  lab list
  lab show ID
  lab search "Запрос"

Попытки:
  submit ID_студента ID_работы Балл ["Комментарий"]
  submission accept|reject ID_студента ID_работы Номер ["Комментарий"]
  history ID_студента

Отчеты:
  report student ID_студента
  report group
  report lab ID_работы
  report missing
  top Количество - включая студентов с одинаковым результатом на границе

Импорт и экспорт:
  import students|submissions Путь
  export csv|json Путь

Примеры:
  student add s001 "Анна Смирнова" P3120
  lab add lab_01 "Базовые типы" 100 2026-10-15 python,types
  submit s001 lab_01 87.5 "Первая попытка"
  report student s001"""

logger = LoggerManager("cmd-handler")
log = logging.getLogger(__name__)

class CommandHandlers:
    """Выполняет команды и выводит результаты."""

    def __init__(self, course: Course, report_service: ReportService):
        self.course = course
        self.reports = report_service
        self.snapshot = Snapshot()
        self.undo = UndoManager(course)
        self.memory = MemoryProfiler(course, report_service)

    @logger.logger
    def memory_command(self, args):
        """Выводит количество объектов и данные о потреблении памяти."""
        if args == ["profile"]:
            profile = self.memory.profile_reports()
            print("Профиль отчетов студентов:")
            print(
                f"Список: {profile['list_count']} отчетов, пик +{profile['list_peak_size']} байт"
            )
            print(
                f"Генератор: {profile['generator_count']} отчетов, пик +{profile['generator_peak_size']} байт"
            )
            return
        if args:
            print("Формат команды: memory [profile]")
            return
        report = self.memory.get_current_memory()
        print(f"Студентов: {report['student_count']}")
        print(f"Лабораторных работ: {report['lab_count']}")
        print(f"Попыток: {report['attempt_count']}")
        print(f"Размер словаря студентов: {report['student_dict_size']} байт")
        print(f"Размер словаря работ: {report['lab_dict_size']} байт")
        print(f"Общий размер списков попыток: {report['submission_lists_size']} байт")
        print(f"Текущая память: {report['current_memory_size']} байт")
        print(f"Пиковая память: {report['peak_memory_size']} байт")

    @logger.logger
    def save(self, exit_after=False):
        """Сохраняет курс; возвращает признак успешного завершения."""
        try:
            save_course(self.course, "data/course.json")
        except (OSError, TypeError, ValueError) as e:
            log.error("Не удалось сохранить данные: %s", e)
            print(f"Не удалось сохранить данные: {e}")
            return False
        print("exit" if exit_after else "Данные сохранены")
        return exit_after

    @logger.logger
    def snapshot_command(self, args):
        match args:
            case ["create"]:
                self.snapshot.create(self.course)
                print("Снимок создан")
            case ["restore"]:
                try:
                    restored = self.snapshot.restore()
                    with self.undo:
                        self.course.replace_state(restored)
                    print("Снимок восстановлен")
                except ValueError as e:
                    log.warning("Не удалось восстановить снимок: %s", e)
                    print(e)
            case _:
                print("Формат команды: snapshot create | snapshot restore")

    @logger.logger
    def undo_command(self):
        try:
            self.undo.undo()
            print("Последнее изменение отменено")
        except ValueError as e:
            log.warning("Не удалось отменить изменение: %s", e)
            print(e)

    @logger.logger
    def import_command(self, args):
        match args:
            case [("students" | "submissions") as kind, path]:
                try:
                    importer = (
                        import_students if kind == "students" else import_submissions
                    )
                    with self.undo:
                        result = importer(self.course, path)
                    print(
                        f"Импорт завершен: принято {result['accepted']}, отклонено {result['rejected']}"
                    )
                    for error in result["errors"]:
                        print(f"Строка {error['line']}: {error['reason']}")
                except (OSError, ValueError, csv.Error) as e:
                    log.error("Не удалось импортировать данные: %s", e)
                    print(f"Не удалось импортировать данные: {e}")
            case _:
                print("Формат команды: import students|submissions Путь")

    @logger.logger
    def export_command(self, args):
        match args:
            case [("csv" | "json") as kind, path]:
                try:
                    exporter = export_csv if kind == "csv" else export_json
                    exporter(self.course, path)
                    print("Данные экспортированы")
                except (OSError, TypeError, ValueError, csv.Error) as e:
                    log.error("Не удалось экспортировать данные: %s", e)
                    print(f"Не удалось экспортировать данные: {e}")
            case ["csv", *_]:
                print("Формат команды: export csv Путь")
            case ["json", *_]:
                print("Формат команды: export json Путь")
            case _:
                print("Неизвестная команда")

    @logger.logger
    def lab_command(self, args):
        match args:
            case ["add", lab_id, name, max_score, deadline_date, tags, *extra] if (
                len(extra) <= 1
            ):
                try:
                    deadline = date.strptime(deadline_date, "%Y-%m-%d")
                except ValueError:
                    print("Дата должна быть в формате ГГГГ-ММ-ДД")
                    return
                try:
                    max_score = int(max_score)
                except ValueError:
                    print("Вводите максимальный балл целое число")
                    return
                try:
                    lab = Lab(
                        lab_id,
                        name,
                        max_score,
                        deadline,
                        set(tags.split(",")),
                        extra[0] if extra else "",
                    )
                    with self.undo:
                        self.course.add_lab(lab)
                    print(f"Лабораторная работа {lab.id} добавлена")
                except (DuplicateLabError, ValueError) as e:
                    print(e)
            case ["list"]:
                print("Лабораторные:")
                for lab in self.course.list_labs():
                    print(f"ID: {lab.id} - Название: {lab.name}")
            case ["show", lab_id]:
                try:
                    lab = self.course.get_lab(lab_id)
                except ValueError as e:
                    print(e)
                    return
                print("ID:", lab.id)
                print("Название:", lab.name)
                print("Описание:", lab.description if lab.description else "-")
                print("Максимальный балл:", lab.max_score)
                print("Дата дедлайна:", lab.deadline)
                print("Теги:", ", ".join(lab.tags))
            case ["search", query]:
                labs = self.course.search_labs(query)
                if not labs:
                    print("Ничего не найдено")
                    return
                print("Результаты поиска")
                for lab in labs:
                    print(f"ID: {lab.id} - Название: {lab.name}")
            case ["add", *_]:
                print(
                    'Формат команды: lab add ID "Название" Максимальный_балл Дата_дедлайна тег,тег "Описание(опционально)"'
                )
            case ["show", *_]:
                print("Формат команды: lab show ID")
            case ["list", *_]:
                print("Формат команды: lab list")
            case ["search", *_]:
                print('Формат команды неверный:\nlab search "Запрос"')
            case []:
                print("Укажите действие для команды")
            case _:
                print("Неизвестная команда")

    @logger.logger
    def student_command(self, args):
        match args:
            case ["add", student_id, name, group]:
                try:
                    student = Student(student_id, name, group)
                    with self.undo:
                        self.course.add_student(student)
                    print(f"Студент {student.id} добавлен")
                except (ValueError, DuplicateStudentError) as e:
                    print(e)
            case ["list", *extra]:
                options = {"name": SortBy.NAME, "group": SortBy.GROUP, "id": SortBy.ID}
                if len(extra) > 1 or (extra and extra[0] not in options):
                    print("Формат команды: student list [name|group|id]")
                    return
                students = self.course.list_students(
                    options[extra[0]] if extra else SortBy.NAME
                )
                if not students:
                    print("Студентов нет")
                    return
                print("Студенты:")
                for student in students:
                    print(
                        f"ID: {student.id} - Имя: {student.name} - Группа: {student.group}"
                    )
            case ["show", student_id]:
                try:
                    student = self.course.get_student(student_id)
                    print("ID:", student.id)
                    print("Имя:", student.name)
                    print("Группа:", student.group)
                    print("Активен:", "Да" if student.active else "Нет")
                    print("Дата регистрации:", student.registration_date)
                except ValueError as e:
                    print(e)
            case [("activate" | "deactivate") as action, student_id]:
                active = action == "activate"
                try:
                    with self.undo:
                        self.course.set_student_active(student_id, active)
                    print("Студент активирован" if active else "Студент деактивирован")
                except ValueError as e:
                    print(e)
            case ["search", query]:
                students = self.course.search_students(query)
                if not students:
                    print("Ничего не найдено")
                    return
                print("Результаты поиска:")
                for student in students:
                    print(
                        f"ID: {student.id} - Имя: {student.name} - Группа: {student.group}"
                    )
            case ["add", *_]:
                print('Формат команды: student add ID "Имя" Группа')
            case [("show" | "activate" | "deactivate") as action, *_]:
                print(f"Формат команды: student {action} ID")
            case ["search", *_]:
                print('Формат команды: student search "Запрос"')
            case []:
                print("Укажите действие для команды")
            case _:
                print("Неизвестная команда")

    @logger.logger
    def submit_command(self, args):
        match args:
            case [student_id, lab_id, score, *extra] if len(extra) <= 1:
                try:
                    score = float(score)
                except ValueError:
                    print("Результат должен быть десятичной дробью с точкой")
                    return
                try:
                    with self.undo:
                        self.course.submit(
                            lab_id, student_id, score, extra[0] if extra else ""
                        )
                    print("Попытка отправлена")
                except (ValueError, NotAllowedError) as e:
                    print(e)
            case _:
                print(
                    'Формат команды: submit ID_студента ID_работы Балл "Комментарий(опционально)"'
                )

    @logger.logger
    def submission_command(self, args):
        match args:
            case [
                ("accept" | "reject") as action,
                student_id,
                lab_id,
                number,
                *extra,
            ] if len(extra) <= 1:
                try:
                    number = int(number)
                except ValueError:
                    print("Номер попытки должен быть целым числом")
                    return
                status = (
                    SubmissionStatus.ACCEPTED
                    if action == "accept"
                    else SubmissionStatus.REJECTED
                )
                try:
                    with self.undo:
                        self.course.set_submission_status(
                            student_id,
                            lab_id,
                            number,
                            status,
                            extra[0] if extra else "",
                        )
                    print(
                        "Попытка принята" if action == "accept" else "Попытка отклонена"
                    )
                except (ValueError, NotAllowedError) as e:
                    print(e)
            case [("accept" | "reject") as action, *_]:
                print(
                    f'Формат команды: submission {action} ID_студента ID_работы Номер_попытки "Комментарий(опционально)"'
                )
            case []:
                print("Укажите действие для команды")
            case _:
                print("Неизвестная команда")

    @logger.logger
    def history_command(self, args):
        match args:
            case [student_id]:
                try:
                    print("История:")
                    for submission in self.course.student_history(student_id):
                        print(
                            f"Лабораторная: {submission.lab_id} - Номер попытки: {submission.attempt} - Статус: {submission.status.name.lower()}"
                        )
                except ValueError as e:
                    print(e)
            case _:
                print("Формат команды: history ID_студента")

    @logger.logger
    def report_command(self, args):
        match args:
            case ["student", student_id]:
                try:
                    report = self.reports.student_report(student_id)
                except ValueError as e:
                    print(e)
                    return
                print(f"Студент: {report['name']}({student_id})")
                print(f"Группа: {report['group']}")
                print(f"Всего попыток: {report['attempt_count']}")
                print(f"Средний балл: {report['average_score']}")
                if report["lab_results"]:
                    print("Результаты принятых лабораторных:")
                    for lab_id, result in report["lab_results"].items():
                        print(f"- {lab_id} - {result}")
                else:
                    print("Принятых лабораторных нет")
                if report["missing_labs"]:
                    print("Несданные лабораторные:")
                    for lab in report["missing_labs"]:
                        print(f"- {lab.id} — {lab.name}")
                print(f"Общий прогресс сдачи: {report['progress']}")
            case ["group"]:
                report = self.reports.group_report()
                print("Общая статистика курса:")
                print(f"Студентов: {report['student_count']}")
                if report["group_counts"]:
                    print("Студентов по группам:")
                    for group, count in sorted(report["group_counts"].items()):
                        print(f"- {group}: {count}")
                print(f"Средний балл принятых попыток: {report['average_score']}")
            case ["lab", lab_id]:
                try:
                    report = self.reports.lab_report(lab_id)
                except ValueError as e:
                    print(e)
                    return
                print(f"Лабораторная: {report['name']} ({lab_id})")
                print(f"Принятых попыток: {report['accepted_submissions_count']}")
                print(f"Лучший результат: {report['max_result']}")
                print(f"Средний результат: {report['average_result']}")
                print(f"Студентов с принятыми попытками: {report['student_count']}")
                print("Распределение результатов:")
                for interval, count in report["score_distribution"].items():
                    print(f"- {interval}: {count}")
            case ["missing"]:
                report = self.reports.missing_report()
                if not report:
                    print("Несданных работ нет")
                    return
                print("Несданные работы")
                for student, labs in report.items():
                    print(student + ":")
                    for lab in labs:
                        print(f"- {lab.id} - {lab.name}")
            case ["student", *_]:
                print("Формат команды: report student ID_студента")
            case ["lab", *_]:
                print("Формат команды: report lab ID_работы")
            case ["group", *_]:
                print("Формат команды: report group")
            case ["missing", *_]:
                print("Формат команды: report missing")
            case _:
                print("Неизвестная команда")

    @logger.logger
    def top_command(self, args):
        match args:
            case [number]:
                try:
                    number = int(number)
                except ValueError:
                    print("Число должно быть целым")
                    return
                if number <= 0:
                    print("Число должно быть положительным")
                    return
                students = self.course.top_students(number)
                if not students:
                    print("В рейтинге нет студентов")
                    return
                print("Рейтинг студентов:")
                for num, student in enumerate(students, start=1):
                    print(
                        f"{num}. {student.name} ({student.id}) - {self.course.average_score(student.id)}"
                    )
            case _:
                print("Формат команды: top Количество")
