"""Формирование и экспорт расписания в CSV и XLSX."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from scheduler.core.models import Assignment, Problem

COLUMNS = ["Дата", "Начало", "Конец", "Аудитория", "Предмет", "Комиссия", "Студенты"]


def schedule_rows(problem: Problem, assignments: Iterable[Assignment]) -> list[dict[str, str]]:
    """Преобразует назначения в строки таблицы, отсортированные по времени и аудитории."""
    slots = problem.slots_by_id()
    rooms = problem.rooms_by_id()
    teachers = problem.teachers_by_id()
    students = problem.students_by_id()
    exams = problem.exams_by_id()
    rows = []
    for a in assignments:
        exam, slot, room = exams[a.exam_id], slots[a.slot_id], rooms[a.room_id]
        rows.append(
            {
                "exam_id": a.exam_id,
                "slot_id": a.slot_id,
                "room_id": a.room_id,
                "Дата": slot.date,
                "Начало": slot.start,
                "Конец": slot.end,
                "Аудитория": room.name,
                "Предмет": exam.subject,
                "Комиссия": "; ".join(teachers[t].name for t in exam.teacher_ids),
                "Студенты": "; ".join(students[s].name for s in exam.student_ids),
            }
        )
    rows.sort(key=lambda r: (r["Дата"], r["Начало"], r["Аудитория"]))
    return rows


def to_csv(rows: list[dict[str, str]]) -> bytes:
    """CSV в UTF-8 с BOM и разделителем «;» — корректно открывается в Excel."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for row in rows:
        writer.writerow([row[c] for c in COLUMNS])
    return buffer.getvalue().encode("utf-8-sig")


def to_xlsx(rows: list[dict[str, str]]) -> bytes:
    """Таблица Excel с заголовком, закреплённой первой строкой и подобранной шириной."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Расписание"
    sheet.append(COLUMNS)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    for row in rows:
        sheet.append([row[c] for c in COLUMNS])
    for index, column in enumerate(COLUMNS, start=1):
        longest = max([len(column)] + [len(str(r[column])) for r in rows])
        sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = min(
            longest + 2, 60
        )
    sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
