"""Алгоритм составления расписания.

Задача решается как задача удовлетворения ограничений:
- на каждый слот преподаватель, студент и аудитория используются не более одного раза;
- преподаватели комиссии свободны в выбранный слот;
- вместимость аудитории не меньше числа студентов.

Используется поиск с возвратом и эвристикой MRV (сначала пересдачи с наименьшим
числом допустимых вариантов). Варианты внутри пересдачи упорядочиваются по
мягкой стоимости: меньше «окон» у преподавателей, равномерная нагрузка по дням,
более ранние слоты, аудитории без лишнего запаса мест.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from scheduler.core.models import Assignment, Problem, Result

GAP_WEIGHT = 3.0  # штраф за каждое «окно» между пересдачами преподавателя в день
LOAD_WEIGHT = 2.0  # штраф за каждую пересдачу сверх мягкого дневного лимита
ROOM_WASTE_WEIGHT = 0.1  # штраф за пустые места в аудитории
EARLY_WEIGHT = 0.01  # лёгкое предпочтение более ранних слотов


@dataclass
class _Frame:
    """Шаг поиска: пересдача, варианты размещения и индекс применённого варианта."""

    exam_id: int
    candidates: list[tuple[int, int]]
    index: int = 0


@dataclass
class _State:
    """Текущее состояние поиска."""

    teacher_busy: dict[int, set[int]] = field(default_factory=dict)
    student_busy: dict[int, set[int]] = field(default_factory=dict)
    room_busy: set[tuple[int, int]] = field(default_factory=set)
    teacher_days: dict[int, dict[str, list[int]]] = field(default_factory=dict)
    assigned: dict[int, Assignment] = field(default_factory=dict)


class Scheduler:
    """Составитель расписания для одного набора данных."""

    def __init__(self, problem: Problem, node_limit: int = 50000, day_limit: int = 6) -> None:
        self.problem = problem
        self.node_limit = node_limit
        self.day_limit = day_limit
        ordered = sorted(problem.slots, key=lambda s: (s.date, s.start, s.id))
        self._slot_pos = {s.id: i for i, s in enumerate(ordered)}
        self._slot_date = {s.id: s.date for s in ordered}
        self._exams = problem.exams_by_id()
        self._rooms = problem.rooms_by_id()
        self._teachers = problem.teachers_by_id()
        self._domains = {e.id: self._base_domain(e.id) for e in problem.exams}

    # ---------- подготовка ----------

    def _base_domain(self, exam_id: int) -> list[tuple[int, int]]:
        """Все пары (слот, аудитория), подходящие по доступности и вместимости."""
        exam = self._exams[exam_id]
        slots = set(self._slot_pos)
        for teacher_id in exam.teacher_ids:
            slots &= self._teachers[teacher_id].available
        need = len(exam.student_ids)
        rooms = sorted(
            (r for r in self.problem.rooms if r.capacity >= need),
            key=lambda r: (r.capacity, r.id),
        )
        pairs = [(s, r.id) for s in slots for r in rooms]
        pairs.sort(key=lambda p: (self._slot_pos[p[0]], self._rooms[p[1]].capacity, p[1]))
        return pairs

    def _explain(self, exam_id: int) -> str:
        """Причина, по которой пересдачу не удалось разместить."""
        exam = self._exams[exam_id]
        slots = set(self._slot_pos)
        for teacher_id in exam.teacher_ids:
            slots &= self._teachers[teacher_id].available
        if not slots:
            return "у комиссии нет общего свободного времени"
        need = len(exam.student_ids)
        if not any(r.capacity >= need for r in self.problem.rooms):
            return f"нет аудитории вместимостью не менее {need}"
        return "все подходящие слоты и аудитории заняты другими пересдачами"

    # ---------- работа с состоянием ----------

    def _feasible(self, exam_id: int, state: _State) -> list[tuple[int, int]]:
        exam = self._exams[exam_id]
        result = []
        for slot_id, room_id in self._domains[exam_id]:
            if (slot_id, room_id) in state.room_busy:
                continue
            if any(slot_id in state.teacher_busy.get(t, ()) for t in exam.teacher_ids):
                continue
            if any(slot_id in state.student_busy.get(s, ()) for s in exam.student_ids):
                continue
            result.append((slot_id, room_id))
        return result

    def _cost(self, exam_id: int, slot_id: int, room_id: int, state: _State) -> float:
        exam = self._exams[exam_id]
        date = self._slot_date[slot_id]
        pos = self._slot_pos[slot_id]
        cost = pos * EARLY_WEIGHT
        cost += (self._rooms[room_id].capacity - len(exam.student_ids)) * ROOM_WASTE_WEIGHT
        for teacher_id in exam.teacher_ids:
            positions = state.teacher_days.get(teacher_id, {}).get(date, [])
            if positions:
                gap = min(abs(pos - p) for p in positions) - 1
                cost += max(gap, 0) * GAP_WEIGHT
                cost += max(len(positions) + 1 - self.day_limit, 0) * LOAD_WEIGHT
        return cost

    def _apply(self, exam_id: int, slot_id: int, room_id: int, state: _State) -> None:
        exam = self._exams[exam_id]
        date = self._slot_date[slot_id]
        for teacher_id in exam.teacher_ids:
            state.teacher_busy.setdefault(teacher_id, set()).add(slot_id)
            state.teacher_days.setdefault(teacher_id, {}).setdefault(date, []).append(
                self._slot_pos[slot_id]
            )
        for student_id in exam.student_ids:
            state.student_busy.setdefault(student_id, set()).add(slot_id)
        state.room_busy.add((slot_id, room_id))
        state.assigned[exam_id] = Assignment(exam_id, slot_id, room_id)

    def _undo(self, exam_id: int, state: _State) -> None:
        assignment = state.assigned.pop(exam_id)
        exam = self._exams[exam_id]
        date = self._slot_date[assignment.slot_id]
        for teacher_id in exam.teacher_ids:
            state.teacher_busy[teacher_id].discard(assignment.slot_id)
            state.teacher_days[teacher_id][date].remove(self._slot_pos[assignment.slot_id])
        for student_id in exam.student_ids:
            state.student_busy[student_id].discard(assignment.slot_id)
        state.room_busy.discard((assignment.slot_id, assignment.room_id))

    def _ordered(self, exam_id: int, state: _State) -> list[tuple[int, int]]:
        candidates = self._feasible(exam_id, state)
        candidates.sort(key=lambda p: (self._cost(exam_id, p[0], p[1], state), p))
        return candidates

    # ---------- поиск ----------

    def solve(self) -> Result:
        """Составляет расписание и возвращает результат с диагностикой."""
        result = Result()
        searchable = []
        for exam in self.problem.exams:
            if self._domains[exam.id]:
                searchable.append(exam.id)
            else:
                result.unscheduled[exam.id] = self._explain(exam.id)

        state = _State()
        complete, result.nodes = self._search(searchable, state)
        if complete:
            result.assignments = dict(state.assigned)
            result.complete = not result.unscheduled
            return result

        # Полное решение не найдено: размещаем максимум пересдач жадно.
        state = _State()
        self._greedy(searchable, state, result)
        result.assignments = dict(state.assigned)
        result.complete = False
        return result

    def _search(self, exam_ids: list[int], state: _State) -> tuple[bool, int]:
        """Поиск с возвратом без рекурсии. Возвращает (найдено ли решение, число шагов)."""
        remaining = set(exam_ids)
        stack: list[_Frame] = []
        nodes = 0
        while True:
            if not remaining:
                return True, nodes
            best_id, best_candidates, dead_end = None, None, False
            for exam_id in sorted(remaining):
                candidates = self._feasible(exam_id, state)
                if not candidates:
                    dead_end = True
                    break
                if best_candidates is None or len(candidates) < len(best_candidates):
                    best_id, best_candidates = exam_id, candidates
            if not dead_end and best_id is not None:
                ordered = self._ordered(best_id, state)
                frame = _Frame(best_id, ordered)
                stack.append(frame)
                remaining.discard(best_id)
                self._apply(best_id, *ordered[0], state)
                nodes += 1
                if nodes > self.node_limit:
                    return False, nodes
                continue
            # тупик: возврат к предыдущему выбору
            while stack:
                frame = stack[-1]
                self._undo(frame.exam_id, state)
                frame.index += 1
                if frame.index < len(frame.candidates):
                    self._apply(frame.exam_id, *frame.candidates[frame.index], state)
                    nodes += 1
                    break
                stack.pop()
                remaining.add(frame.exam_id)
            else:
                return False, nodes
            if nodes > self.node_limit:
                return False, nodes

    def _greedy(self, exam_ids: list[int], state: _State, result: Result) -> None:
        """Жадное размещение: пересдачи без вариантов попадают в unscheduled."""
        remaining = set(exam_ids)
        while remaining:
            options = {e: self._feasible(e, state) for e in sorted(remaining)}
            dead = [e for e, c in options.items() if not c]
            for exam_id in dead:
                result.unscheduled[exam_id] = self._explain(exam_id)
                remaining.discard(exam_id)
            if not remaining:
                break
            exam_id = min(
                (e for e in sorted(remaining) if options[e]), key=lambda e: len(options[e])
            )
            slot_id, room_id = self._ordered(exam_id, state)[0]
            self._apply(exam_id, slot_id, room_id, state)
            remaining.discard(exam_id)


def solve(problem: Problem, node_limit: int = 50000, day_limit: int = 6) -> Result:
    """Удобная обёртка: составляет расписание для заданных данных."""
    return Scheduler(problem, node_limit=node_limit, day_limit=day_limit).solve()
