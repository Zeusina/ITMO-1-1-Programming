"""Формирование отчетов по курсу."""

from .models import Course, SubmissionStatus


class ReportService:
    """Собирает данные для отчетов курса."""

    def __init__(self, course: Course):
        """Создает сервис отчетов для курса."""
        self.__course = course

    def student_report(self, student_id: str) -> dict:
        """Статистика и прогресс конкретного студента."""
        student = self.__course.get_student(student_id)

        report = {}

        report["name"] = student.name
        report["group"] = student.group
        report["attempt_count"] = len(student.submissions)
        report["average_score"] = student.average_score
        report["lab_results"] = {}
        for lab in self.__course.list_labs():
            if student.get_accepted_submissions(lab.id):
                report["lab_results"][lab.id] = (
                    f"{student.best_score(lab.id)}/{lab.max_score}"
                )
        report["missing_labs"] = self.__course.missing_labs(student_id)
        report["progress"] = (
            f"{len(report['lab_results'])}/{len(self.__course.list_labs())}"
        )

        return report

    def iter_student_reports(self):
        """Последовательно формирует отчеты студентов курса."""
        for student in self.__course:
            yield self.student_report(student.id)

    def group_report(self) -> dict:
        """Общая статистика по студентам курса."""
        report = {}
        students = self.__course.list_students()
        accepted_submissions = [
            submission
            for submission in self.__course.list_submissions()
            if submission.status == SubmissionStatus.ACCEPTED
        ]
        group_counts = {}
        for student in students:
            group_counts[student.group] = group_counts.get(student.group, 0) + 1

        report["student_count"] = len(students)
        report["group_counts"] = group_counts
        if accepted_submissions:
            report["average_score"] = sum(
                submission.score for submission in accepted_submissions
            ) / len(accepted_submissions)
        else:
            report["average_score"] = 0

        return report

    def lab_report(self, lab_id: str) -> dict:
        """Статистика по конкретной лабораторной работе."""
        lab = self.__course.get_lab(lab_id)

        report = {}
        report["name"] = lab.name
        accepted_submissions = [
            submission
            for submission in self.__course.list_submissions()
            if submission.lab_id == lab.id
            and submission.status == SubmissionStatus.ACCEPTED
        ]

        accepted_submissions_score = [
            submission.score for submission in accepted_submissions
        ]

        students = {submission.student_id for submission in accepted_submissions}
        report["accepted_submissions_count"] = len(accepted_submissions)
        report["max_result"] = max(accepted_submissions_score, default=0)
        report["average_result"] = (
            sum(accepted_submissions_score) / len(accepted_submissions_score)
            if accepted_submissions_score
            else 0
        )
        report["student_count"] = len(students)
        accepted_submissions_percentage = (
            submission_score / lab.max_score * 100
            for submission_score in accepted_submissions_score
        )
        distribution = {"0-<25%": 0, "25-<50%": 0, "50-<75%": 0, "75-100%": 0}
        for percentage in accepted_submissions_percentage:
            if percentage < 25:
                distribution["0-<25%"] += 1
            elif percentage < 50:
                distribution["25-<50%"] += 1
            elif percentage < 75:
                distribution["50-<75%"] += 1
            else:
                distribution["75-100%"] += 1
        report["score_distribution"] = dict(distribution)

        return report

    def missing_report(self) -> dict:
        """Несданные работы студентов."""

        report = {}
        for student in self.__course.list_students():
            missing_labs = self.__course.missing_labs(student.id)
            if missing_labs:
                report[f"{student.name} ({student.id})"] = missing_labs

        return report
