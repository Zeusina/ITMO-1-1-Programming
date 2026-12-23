import logging
import sys
from tracemalloc import start

from .cli import main
from .exceptions import DuplicateError
from .services import ReportService
from .storage import load_course

if __name__ == "__main__":
    start()
    logging.basicConfig(
        level=logging.DEBUG,
        filename="app.log",
        encoding="utf-8",
        format="%(asctime)s: [%(levelname)s] %(name)s - %(message)s",
    )
    logger = logging.getLogger(__name__)
    try:
        try:
            course = load_course("data/course.json")
        except (OSError, ValueError, TypeError, KeyError, DuplicateError) as e:
            logger.exception("Не удалось загрузить данные курса")
            print(f"Не удалось загрузить данные курса: {e}", file=sys.stderr)
            sys.exit(1)
        report_service = ReportService(course)
        logger.info("app started")
        result = main(course, report_service)
        logger.info("app stopped: %s", result)
        sys.exit(result)
    except KeyboardInterrupt:
        logger.info("app interrupted by user")
        print("\nexit")
        sys.exit(0)
