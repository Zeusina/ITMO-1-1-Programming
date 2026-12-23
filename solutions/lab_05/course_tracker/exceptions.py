class InsufficientDataError(Exception):
    """Недостаточно данных для расчета значения"""


class DuplicateError(Exception):
    """Исключение отображающее конфикт с уже существующим ресурсов"""


class DuplicateStudentError(DuplicateError):
    """Студент с таким id уже зарегистрирован"""


class DuplicateLabError(DuplicateError):
    """Лабораторная с таким id уже зарегистрирована"""


class NotAllowedError(Exception):
    """Действие не разрешено"""
