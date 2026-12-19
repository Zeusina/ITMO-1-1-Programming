from .models import Course
from .storage import course_from_dict, course_to_dict


class Snapshot:
    """Хранит один снимок курса в памяти."""

    def __init__(self):
        self.__data = None

    def create(self, course: Course):
        """Создает независимый снимок курса."""
        self.__data = course_to_dict(course)

    def restore(self) -> Course:
        """Возвращает курс из последнего снимка."""
        if self.__data is None:
            raise ValueError("Снимок не создан")
        return course_from_dict(self.__data)
