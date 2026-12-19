import sys

from .cli import main
from .exceptions import DuplicateError
from .services import ReportService
from .storage import load_course

if __name__ == "__main__":
    try:
        try:
            course = load_course("data/course.json")
        except (OSError, ValueError, TypeError, KeyError, DuplicateError) as e:
            print(f"Не удалось загрузить данные курса: {e}", file=sys.stderr)
            sys.exit(1)
        report_service = ReportService(course)

        sys.exit(main(course, report_service))
    except KeyboardInterrupt:
        print("\nexit")
        sys.exit(0)
