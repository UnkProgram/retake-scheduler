"""Тесты алгоритма составления расписания."""
from scheduler.api.conflicts import find_conflicts
from scheduler.core.models import Exam, Problem, Room, Slot, Student, Teacher
from scheduler.core.scheduler import solve


def make_problem(slot_count=4, rooms=(5,), teachers=2, exams=()):
    slots = [Slot(i + 1, "2026-12-14", f"{9 + i:02d}:00", f"{10 + i:02d}:00")
             for i in range(slot_count)]
    all_slots = frozenset(s.id for s in slots)
    return Problem(
        slots=slots,
        rooms=[Room(i + 1, f"R{i + 1}", cap) for i, cap in enumerate(rooms)],
        teachers=[Teacher(i + 1, f"T{i + 1}", all_slots) for i in range(teachers)],
        students=[Student(i + 1, f"S{i + 1}") for i in range(10)],
        exams=list(exams),
    )


def test_every_exam_is_scheduled_without_conflicts():
    problem = make_problem(exams=[
        Exam(1, "A", (1,), (1,)), Exam(2, "B", (1,), (2,)), Exam(3, "C", (2,), (3,)),
    ])
    result = solve(problem)
    assert result.complete
    assert len(result.assignments) == 3
    assert find_conflicts(problem, result.assignments.values()) == []


def test_teacher_is_never_in_two_places():
    problem = make_problem(rooms=(5, 5), exams=[
        Exam(1, "A", (1,), (1,)), Exam(2, "B", (1,), (2,)),
    ])
    result = solve(problem)
    slot_ids = {a.slot_id for a in result.assignments.values()}
    assert len(slot_ids) == 2


def test_student_is_never_in_two_exams_at_once():
    problem = make_problem(rooms=(5, 5), exams=[
        Exam(1, "A", (1,), (1,)), Exam(2, "B", (2,), (1,)),
    ])
    result = solve(problem)
    assert result.assignments[1].slot_id != result.assignments[2].slot_id


def test_room_capacity_is_respected():
    problem = make_problem(rooms=(2, 5), exams=[Exam(1, "A", (1,), (1, 2, 3))])
    result = solve(problem)
    assert result.assignments[1].room_id == 2


def test_no_common_time_gives_reason():
    problem = make_problem(exams=[Exam(1, "A", (1, 2), (1,))])
    problem.teachers[0] = Teacher(1, "T1", frozenset({1}))
    problem.teachers[1] = Teacher(2, "T2", frozenset({2}))
    result = solve(problem)
    assert not result.complete
    assert "общего свободного времени" in result.unscheduled[1]


def test_too_big_group_gives_reason():
    problem = make_problem(rooms=(2,), exams=[Exam(1, "A", (1,), (1, 2, 3))])
    result = solve(problem)
    assert "вместимостью" in result.unscheduled[1]


def test_not_enough_slots_returns_partial_schedule():
    problem = make_problem(slot_count=2, teachers=1, exams=[
        Exam(1, "A", (1,), (1,)), Exam(2, "B", (1,), (2,)), Exam(3, "C", (1,), (3,)),
    ])
    result = solve(problem)
    assert not result.complete
    assert len(result.assignments) == 2
    assert len(result.unscheduled) == 1
    assert find_conflicts(problem, result.assignments.values()) == []


def test_exams_are_packed_without_gaps_for_one_teacher():
    problem = make_problem(slot_count=6, teachers=1, exams=[
        Exam(1, "A", (1,), (1,)), Exam(2, "B", (1,), (2,)), Exam(3, "C", (1,), (3,)),
    ])
    result = solve(problem)
    slots = sorted(a.slot_id for a in result.assignments.values())
    assert slots == [1, 2, 3]


def test_result_is_deterministic():
    problem = make_problem(rooms=(5, 5), exams=[
        Exam(1, "A", (1,), (1,)), Exam(2, "B", (2,), (2,)), Exam(3, "C", (1, 2), (3,)),
    ])
    assert solve(problem).assignments == solve(problem).assignments


def test_empty_problem_is_complete():
    result = solve(make_problem())
    assert result.complete
    assert result.assignments == {}
