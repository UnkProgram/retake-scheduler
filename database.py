"""Хранение данных в SQLite (стандартный модуль sqlite3)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from scheduler.core.models import Assignment, Exam, Problem, Room, Slot, Student, Teacher

SCHEMA = """
CREATE TABLE IF NOT EXISTS slots (
    id INTEGER PRIMARY KEY, date TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
    UNIQUE (date, start)
);
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, capacity INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS teachers (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS teacher_slots (
    teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
    slot_id INTEGER NOT NULL REFERENCES slots(id) ON DELETE CASCADE,
    PRIMARY KEY (teacher_id, slot_id)
);
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, grp TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS exams (id INTEGER PRIMARY KEY, subject TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exam_teachers (
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
    PRIMARY KEY (exam_id, teacher_id)
);
CREATE TABLE IF NOT EXISTS exam_students (
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    PRIMARY KEY (exam_id, student_id)
);
CREATE TABLE IF NOT EXISTS assignments (
    exam_id INTEGER PRIMARY KEY REFERENCES exams(id) ON DELETE CASCADE,
    slot_id INTEGER NOT NULL REFERENCES slots(id),
    room_id INTEGER NOT NULL REFERENCES rooms(id)
);
"""

_DATA_TABLES = (
    "assignments",
    "exam_students",
    "exam_teachers",
    "exams",
    "teacher_slots",
    "students",
    "teachers",
    "rooms",
    "slots",
)


def connect(path: str = ":memory:") -> sqlite3.Connection:
    """Открывает соединение с БД и создаёт таблицы, если их ещё нет."""
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def save_problem(conn: sqlite3.Connection, problem: Problem) -> None:
    """Полностью заменяет данные задачи (и сбрасывает расписание)."""
    with conn:
        for table in _DATA_TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.executemany(
            "INSERT INTO slots (id, date, start, end) VALUES (?, ?, ?, ?)",
            [(s.id, s.date, s.start, s.end) for s in problem.slots],
        )
        conn.executemany(
            "INSERT INTO rooms (id, name, capacity) VALUES (?, ?, ?)",
            [(r.id, r.name, r.capacity) for r in problem.rooms],
        )
        conn.executemany(
            "INSERT INTO teachers (id, name) VALUES (?, ?)",
            [(t.id, t.name) for t in problem.teachers],
        )
        conn.executemany(
            "INSERT INTO teacher_slots (teacher_id, slot_id) VALUES (?, ?)",
            [(t.id, slot_id) for t in problem.teachers for slot_id in sorted(t.available)],
        )
        conn.executemany(
            "INSERT INTO students (id, name, grp) VALUES (?, ?, ?)",
            [(s.id, s.name, s.group) for s in problem.students],
        )
        conn.executemany(
            "INSERT INTO exams (id, subject) VALUES (?, ?)",
            [(e.id, e.subject) for e in problem.exams],
        )
        conn.executemany(
            "INSERT INTO exam_teachers (exam_id, teacher_id) VALUES (?, ?)",
            [(e.id, t) for e in problem.exams for t in e.teacher_ids],
        )
        conn.executemany(
            "INSERT INTO exam_students (exam_id, student_id) VALUES (?, ?)",
            [(e.id, s) for e in problem.exams for s in e.student_ids],
        )


def load_problem(conn: sqlite3.Connection) -> Problem:
    """Читает все данные задачи из БД."""
    slots = [
        Slot(r["id"], r["date"], r["start"], r["end"])
        for r in conn.execute("SELECT * FROM slots ORDER BY date, start")
    ]
    rooms = [
        Room(r["id"], r["name"], r["capacity"])
        for r in conn.execute("SELECT * FROM rooms ORDER BY id")
    ]
    available: dict[int, set[int]] = {}
    for r in conn.execute("SELECT teacher_id, slot_id FROM teacher_slots"):
        available.setdefault(r["teacher_id"], set()).add(r["slot_id"])
    teachers = [
        Teacher(r["id"], r["name"], frozenset(available.get(r["id"], set())))
        for r in conn.execute("SELECT * FROM teachers ORDER BY id")
    ]
    students = [
        Student(r["id"], r["name"], r["grp"])
        for r in conn.execute("SELECT * FROM students ORDER BY id")
    ]
    exam_teachers: dict[int, list[int]] = {}
    for r in conn.execute("SELECT exam_id, teacher_id FROM exam_teachers ORDER BY teacher_id"):
        exam_teachers.setdefault(r["exam_id"], []).append(r["teacher_id"])
    exam_students: dict[int, list[int]] = {}
    for r in conn.execute("SELECT exam_id, student_id FROM exam_students ORDER BY student_id"):
        exam_students.setdefault(r["exam_id"], []).append(r["student_id"])
    exams = [
        Exam(
            r["id"],
            r["subject"],
            tuple(exam_teachers.get(r["id"], [])),
            tuple(exam_students.get(r["id"], [])),
        )
        for r in conn.execute("SELECT * FROM exams ORDER BY id")
    ]
    return Problem(slots, rooms, teachers, students, exams)


def save_assignments(conn: sqlite3.Connection, assignments: Iterable[Assignment]) -> None:
    """Заменяет текущее расписание новым."""
    with conn:
        conn.execute("DELETE FROM assignments")
        conn.executemany(
            "INSERT INTO assignments (exam_id, slot_id, room_id) VALUES (?, ?, ?)",
            [(a.exam_id, a.slot_id, a.room_id) for a in assignments],
        )


def load_assignments(conn: sqlite3.Connection) -> list[Assignment]:
    """Возвращает текущее расписание."""
    return [
        Assignment(r["exam_id"], r["slot_id"], r["room_id"])
        for r in conn.execute("SELECT * FROM assignments ORDER BY exam_id")
    ]


def set_assignment(conn: sqlite3.Connection, assignment: Assignment) -> None:
    """Добавляет или изменяет назначение одной пересдачи."""
    with conn:
        conn.execute(
            "INSERT INTO assignments (exam_id, slot_id, room_id) VALUES (?, ?, ?) "
            "ON CONFLICT(exam_id) DO UPDATE SET slot_id = excluded.slot_id, "
            "room_id = excluded.room_id",
            (assignment.exam_id, assignment.slot_id, assignment.room_id),
        )
