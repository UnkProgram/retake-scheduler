"""REST API и сборка веб-приложения."""
from __future__ import annotations

import os
import sqlite3
from dataclasses import asdict

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, Response

from scheduler.api.conflicts import Conflict, check_move, find_conflicts
from scheduler.core.models import Assignment
from scheduler.core.scheduler import solve
from scheduler.db import database
from scheduler.export.exporter import schedule_rows, to_csv, to_xlsx
from scheduler.importers.csv_importer import import_problem
from scheduler.web.pages import create_pages_router

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _as_dict(conflict: Conflict) -> dict:
    """Конфликт в виде словаря для JSON."""
    return {**asdict(conflict), "exam_ids": list(conflict.exam_ids)}


def create_app(db_path: str | None = None, admin_token: str | None = None) -> FastAPI:
    """Создаёт приложение. Путь к БД и токен берутся из аргументов или переменных окружения."""
    path = db_path or os.environ.get("SCHEDULER_DB", "scheduler.sqlite3")
    token = admin_token if admin_token is not None else os.environ.get("ADMIN_TOKEN", "")
    conn = database.connect(path)
    app = FastAPI(title="Retake Scheduler")
    app.state.conn = conn

    def get_conn() -> sqlite3.Connection:
        return conn

    def require_admin(x_admin_token: str = Header(default="")) -> None:
        """Изменять данные может только администратор (если токен задан)."""
        if token and x_admin_token != token:
            raise HTTPException(status_code=401, detail="Нужен токен администратора")

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/problem")
    def problem_summary(db: sqlite3.Connection = Depends(get_conn)) -> dict:
        problem = database.load_problem(db)
        return {
            "slots": len(problem.slots),
            "rooms": len(problem.rooms),
            "teachers": len(problem.teachers),
            "students": len(problem.students),
            "exams": len(problem.exams),
            "scheduled": len(database.load_assignments(db)),
        }

    @app.post("/api/import", dependencies=[Depends(require_admin)])
    def import_data(payload: dict, db: sqlite3.Connection = Depends(get_conn)) -> JSONResponse:
        needed = ("rooms", "slots", "teachers", "exams")
        missing = [k for k in needed if not str(payload.get(k, "")).strip()]
        if missing:
            return JSONResponse(
                status_code=422,
                content={"errors": [f"не передан файл: {name}" for name in missing]},
            )
        result = import_problem(
            payload["rooms"], payload["slots"], payload["teachers"], payload["exams"],
            payload.get("students"),
        )
        if not result.ok:
            errors = [str(e) for e in result.errors]
            return JSONResponse(status_code=422, content={"errors": errors})
        database.save_problem(db, result.problem)
        return JSONResponse(content={"status": "imported", "exams": len(result.problem.exams)})

    @app.post("/api/schedule/generate", dependencies=[Depends(require_admin)])
    def generate(db: sqlite3.Connection = Depends(get_conn)) -> dict:
        problem = database.load_problem(db)
        if not problem.exams:
            raise HTTPException(status_code=409, detail="Сначала импортируйте данные")
        result = solve(problem)
        database.save_assignments(db, result.assignments.values())
        exams = problem.exams_by_id()
        return {
            "complete": result.complete,
            "scheduled": len(result.assignments),
            "total": len(problem.exams),
            "unscheduled": [
                {"exam_id": exam_id, "subject": exams[exam_id].subject, "reason": reason}
                for exam_id, reason in sorted(result.unscheduled.items())
            ],
        }

    def _rows(db: sqlite3.Connection, teacher: str, room: str, student: str) -> list[dict]:
        problem = database.load_problem(db)
        rows = schedule_rows(problem, database.load_assignments(db))
        if teacher:
            rows = [r for r in rows if teacher.lower() in r["Комиссия"].lower()]
        if room:
            rows = [r for r in rows if room.lower() == r["Аудитория"].lower()]
        if student:
            rows = [r for r in rows if student.lower() in r["Студенты"].lower()]
        return rows

    @app.get("/api/schedule")
    def get_schedule(
        teacher: str = "", room: str = "", student: str = "",
        db: sqlite3.Connection = Depends(get_conn),
    ) -> list[dict]:
        return _rows(db, teacher, room, student)

    @app.put("/api/schedule/{exam_id}", dependencies=[Depends(require_admin)])
    def move_exam(
        exam_id: int, payload: dict, db: sqlite3.Connection = Depends(get_conn)
    ) -> JSONResponse:
        problem = database.load_problem(db)
        if exam_id not in problem.exams_by_id():
            raise HTTPException(status_code=404, detail="Пересдача не найдена")
        try:
            slot_id, room_id = int(payload["slot_id"]), int(payload["room_id"])
        except (KeyError, TypeError, ValueError):
            raise HTTPException(status_code=422, detail="Нужны slot_id и room_id") from None
        conflicts = check_move(problem, database.load_assignments(db), exam_id, slot_id, room_id)
        if conflicts and not payload.get("force"):
            return JSONResponse(
                status_code=409,
                content={"conflicts": [_as_dict(c) for c in conflicts]},
            )
        database.set_assignment(db, Assignment(exam_id, slot_id, room_id))
        return JSONResponse(content={"status": "moved", "forced": bool(conflicts)})

    @app.get("/api/conflicts")
    def conflicts_list(db: sqlite3.Connection = Depends(get_conn)) -> list[dict]:
        problem = database.load_problem(db)
        found = find_conflicts(problem, database.load_assignments(db))
        return [_as_dict(c) for c in found]

    @app.get("/api/options")
    def options(db: sqlite3.Connection = Depends(get_conn)) -> dict:
        problem = database.load_problem(db)
        return {
            "slots": [{"id": s.id, "label": f"{s.date} {s.start}–{s.end}"} for s in problem.slots],
            "rooms": [{"id": r.id, "label": f"{r.name} ({r.capacity})"} for r in problem.rooms],
        }

    @app.get("/api/export/csv")
    def export_csv(db: sqlite3.Connection = Depends(get_conn)) -> Response:
        rows = _rows(db, "", "", "")
        return Response(
            to_csv(rows), media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="schedule.csv"'},
        )

    @app.get("/api/export/xlsx")
    def export_xlsx(db: sqlite3.Connection = Depends(get_conn)) -> Response:
        rows = _rows(db, "", "", "")
        return Response(
            to_xlsx(rows), media_type=XLSX_TYPE,
            headers={"Content-Disposition": 'attachment; filename="schedule.xlsx"'},
        )

    app.include_router(create_pages_router(get_conn))
    return app

