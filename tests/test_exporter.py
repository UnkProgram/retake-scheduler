"""Тесты экспорта расписания."""

import io

from openpyxl import load_workbook

from scheduler.core.models import Assignment, Exam, Problem, Room, Slot, Student, Teacher
from scheduler.export.exporter import COLUMNS, schedule_rows, to_csv, to_xlsx


def make_problem():
    return Problem(
        slots=[Slot(1, "2026-12-14", "09:00", "10:00"), Slot(2, "2026-12-14", "10:00", "11:00")],
        rooms=[Room(1, "A-101", 20)],
        teachers=[Teacher(1, "Иванов", frozenset({1, 2})), Teacher(2, "Петров", frozenset({1, 2}))],
        students=[Student(1, "Аня"), Student(2, "Борис")],
        exams=[Exam(1, "БД", (1, 2), (1, 2)), Exam(2, "ОС", (1,), (1,))],
    )


def make_rows():
    return schedule_rows(make_problem(), [Assignment(2, 2, 1), Assignment(1, 1, 1)])


def test_rows_are_sorted_by_time():
    assert [r["Предмет"] for r in make_rows()] == ["БД", "ОС"]


def test_rows_join_teachers_and_students():
    row = make_rows()[0]
    assert row["Комиссия"] == "Иванов; Петров"
    assert row["Студенты"] == "Аня; Борис"


def test_csv_has_bom_header_and_rows():
    data = to_csv(make_rows())
    assert data.startswith(b"\xef\xbb\xbf")
    lines = data.decode("utf-8-sig").splitlines()
    assert lines[0] == ";".join(COLUMNS)
    assert len(lines) == 3


def test_xlsx_can_be_opened_and_contains_data():
    sheet = load_workbook(io.BytesIO(to_xlsx(make_rows()))).active
    assert [c.value for c in sheet[1]] == COLUMNS
    assert sheet["E2"].value == "БД"
    assert sheet.max_row == 3


def test_empty_schedule_still_has_header():
    sheet = load_workbook(io.BytesIO(to_xlsx([]))).active
    assert sheet.max_row == 1
