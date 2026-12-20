from logging import getLogger

from .models import Course
from .storage import course_from_dict, course_to_dict

logger = getLogger(__name__)


class Snapshot:
    """Хранит один снимок курса в памяти."""

    def __init__(self):
        self.__data = None

    def create(self, course: Course):
        """Создает независимый снимок курса."""
        self.__data = course_to_dict(course)
        logger.info("Снимок курса создан")

    def restore(self) -> Course:
        """Возвращает курс из последнего снимка."""
        if self.__data is None:
            logger.warning("Восстановление невозможно: снимок не создан")
            raise ValueError("Снимок не создан")
        course = course_from_dict(self.__data)
        logger.info("Снимок курса восстановлен")
        return course
