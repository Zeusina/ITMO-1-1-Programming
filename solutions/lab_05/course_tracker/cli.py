"""Интерактивный цикл CourseTracker."""

import readline  # noqa: F401
import shlex
from logging import getLogger

from .handlers import HELP, CommandHandlers
from .models import Course
from .services import ReportService

logger = getLogger(__name__)


def main(course: Course, report_service: ReportService):
    """Читает команды и передает их обработчикам."""
    handlers = CommandHandlers(course, report_service)
    while True:
        inp = input("course-tracker> ")
        try:
            command = shlex.split(inp)
        except ValueError:
            logger.warning("Команда не разобрана: проверьте кавычки")
            print("Ошибка в команде. Проверьте кавычки")
            continue

        match command:
            case ["help"]:
                print(HELP)
            case ["q"] | ["quit"] | ["exit"]:
                if handlers.save(exit_after=True):
                    return 0
            case ["save"]:
                handlers.save()
            case ["undo"]:
                handlers.undo_command()
            case ["snapshot", *args]:
                handlers.snapshot_command(args)
            case ["import", *args]:
                handlers.import_command(args)
            case ["export", *args]:
                handlers.export_command(args)
            case ["lab", *args]:
                handlers.lab_command(args)
            case ["student", *args]:
                handlers.student_command(args)
            case ["submit", *args]:
                handlers.submit_command(args)
            case ["submission", *args]:
                handlers.submission_command(args)
            case ["history", *args]:
                handlers.history_command(args)
            case ["report", *args]:
                handlers.report_command(args)
            case ["top", *args]:
                handlers.top_command(args)
            case ["memory", *args]:
                handlers.memory_command(args)
            case ["help", *_]:
                print("Формат команды: help")
            case ["save", *_]:
                print("Формат команды: save")
            case ["undo", *_]:
                print("Формат команды: undo")
            case _:
                if command:
                    print("Неизвестная команда")
