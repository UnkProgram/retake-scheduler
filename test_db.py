"""Тесты слоя базы данных."""

from scheduler.core.models import Assignment, Exam, Problem, Room, Slot, Student, Teacher
from scheduler.db import database


def make_problem():
    return Problem(
        slots=[Slot(1, "2026-12-14", "09:00", "10:00"), Slot(2, "2026-12-14", "10:00", "11:00")],
        rooms=[Room(1, "A-101", 20)],
        teachers=[Teacher(1, "Иванов", frozenset({1, 2}))],
        students=[Student(1, "Студент", "ИВТ-31")],
        exams=[Exam(1, "БД", (1,), (1,))],
    )


def test_problem_round_trip():
    conn = database.connect()
    problem = make_problem()
    database.save_problem(conn, problem)
    assert database.load_problem(conn) == problem


def test_assignments_round_trip():
    conn = database.connect()
    database.save_problem(conn, make_problem())
    database.save_assignments(conn, [Assignment(1, 1, 1)])
    assert database.load_assignments(conn) == [Assignment(1, 1, 1)]


def test_set_assignment_updates_existing_row():
    conn = database.connect()
    database.save_problem(conn, make_problem())
    database.set_assignment(conn, Assignment(1, 1, 1))
    database.set_assignment(conn, Assignment(1, 2, 1))
    assert database.load_assignments(conn) == [Assignment(1, 2, 1)]


def test_new_import_clears_old_schedule():
    conn = database.connect()
    database.save_problem(conn, make_problem())
    database.save_assignments(conn, [Assignment(1, 1, 1)])
    database.save_problem(conn, make_problem())
    assert database.load_assignments(conn) == []


def test_empty_database_gives_empty_problem():
    problem = database.load_problem(database.connect())
    assert problem.exams == [] and problem.slots == []
