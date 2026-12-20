import gc
import tracemalloc

from .models import Course
from .services import ReportService


class MemoryProfiler:
    def __init__(self, course: Course, report_service: ReportService):
        self.__course = course
        self.__report_service = report_service

    def get_current_memory(self):
        cur, peak = tracemalloc.get_traced_memory()
        report = {
            **self.__course.trace_object_counts(),
            **self.__course.trace_collection_sizes(),
            "current_memory_size": cur,
            "peak_memory_size": peak,
        }

        return report

    def profile_reports(self):
        """Сравнивает дополнительный пик памяти списка и генератора отчетов."""
        started_here = not tracemalloc.is_tracing()
        if started_here:
            tracemalloc.start()
        try:
            gc.collect()
            tracemalloc.reset_peak()
            baseline, _ = tracemalloc.get_traced_memory()
            reports = list(self.__report_service.iter_student_reports())
            list_count = len(reports)
            _, list_peak = tracemalloc.get_traced_memory()
            del reports

            gc.collect()
            tracemalloc.reset_peak()
            baseline_generator, _ = tracemalloc.get_traced_memory()
            generator_count = sum(1 for _ in self.__report_service.iter_student_reports())
            _, generator_peak = tracemalloc.get_traced_memory()
            return {
                "list_count": list_count,
                "generator_count": generator_count,
                "list_peak_size": max(0, list_peak - baseline),
                "generator_peak_size": max(0, generator_peak - baseline_generator),
            }
        finally:
            if started_here:
                tracemalloc.stop()
