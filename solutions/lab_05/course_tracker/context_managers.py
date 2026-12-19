"""Контекстный менеджер для отмены изменений курса."""

from .models import Course
from .storage import course_from_dict, course_to_dict


class UndoManager:
    """Хранит историю изменений одного курса и откатывает ошибки."""

    def __init__(self, course: Course):
        """Создает менеджер для указанного курса."""
        self.__course = course
        self.__hist = []
        self.__previous = None

    def __enter__(self):
        """Сохраняет состояние курса перед изменением."""
        if self.__previous is not None:
            raise RuntimeError("Вложенные транзакции не поддерживаются")
        self.__previous = course_to_dict(self.__course)
        return self

    def __exit__(self, exc_type, exc, tb):
        """Откатывает ошибку или добавляет успешное изменение в историю."""
        try:
            if exc_type is not None:
                self.__course.replace_state(course_from_dict(self.__previous))
            else:
                try:
                    changed = course_to_dict(self.__course) != self.__previous
                except Exception:
                    self.__course.replace_state(course_from_dict(self.__previous))
                    raise
                if changed:
                    self.__hist.append(self.__previous)
        finally:
            self.__previous = None
        return False

    def undo(self):
        """Восстанавливает курс до последнего изменения."""
        if self.__previous is not None:
            raise RuntimeError("Нельзя отменить изменение внутри транзакции")
        if not self.__hist:
            raise ValueError("Нечего отменять")
        previous = course_from_dict(self.__hist[-1])
        self.__course.replace_state(previous)
        self.__hist.pop()
