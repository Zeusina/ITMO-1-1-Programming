import readline  # noqa: F401
import shlex
from datetime import date

from .exceptions import DuplicateLabError, DuplicateStudentError, NotAllowedError
from .models import Course, Lab, SortBy, Student, SubmissionStatus
from .services import ReportService
from .snapshots import Snapshot
from .storage import save_course


def main(course: Course, report_service: ReportService):
    snapshot = Snapshot()
    while True:
        inp = input("course-tracker> ")
        try:
            command = shlex.split(inp)
        except ValueError:
            print("Ошибка в команде. Проверьте кавычки")
            continue
        match command:
            case ["help"]:
                print("""Команды:
  help - показать справку
  save - сохранить данные
  snapshot create - создать снимок в памяти
  snapshot restore - восстановить снимок
  exit - завершить работу

Студенты:
  student add ID "Имя" Группа - добавить студента
  student list [name|group|id] - список студентов с сортировкой (по умолчанию name)
  student show ID - информация о студенте
  student activate ID - активировать студента
  student deactivate ID - деактивировать студента
  student search "Запрос" - найти студента по имени

Лабораторные работы:
  lab add ID "Название" Балл ГГГГ-ММ-ДД тег,тег ["Описание"] - добавить работу
  lab list - список работ
  lab show ID - информация о работе
  lab search "Запрос" - найти работу

Попытки:
  submit ID_студента ID_работы Балл ["Комментарий"] - отправить попытку
  submission accept ID_студента ID_работы Номер ["Комментарий"] - принять попытку
  submission reject ID_студента ID_работы Номер ["Комментарий"] - отклонить попытку
  history ID_студента - история попыток

Отчеты:
  report student ID_студента - отчет о студенте
  report group - общая статистика курса
  report lab ID_работы - отчет о работе
  report missing - несданные работы
  top Количество - рейтинг студентов

Примеры:
  student add s001 "Анна Смирнова" P3120
  lab add lab_01 "Базовые типы" 100 2026-10-15 python,types
  submit s001 lab_01 87.5 "Первая попытка"
  report student s001""")
            case ["q"] | ["quit"] | ["exit"]:
                print("exit")
                return 0
            case ["save"]:
                try:
                    save_course(course, "data/course.json")
                    print("Данные сохранены")
                except OSError as e:
                    print(f"Не удалось сохранить данные: {e}")
            case ["snapshot", "create"]:
                snapshot.create(course)
                print("Снимок создан")
            case ["snapshot", "restore"]:
                try:
                    course = snapshot.restore()
                    report_service = ReportService(course)
                    print("Снимок восстановлен")
                except ValueError as e:
                    print(e)
            case ["lab", "add", lab_id, name, max_score, deadline_date, tags, *args]:
                if len(args) > 1:
                    print(
                        'Команда некорректна:\nlab add ID "Название" Максимальный_балл Дата_дедлайна тег,тег "Описание(опционально)"'
                    )
                    continue
                try:
                    deadline = date.strptime(deadline_date, "%Y-%m-%d")
                except ValueError:
                    print("Дата должна быть в формате ГГГГ-ММ-ДД")
                    continue
                try:
                    max_score = int(max_score)
                except ValueError:
                    print("Вводите максимальный балл целое число")
                    continue
                description = args[0] if args else ""
                tags = set(tags.split(","))
                try:
                    lab_id = Lab(lab_id, name, max_score, deadline, tags, description)
                    course.add_lab(lab_id)
                    print(f"Лабораторная работа {lab_id.id} добавлена")
                except (DuplicateLabError, ValueError) as e:
                    print(e)
            case ["lab", "show", lab_id]:
                try:
                    lab_id = course.get_lab(lab_id)
                except ValueError as e:
                    print(e)
                    continue
                print("ID:", lab_id.id)
                print("Название:", lab_id.name)
                print("Описание:", lab_id.description if lab_id.description else "-")
                print("Максимальный балл:", lab_id.max_score)
                print("Дата дедлайна:", lab_id.deadline)
                print("Теги:", ", ".join(lab_id.tags))
            case ["lab", "list"]:
                labs: tuple[Lab] = course.list_labs()
                print("Лабораторные:")
                for lab_id in labs:
                    print(f"ID: {lab_id.id} - Название: {lab_id.name}")
            case ["lab", "search", *args]:
                if not args or len(args) > 1:
                    print('Формат команды неверный:\nlab search "Запрос"')
                    continue
                query = args[0]
                search_results = course.search_labs(query)
                if not search_results:
                    print("Ничего не найдено")
                    continue

                print("Результаты поиска")
                for lab_id in search_results:
                    print(f"ID: {lab_id.id} - Название: {lab_id.name}")

            case ["student", "add", student_id, name, group]:
                try:
                    student = Student(student_id, name, group)
                    course.add_student(student)
                    print(f"Студент {student.id} добавлен")
                except (ValueError, DuplicateStudentError) as e:
                    print(e)

            case ["student", "list", *args]:
                sort_options = {
                    "name": SortBy.NAME,
                    "group": SortBy.GROUP,
                    "id": SortBy.ID,
                }
                if len(args) > 1 or (args and args[0] not in sort_options):
                    print("Формат команды: student list [name|group|id]")
                    continue
                sort_by = sort_options[args[0]] if args else SortBy.NAME
                students: list[Student] = course.list_students(sort_by)

                if not students:
                    print("Студентов нет")
                    continue
                print("Студенты:")
                for student in students:
                    print(
                        f"ID: {student.id} - Имя: {student.name} - Группа: {student.group}"
                    )

            case ["student", "show", student_id]:
                try:
                    student = course.get_student(student_id)
                    print("ID:", student.id)
                    print("Имя:", student.name)
                    print("Группа:", student.group)
                    print("Активен:", "Да" if student.active else "Нет")
                    print("Дата регистрации:", student.registration_date)
                except ValueError as e:
                    print(e)

            case ["student", "activate", student_id]:
                try:
                    course.set_student_active(student_id, True)
                    print("Студент активирован")
                except ValueError as e:
                    print(e)

            case ["student", "deactivate", student_id]:
                try:
                    course.set_student_active(student_id, False)
                    print("Студент деактивирован")
                except ValueError as e:
                    print(e)

            case ["student", "search", query]:
                query = query.lower()
                students = course.search_students(query)
                if not students:
                    print("Ничего не найдено")
                    continue
                print("Результаты поиска:")
                for student in students:
                    print(
                        f"ID: {student.id} - Имя: {student.name} - Группа: {student.group}"
                    )

            case ["submit", student_id, lab_id, score, *args]:
                if len(args) > 1:
                    print(
                        'Формат команды: submit ID_студента ID_работы Балл "Комментарий(опционально)"'
                    )
                    continue
                try:
                    score = float(score)
                except ValueError:
                    print("Результат должен быть десятичной дробью с точкой")
                    continue

                try:
                    course.submit(lab_id, student_id, score, args[0] if args else "")
                    print("Попытка отправлена")
                except (ValueError, NotAllowedError) as e:
                    print(e)

            case ["submission", "accept", student_id, lab_id, submission_number, *args]:
                if len(args) > 1:
                    print(
                        'Формат команды: submission accept ID_студента ID_работы Номер_попытки "Комментарий(опционально)"'
                    )
                    continue

                try:
                    submission_number = int(submission_number)
                except ValueError:
                    print("Номер попытки должен быть целым числом")
                    continue

                try:
                    course.set_submission_status(
                        student_id,
                        lab_id,
                        submission_number,
                        SubmissionStatus.ACCEPTED,
                        args[0] if args else "",
                    )
                    print("Попытка принята")
                except (ValueError, NotAllowedError) as e:
                    print(e)

            case ["submission", "reject", student_id, lab_id, submission_number, *args]:
                if len(args) > 1:
                    print(
                        'Формат команды: submission reject ID_студента ID_работы Номер_попытки "Комментарий(опционально)"'
                    )
                    continue

                try:
                    submission_number = int(submission_number)
                except ValueError:
                    print("Номер попытки должен быть целым числом")
                    continue

                try:
                    course.set_submission_status(
                        student_id,
                        lab_id,
                        submission_number,
                        SubmissionStatus.REJECTED,
                        args[0] if args else "",
                    )
                    print("Попытка отклонена")
                except (ValueError, NotAllowedError) as e:
                    print(e)

            case ["history", student_id]:
                try:
                    print("История:")
                    for submission in course.student_history(student_id):
                        print(
                            f"Лабораторная: {submission.lab_id} - Номер попытки: {submission.attempt} - Статус: {submission.status.name.lower()}"
                        )
                except ValueError as e:
                    print(e)

            case ["report", "student", student_id]:
                try:
                    report = report_service.student_report(student_id)
                except ValueError as e:
                    print(e)
                    continue

                print(f"Студент: {report['name']}({student_id})")
                print(f"Группа: {report['group']}")
                print(f"Всего попыток: {report['attempt_count']}")
                print(f"Средний балл: {report['average_score']}")
                if report["lab_results"]:
                    print("Результаты принятых лабораторных:")
                    for lab_id in report["lab_results"]:
                        print(f"- {lab_id} - {report['lab_results'][lab_id]}")
                else:
                    print("Принятых лабораторных нет")
                if report["missing_labs"]:
                    print("Несданные лабораторные:")
                    for lab in report["missing_labs"]:
                        print(f"- {lab.id} — {lab.name}")
                print(f"Общий прогресс сдачи: {report['progress']}")

            case ["report", "group"]:
                report = report_service.group_report()
                print("Общая статистика курса:")
                print(f"Студентов: {report['student_count']}")
                if report["group_counts"]:
                    print("Студентов по группам:")
                    for group, count in sorted(report["group_counts"].items()):
                        print(f"- {group}: {count}")
                print(f"Средний балл принятых попыток: {report['average_score']}")

            case ["report", "lab", lab_id]:
                try:
                    report = report_service.lab_report(lab_id)
                except ValueError as e:
                    print(e)
                    continue
                print(f"Лабораторная: {report['name']} ({lab_id})")
                print(f"Принятых попыток: {report['accepted_submissions_count']}")
                print(f"Лучший результат: {report['max_result']}")
                print(f"Средний результат: {report['average_result']}")
                print(f"Студентов с принятыми попытками: {report['student_count']}")
                print("Распределение результатов:")
                for interval, count in report["score_distribution"].items():
                    print(f"- {interval}: {count}")

            case ["report", "missing"]:
                report = report_service.missing_report()

                if not report:
                    print("Несданных работ нет")
                    continue

                print("Несданные работы")
                for student in report:
                    print(student + ":")
                    for lab in report[student]:
                        lab: Lab
                        print(f"- {lab.id} - {lab.name}")

            case ["top", n]:
                try:
                    n = int(n)
                except ValueError:
                    print("Число должно быть целым")
                    continue
                if n <= 0:
                    print("Число должно быть положительным")
                    continue

                top = course.top_students(n)

                if not top:
                    print("В рейтинге нет студентов")
                    continue

                print("Рейтинг студентов:")
                for num, student in enumerate(top, start=1):
                    print(
                        f"{num}. {student.name} ({student.id}) - {course.average_score(student.id)}"
                    )

            case ["lab", "add", *_]:
                print(
                    'Формат команды: lab add ID "Название" Максимальный_балл Дата_дедлайна тег,тег "Описание(опционально)"'
                )
            case ["lab", "show", *_]:
                print("Формат команды: lab show ID")
            case ["lab", "list", *_]:
                print("Формат команды: lab list")
            case ["student", "add", *_]:
                print('Формат команды: student add ID "Имя" Группа')
            case ["student", "show", *_]:
                print("Формат команды: student show ID")
            case ["student", "activate", *_]:
                print("Формат команды: student activate ID")
            case ["student", "deactivate", *_]:
                print("Формат команды: student deactivate ID")
            case ["student", "search", *_]:
                print('Формат команды: student search "Запрос"')
            case ["submit", *_]:
                print(
                    'Формат команды: submit ID_студента ID_работы Балл "Комментарий(опционально)"'
                )
            case ["submission", "accept", *_]:
                print(
                    'Формат команды: submission accept ID_студента ID_работы Номер_попытки "Комментарий(опционально)"'
                )
            case ["submission", "reject", *_]:
                print(
                    'Формат команды: submission reject ID_студента ID_работы Номер_попытки "Комментарий(опционально)"'
                )
            case ["history", *_]:
                print("Формат команды: history ID_студента")
            case ["report", "student", *_]:
                print("Формат команды: report student ID_студента")
            case ["report", "lab", *_]:
                print("Формат команды: report lab ID_работы")
            case ["report", "group", *_]:
                print("Формат команды: report group")
            case ["report", "missing", *_]:
                print("Формат команды: report missing")
            case ["top", *_]:
                print("Формат команды: top Количество")
            case ["help", *_]:
                print("Формат команды: help")
            case ["save", *_]:
                print("Формат команды: save")
            case ["snapshot", *_]:
                print("Формат команды: snapshot create | snapshot restore")
            case ["submission"]:
                print("Укажите действие для команды")
            case ["student"] | ["lab"]:
                print("Укажите действие для команды")

            case _:
                if command:
                    print("Неизвестная команда")
