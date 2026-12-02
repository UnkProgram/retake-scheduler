"""Тесты проверки конфликтов."""

from scheduler.api.conflicts import check_move, find_conflicts

from scheduler.core.models import Assignment, Exam, Problem, Room, Slot, Student, Teacher


def make_problem():
    slots = [Slot(1, "2026-12-14", "09:00", "10:00"), Slot(2, "2026-12-14", "10:00", "11:00")]
    return Problem(
        slots=slots,
        rooms=[Room(1, "A", 5), Room(2, "B", 1)],
        teachers=[Teacher(1, "Иванов", frozenset({1, 2})), Teacher(2, "Петров", frozenset({1}))],
        students=[Student(1, "Студент 1"), Student(2, "Студент 2")],
        exams=[Exam(1, "БД", (1,), (1,)), Exam(2, "ОС", (1,), (2,)), Exam(3, "Сети", (2,), (1, 2))],
    )


def kinds(conflicts):
    return {c.kind for c in conflicts}


def test_correct_schedule_has_no_conflicts():
    assignments = [Assignment(1, 1, 1), Assignment(2, 2, 1)]
    assert find_conflicts(make_problem(), assignments) == []


def test_teacher_overlap_is_found():
    assignments = [Assignment(1, 1, 1), Assignment(2, 1, 2)]
    assert "teacher_overlap" in kinds(find_conflicts(make_problem(), assignments))


def test_room_overlap_is_found():
    assignments = [Assignment(1, 1, 1), Assignment(3, 1, 1)]
    assert "room_overlap" in kinds(find_conflicts(make_problem(), assignments))


def test_student_overlap_is_found():
    assignments = [Assignment(1, 1, 1), Assignment(3, 1, 2)]
    assert "student_overlap" in kinds(find_conflicts(make_problem(), assignments))


def test_capacity_is_checked():
    assert "capacity" in kinds(find_conflicts(make_problem(), [Assignment(3, 1, 2)]))


def test_teacher_unavailable_is_found():
    assert "teacher_unavailable" in kinds(find_conflicts(make_problem(), [Assignment(3, 2, 1)]))


def test_unknown_slot_is_found():
    assert "unknown_slot" in kinds(find_conflicts(make_problem(), [Assignment(1, 99, 1)]))


def test_check_move_reports_only_new_problems_of_moved_exam():
    current = [Assignment(1, 1, 1), Assignment(2, 2, 1)]
    assert check_move(make_problem(), current, 2, 1, 2) != []
    assert check_move(make_problem(), current, 2, 2, 2) == []
