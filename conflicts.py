"""Проверка конфликтов в расписании (для ручной корректировки и контроля)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from scheduler.core.models import Assignment, Problem


@dataclass(frozen=True)
class Conflict:
    """Одно нарушение ограничений расписания."""

    kind: str
    message: str
    exam_ids: tuple[int, ...]


def find_conflicts(problem: Problem, assignments: Iterable[Assignment]) -> list[Conflict]:
    """Возвращает все конфликты в переданном расписании."""
    slots = problem.slots_by_id()
    rooms = problem.rooms_by_id()
    teachers = problem.teachers_by_id()
    students = problem.students_by_id()
    exams = problem.exams_by_id()
    conflicts: list[Conflict] = []
    teacher_use: dict[tuple[int, int], list[int]] = {}
    student_use: dict[tuple[int, int], list[int]] = {}
    room_use: dict[tuple[int, int], list[int]] = {}

    for a in assignments:
        exam = exams.get(a.exam_id)
        slot = slots.get(a.slot_id)
        room = rooms.get(a.room_id)
        if exam is None:
            conflicts.append(Conflict("unknown_exam", f"Неизвестная пересдача {a.exam_id}", ()))
            continue
        if slot is None:
            conflicts.append(Conflict("unknown_slot", f"Неизвестный слот {a.slot_id}", (exam.id,)))
            continue
        if room is None:
            conflicts.append(
                Conflict("unknown_room", f"Неизвестная аудитория {a.room_id}", (exam.id,))
            )
            continue
        if len(exam.student_ids) > room.capacity:
            conflicts.append(
                Conflict(
                    "capacity",
                    f"«{exam.subject}»: {len(exam.student_ids)} студентов не помещаются в "
                    f"аудиторию {room.name} (мест: {room.capacity})",
                    (exam.id,),
                )
            )
        for teacher_id in exam.teacher_ids:
            teacher = teachers[teacher_id]
            if a.slot_id not in teacher.available:
                conflicts.append(
                    Conflict(
                        "teacher_unavailable",
                        f"{teacher.name} не может в {slot.key} («{exam.subject}»)",
                        (exam.id,),
                    )
                )
            teacher_use.setdefault((teacher_id, a.slot_id), []).append(exam.id)
        for student_id in exam.student_ids:
            student_use.setdefault((student_id, a.slot_id), []).append(exam.id)
        room_use.setdefault((a.room_id, a.slot_id), []).append(exam.id)

    for (teacher_id, slot_id), ids in teacher_use.items():
        if len(ids) > 1:
            conflicts.append(
                Conflict(
                    "teacher_overlap",
                    f"{teachers[teacher_id].name} занят одновременно в {slots[slot_id].key}",
                    tuple(ids),
                )
            )
    for (student_id, slot_id), ids in student_use.items():
        if len(ids) > 1:
            conflicts.append(
                Conflict(
                    "student_overlap",
                    f"{students[student_id].name} участвует в нескольких пересдачах в "
                    f"{slots[slot_id].key}",
                    tuple(ids),
                )
            )
    for (room_id, slot_id), ids in room_use.items():
        if len(ids) > 1:
            conflicts.append(
                Conflict(
                    "room_overlap",
                    f"Аудитория {rooms[room_id].name} занята несколько раз в {slots[slot_id].key}",
                    tuple(ids),
                )
            )
    return conflicts


def check_move(
    problem: Problem,
    assignments: Iterable[Assignment],
    exam_id: int,
    slot_id: int,
    room_id: int,
) -> list[Conflict]:
    """Конфликты, которые возникнут, если перенести пересдачу в новый слот и аудиторию."""
    moved = [a for a in assignments if a.exam_id != exam_id]
    moved.append(Assignment(exam_id, slot_id, room_id))
    return [c for c in find_conflicts(problem, moved) if exam_id in c.exam_ids or not c.exam_ids]
