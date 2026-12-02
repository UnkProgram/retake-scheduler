"""Интеграционный тест на демонстрационных данных."""
from pathlib import Path

from scheduler.api.conflicts import find_conflicts
from scheduler.core.scheduler import solve
from scheduler.importers.csv_importer import import_problem

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample"


def read(name):
    return (SAMPLE / name).read_text(encoding="utf-8")


def test_sample_data_imports_and_schedules_without_conflicts():
    result = import_problem(
        rooms=read("rooms.csv"), slots=read("slots.csv"), teachers=read("teachers.csv"),
        exams=read("exams.csv"), students=read("students.csv"),
    )
    assert result.ok, [str(e) for e in result.errors]
    schedule = solve(result.problem)
    assert schedule.complete
    assert len(schedule.assignments) == len(result.problem.exams)
    assert find_conflicts(result.problem, schedule.assignments.values()) == []
