"""Маршруты HTML-страниц."""
from __future__ import annotations

import sqlite3
from collections.abc import Callable

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from scheduler.api.conflicts import find_conflicts
from scheduler.db import database
from scheduler.export.exporter import schedule_rows
from scheduler.web.render import render_template


def create_pages_router(get_conn: Callable[[], sqlite3.Connection]) -> APIRouter:
    """Создаёт маршрутизатор страниц, использующий общее соединение с БД."""
    router = APIRouter()

    @router.get("/", response_class=HTMLResponse)
    def index(db: sqlite3.Connection = Depends(get_conn)) -> str:
        problem = database.load_problem(db)
        stats = {
            "Слоты": len(problem.slots),
            "Аудитории": len(problem.rooms),
            "Преподаватели": len(problem.teachers),
            "Студенты": len(problem.students),
            "Пересдачи и защиты": len(problem.exams),
            "Назначено в расписание": len(database.load_assignments(db)),
        }
        return render_template("index.html", stats=stats)

    @router.get("/schedule", response_class=HTMLResponse)
    def schedule(
        teacher: str = "", room: str = "", student: str = "",
        db: sqlite3.Connection = Depends(get_conn),
    ) -> str:
        problem = database.load_problem(db)
        assignments = database.load_assignments(db)
        rows = schedule_rows(problem, assignments)
        if teacher:
            rows = [r for r in rows if teacher.lower() in r["Комиссия"].lower()]
        if room:
            rows = [r for r in rows if room.lower() == r["Аудитория"].lower()]
        if student:
            rows = [r for r in rows if student.lower() in r["Студенты"].lower()]
        conflicts = find_conflicts(problem, assignments)
        return render_template(
            "schedule.html",
            rows=rows,
            conflicts=conflicts,
            slots=problem.slots,
            rooms=problem.rooms,
            teachers=problem.teachers,
            filters={"teacher": teacher, "room": room, "student": student},
        )

    return router
