import sys

from .cli import main
from .models import Course
from .services import ReportService

if __name__ == "__main__":
    try:
        course = Course()
        report_service = ReportService(course)

        sys.exit(main(course, report_service))
    except KeyboardInterrupt:
        print("\nexit")
        sys.exit(0)
